import asyncio
import hashlib
import json
import math
import os
from collections.abc import AsyncIterator
import boto3
from botocore.config import Config

AI_PROVIDER = os.getenv("AI_PROVIDER", "local").lower()  # "bedrock" or "local"
AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
BEDROCK_CHAT_MODEL_ID = os.getenv(
    "BEDROCK_CHAT_MODEL_ID",
    "anthropic.claude-3-5-sonnet-20240620-v1:0",
)
BEDROCK_EMBED_MODEL_ID = os.getenv(
    "BEDROCK_EMBED_MODEL_ID",
    "amazon.titan-embed-text-v2:0",
)
EMBEDDING_DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))

_bedrock_client = None


def get_bedrock_runtime():
    """Singleton boto3 bedrock-runtime client using EKS IRSA credentials automatically."""
    global _bedrock_client
    if _bedrock_client is None:
        _bedrock_client = boto3.client(
            service_name="bedrock-runtime",
            region_name=AWS_REGION,
            config=Config(
                retries={"max_attempts": 3, "mode": "adaptive"},
                read_timeout=120,
                connect_timeout=10,
            ),
        )
    return _bedrock_client


def _deterministic_local_embedding(text: str, dims: int) -> list[float]:
    """Offline fallback embedding generator for local Kind/Minikube testing."""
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
    Generates normalized vector embeddings via Amazon Titan Text Embeddings V2
    (when AI_PROVIDER=bedrock) or deterministic local fallback (when AI_PROVIDER=local).
    """
    if AI_PROVIDER != "bedrock":
        return _deterministic_local_embedding(text, dimensions)

    def _invoke() -> list[float]:
        client = get_bedrock_runtime()
        body = json.dumps(
            {
                "inputText": text[:45000],
                "dimensions": dimensions,
                "normalize": True,
            }
        )
        response = client.invoke_model(
            modelId=BEDROCK_EMBED_MODEL_ID,
            body=body,
            accept="application/json",
            contentType="application/json",
        )
        payload = json.loads(response["body"].read())
        return payload["embedding"]

    return await asyncio.to_thread(_invoke)


async def stream_triage_response(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 900,
    temperature: float = 0.2,
) -> AsyncIterator[str]:
    """
    Streams clinical triage text chunks using Amazon Bedrock ConverseStream API
    without blocking FastAPI's async event loop.
    """
    if AI_PROVIDER != "bedrock":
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

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str | Exception | None] = asyncio.Queue()

    def _run_bedrock_stream() -> None:
        try:
            client = get_bedrock_runtime()
            response = client.converse_stream(
                modelId=BEDROCK_CHAT_MODEL_ID,
                system=[{"text": system_prompt}],
                messages=[
                    {
                        "role": "user",
                        "content": [{"text": user_prompt}],
                    }
                ],
                inferenceConfig={
                    "maxTokens": max_tokens,
                    "temperature": temperature,
                },
            )
            for event in response.get("stream", []):
                delta = event.get("contentBlockDelta", {}).get("delta", {})
                text_chunk = delta.get("text")
                if text_chunk:
                    loop.call_soon_threadsafe(queue.put_nowait, text_chunk)
        except Exception as exc:
            loop.call_soon_threadsafe(queue.put_nowait, exc)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    worker_task = asyncio.create_task(asyncio.to_thread(_run_bedrock_stream))
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        await worker_task