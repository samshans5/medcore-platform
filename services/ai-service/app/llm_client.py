import asyncio
import hashlib
import math
import os
from collections.abc import AsyncIterator
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

AI_PROVIDER = os.getenv("AI_PROVIDER", "local").lower()  # "gemini", "bedrock", or "local"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_CHAT_MODEL = os.getenv("GEMINI_CHAT_MODEL", "gemini-2.5-flash")
GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
EMBEDDING_DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))

_gemini_client: genai.Client | None = None


def get_gemini_client() -> genai.Client:
    """Singleton Google Gen AI SDK client."""
    global _gemini_client
    if _gemini_client is None:
        if not GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is required when AI_PROVIDER=gemini")
        _gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    return _gemini_client


def _deterministic_local_embedding(text: str, dims: int) -> list[float]:
    """Offline fallback embedding generator when AI_PROVIDER=local."""
    raw = []
    counter = 0
    while len(raw) < dims:
        digest = hashlib.sha256(f"{counter}:{text}".encode("utf-8")).digest()
        for i in range(0, len(digest), 2):
            if len(raw) >= dims:
                break
            val = int.from_bytes(digest[i : i + 2], "big", signed=True) / 32768.0
            raw.append(val)
        counter += 1
    norm = math.sqrt(sum(x * x for x in raw)) or 1.0
    return [x / norm for x in raw]


async def generate_embedding(text: str, dimensions: int = EMBEDDING_DIMENSIONS) -> list[float]:
    """
    Generates normalized vector embeddings via Gemini Embeddings API
    (when AI_PROVIDER=gemini) or deterministic local fallback (when AI_PROVIDER=local).
    """
    if AI_PROVIDER != "gemini":
        return _deterministic_local_embedding(text, dimensions)

    client = get_gemini_client()
    response = await client.aio.models.embed_content(
        model=GEMINI_EMBED_MODEL,
        contents=text[:20000],
        config=types.EmbedContentConfig(
            output_dimensionality=dimensions,
        ),
    )
    values = list(response.embeddings[0].values)
    # L2-normalize when using truncated dimensions (e.g., 1024) for cosine similarity (<=>)
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


async def stream_triage_response(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 900,
    temperature: float = 0.2,
) -> AsyncIterator[str]:
    """
    Streams clinical triage text chunks asynchronously via Gemini generate_content_stream.
    """
    if AI_PROVIDER != "gemini":
        fallback = (
            "Based on your reported symptoms and clinical triage guidelines, "
            "I recommend scheduling a consultation with the matched specialist below. "
            "If you experience severe chest pain, shortness of breath, or sudden weakness, "
            "seek emergency medical care immediately."
        )
        for word in fallback.split(" "):
            yield word + " "
            await asyncio.sleep(0.02)
        return

    client = get_gemini_client()
    stream = await client.aio.models.generate_content_stream(
        model=GEMINI_CHAT_MODEL,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            max_output_tokens=max_tokens,
            temperature=temperature,
        ),
    )
    async for chunk in stream:
        if chunk.text:
            yield chunk.text