from contextlib import asynccontextmanager
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from pgvector.psycopg import register_vector_async
from psycopg_pool import AsyncConnectionPool
import redis.asyncio as aioredis
from app.api.v1.triage import router as triage_router
from app.core.config import settings


async def _configure_pgvector_connection(conn) -> None:
    await register_vector_async(conn)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = aioredis.from_url(settings.REDIS_LOCK_URL, decode_responses=True)
    app.state.db_pool = AsyncConnectionPool(
        conninfo=settings.DATABASE_URL,
        min_size=2,
        max_size=10,
        open=False,
        configure=_configure_pgvector_connection,
    )
    await app.state.db_pool.open()
    yield
    await app.state.db_pool.close()
    await app.state.redis.aclose()


app = FastAPI(title="MedCore AI Triage Service", version="0.2.0", lifespan=lifespan)
app.include_router(triage_router)


@app.get("/healthz")
async def healthz() -> JSONResponse:
    pgvector_ok = False
    redis_ok = False

    try:
        async with app.state.db_pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector');"
                )
                row = await cur.fetchone()
                pgvector_ok = bool(row and row[0])
    except Exception:
        pass

    try:
        redis_ok = bool(await app.state.redis.ping())
    except Exception:
        pass

    code = status.HTTP_200_OK if (pgvector_ok and redis_ok) else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        content={
            "service": "ai-service",
            "pgvector": pgvector_ok,
            "redis": redis_ok,
            "llm_provider": settings.LLM_PROVIDER,
        },
        status_code=code,
    )

# from app.bedrock_client import generate_embedding
#
# # When ingesting a clinical guideline chunk:
# embedding_vector = await generate_embedding(chunk_text)
#
# # When embedding a patient's symptom query for pgvector cosine search (<=>):
# query_vector = await generate_embedding(request.symptoms)