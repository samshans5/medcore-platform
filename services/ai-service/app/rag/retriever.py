import json
import uuid
from pgvector.psycopg import Vector
import psycopg
from app.domain.llm_adapter import AIProviderAdapter


async def upsert_knowledge_chunk(
    conn: psycopg.AsyncConnection,
    adapter: AIProviderAdapter,
    *,
    hospital_id: str,
    specialist_type_id: str | None,
    specialist_id: str | None,
    source_type: str,
    title: str,
    content: str,
    metadata: dict | None = None,
) -> str:
    embeddings = await adapter.embed_texts([f"{title}\n{content}"])
    chunk_id = str(uuid.uuid4())
    async with conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO clinical_knowledge_chunk
                (id, hospital_id, specialist_type_id, specialist_id, source_type,
                 title, content, metadata, embedding, created_at, updated_at)
            VALUES
                (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, NOW(), NOW())
            RETURNING id;
            """,
            (
                chunk_id,
                hospital_id,
                specialist_type_id,
                specialist_id,
                source_type,
                title,
                content,
                json.dumps(metadata or {}),
                Vector(embeddings[0]),
            ),
        )
        row = await cur.fetchone()
        await conn.commit()
        return str(row[0])
    return None


async def search_clinical_knowledge(
    conn: psycopg.AsyncConnection,
    adapter: AIProviderAdapter,
    *,
    query: str,
    hospital_id: str | None = None,
    top_k: int = 3,
) -> list[dict]:
    query_vec = Vector((await adapter.embed_texts([query]))[0])

    where_clause = "WHERE 1=1"
    params: list = [query_vec]
    if hospital_id:
        where_clause += " AND c.hospital_id = %s"
        params.append(hospital_id)
    params.extend([query_vec, top_k])

    sql = f"""
        SELECT
            c.id,
            c.hospital_id,
            c.source_type,
            c.title,
            c.content,
            st.code AS specialty_code,
            st.name AS specialty_name,
            1 - (c.embedding <=> %s) AS similarity
        FROM clinical_knowledge_chunk c
        LEFT JOIN clinical_specialist_type st ON c.specialist_type_id = st.id
        {where_clause}
        ORDER BY c.embedding <=> %s
        LIMIT %s;
    """
    async with conn.cursor() as cur:
        await cur.execute(sql, tuple(params))
        rows = await cur.fetchall()

    return [
        {
            "chunk_id": str(r[0]),
            "hospital_id": str(r[1]),
            "source_type": r[2],
            "title": r[3],
            "content": r[4],
            "specialty_code": r[5],
            "specialty_name": r[6],
            "similarity": round(float(r[7]), 4),
        }
        for r in rows
    ]