from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
import hashlib
import json
import math
import re
import boto3
# from openai import AsyncOpenAI
from app.core.config import settings
from app.llm_client import get_gemini_client
import asyncio
import os
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

AI_PROVIDER = os.getenv("AI_PROVIDER", "local").lower()  # "gemini", "bedrock", or "local"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_CHAT_MODEL = os.getenv("GEMINI_CHAT_MODEL", "gemini-2.5-flash")
GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
EMBEDDING_DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))

class AIProviderAdapter(ABC):
    @abstractmethod
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generates 1536-dimensional normalized embeddings."""

    @abstractmethod
    async def stream_triage_synthesis(
        self,
        *,
        patient_message: str,
        rag_matches: list[dict],
        available_slots: list[dict],
        booking_result: dict | None,
    ) -> AsyncIterator[str]:
        """Streams clinical triage guidance tokens to the caller."""


class DeterministicMockAdapter(AIProviderAdapter):
    """
    Zero-cost, deterministic semantic adapter for local dev & CI.
    Projects domain tokens into a 1536-dim unit sphere so cosine similarity
    genuinely ranks matching clinical specialties highest without external API calls.
    """

    DIM = 1536

    def _embed_single(self, text: str) -> list[float]:
        vec = [0.0] * self.DIM
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec

        # Expand clinical synonyms so symptom queries align with specialty protocols
        synonym_map = {
            "chest": ["cardiology", "heart", "cardiac", "palpitations"],
            "palpitations": ["cardiology", "heart", "arrhythmia", "cardiac"],
            "heart": ["cardiology", "cardiac", "chest"],
            "breath": ["cardiology", "pulmonology", "cardiac"],
            "migraine": ["neurology", "headache", "neurological"],
            "headache": ["neurology", "migraine", "neurological"],
            "dizzy": ["neurology", "vertigo"],
            "rash": ["dermatology", "skin", "eczema"],
            "skin": ["dermatology", "rash", "acne"],
            "acne": ["dermatology", "skin"],
        }
        expanded = list(tokens)
        for tok in tokens:
            expanded.extend(synonym_map.get(tok, []))

        for tok in expanded:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.DIM
            sign = 1.0 if (digest[4] % 2 == 0) else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_single(t) for t in texts]

    async def stream_triage_synthesis(
        self,
        *,
        patient_message: str,
        rag_matches: list[dict],
        available_slots: list[dict],
        booking_result: dict | None,
    ) -> AsyncIterator[str]:
        top_match = rag_matches[0] if rag_matches else None
        specialty = top_match["specialty_name"] if top_match else "General Medicine"
        protocol_title = top_match["title"] if top_match else "Standard Intake Protocol"

        lines = [
            f"Based on your reported symptoms, I matched clinical protocol **{protocol_title}** and recommend consulting **{specialty}**.\n\n"
        ]
        if available_slots:
            first_slot = available_slots[0]
            lines.append(
                f"I checked real-time availability and found **{len(available_slots)}** open slot(s). "
                f"The earliest slot is at `{first_slot['start_at']}` (Slot ID: `{first_slot['id']}`).\n\n"
            )
        else:
            lines.append("No immediate slots are open for this specialty right now.\n\n")

        if booking_result:
            if booking_result.get("booked"):
                lines.append(
                    f"As requested, I have placed a temporary payment hold on your appointment "
                    f"(Appointment ID: `{booking_result['appointment']['id']}`). Please complete payment within 10 minutes to confirm."
                )
            else:
                lines.append(f"Auto-booking note: {booking_result.get('reason', 'Unable to hold slot.')}")

        full_text = "".join(lines)
        for word in full_text.split(" "):
            yield word + " "


# class OpenAIAdapter(AIProviderAdapter):
#     def __init__(self) -> None:
#         self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
#
#     async def embed_texts(self, texts: list[str]) -> list[list[float]]:
#         resp = await self.client.embeddings.create(
#             model=settings.OPENAI_EMBEDDING_MODEL,
#             input=texts,
#         )
#         return [item.embedding for item in resp.data]
#
#     async def stream_triage_synthesis(
#         self,
#         *,
#         patient_message: str,
#         rag_matches: list[dict],
#         available_slots: list[dict],
#         booking_result: dict | None,
#     ) -> AsyncIterator[str]:
#         system_prompt = (
#             "You are MedCore's clinical triage assistant. Never diagnose definitively; "
#             "recommend the matched specialist type, summarize open slots, and warn the patient "
#             "to seek immediate emergency care if red-flag symptoms (severe chest pain, stroke signs) exist."
#         )
#         context_blob = json.dumps(
#             {
#                 "rag_protocols": rag_matches,
#                 "available_slots": available_slots[:5],
#                 "booking_result": booking_result,
#             },
#             default=str,
#         )
#         stream = await self.client.chat.completions.create(
#             model=settings.OPENAI_CHAT_MODEL,
#             stream=True,
#             messages=[
#                 {"role": "system", "content": system_prompt},
#                 {"role": "user", "content": f"Patient symptoms: {patient_message}\n\nContext:\n{context_blob}"},
#             ],
#         )
#         async for chunk in stream:
#             delta = chunk.choices[0].delta.content
#             if delta:
#                 yield delta


class BedrockAdapter(AIProviderAdapter):
    """AWS Bedrock adapter (Titan Embeddings v2 1536-dim + Claude 3.5 Sonnet)."""

    def __init__(self) -> None:
        self.bedrock = boto3.client("bedrock-runtime", region_name=settings.AWS_REGION)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for text in texts:
            body = json.dumps({"inputText": text, "dimensions": 1536, "normalize": True})
            resp = self.bedrock.invoke_model(
                modelId=settings.BEDROCK_EMBED_MODEL_ID,
                body=body,
            )
            payload = json.loads(resp["body"].read())
            results.append(payload["embedding"])
        return results

    async def stream_triage_synthesis(
        self,
        *,
        patient_message: str,
        rag_matches: list[dict],
        available_slots: list[dict],
        booking_result: dict | None,
    ) -> AsyncIterator[str]:
        prompt = (
            f"Patient symptoms: {patient_message}\n"
            f"Matched Protocols: {json.dumps(rag_matches, default=str)}\n"
            f"Open Slots: {json.dumps(available_slots[:5], default=str)}\n"
            f"Booking Status: {json.dumps(booking_result, default=str)}\n"
            "Provide concise clinical triage guidance and next booking steps."
        )
        resp = self.bedrock.invoke_model_with_response_stream(
            modelId=settings.BEDROCK_CHAT_MODEL_ID,
            body=json.dumps(
                {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 512,
                    "messages": [{"role": "user", "content": prompt}],
                }
            ),
        )
        for event in resp["body"]:
            chunk = json.loads(event["chunk"]["bytes"])
            if chunk.get("type") == "content_block_delta":
                text = chunk.get("delta", {}).get("text")
                if text:
                    yield text


class GeminiAdapter(AIProviderAdapter):
    def __init__(self) -> None:
        self.client = get_gemini_client()
        self.chat_model = os.getenv("GEMINI_CHAT_MODEL", "gemini-2.5-flash")
        self.embed_model = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
        self.dimensions = int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generates 1536-dimensional normalized embeddings via Gemini Embeddings API."""
        if not texts:
            return []

        response = await self.client.aio.models.embed_content(
            model=self.embed_model,
            contents=[t[:20000] for t in texts],
            config=types.EmbedContentConfig(
                output_dimensionality=self.dimensions,
            ),
        )
        vectors: list[list[float]] = []
        for emb in response.embeddings:
            vals = list(emb.values)
            norm = math.sqrt(sum(v * v for v in vals)) or 1.0
            vectors.append([v / norm for v in vals])
        return vectors

    async def stream_triage_synthesis(
        self,
        *,
        patient_message: str,
        rag_matches: list[dict],
        available_slots: list[dict],
        booking_result: dict | None,
    ) -> AsyncIterator[str]:
        """Streams clinical triage guidance tokens to the caller via Gemini."""
        system_prompt = (
            "You are MedCore's clinical triage assistant. Provide clear, empathetic, "
            "evidence-grounded guidance based strictly on the retrieved clinical protocols "
            "and available specialist slots. Never diagnose definitively; always advise "
            "immediate emergency care if red-flag symptoms are present."
        )
        user_prompt = (
            f"Patient Symptoms / Message:\n{patient_message}\n\n"
            f"Retrieved Clinical Knowledge (RAG):\n{json.dumps(rag_matches, default=str)}\n\n"
            f"Available Specialist Slots:\n{json.dumps(available_slots, default=str)}\n\n"
            f"Booking Status:\n{json.dumps(booking_result, default=str)}"
        )
        print("user**prompt**prompt: ", user_prompt)
        stream = await self.client.aio.models.generate_content_stream(
            model=self.chat_model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=900,
                temperature=0.2,
            ),
        )
        async for chunk in stream:
            if chunk.text:
                yield chunk.text


def get_ai_adapter() -> AIProviderAdapter:
    provider = settings.LLM_PROVIDER.lower().strip()
    # if provider == "openai":
    #     return OpenAIAdapter()
    if provider == "bedrock":
        return BedrockAdapter()
    if provider == "gemini":
        return GeminiAdapter()
    return DeterministicMockAdapter()