from collections.abc import AsyncIterator
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.core.security import AuthenticatedPrincipal, get_current_principal
from app.domain.llm_adapter import get_ai_adapter
from app.rag.retriever import search_clinical_knowledge, upsert_knowledge_chunk
from app.tools.core_api_client import CoreAPIToolClient

router = APIRouter(prefix="/api/v1/triage", tags=["AI Triage"])


class KnowledgeIngestRequest(BaseModel):
    hospital_id: str
    specialist_type_id: str | None = None
    specialist_id: str | None = None
    source_type: str = "triage_protocol"
    title: str = Field(..., min_length=3, max_length=255)
    content: str = Field(..., min_length=10)
    metadata: dict = Field(default_factory=dict)


class TriageChatRequest(BaseModel):
    message: str = Field(..., min_length=3, max_length=2000)
    hospital_id: str | None = None
    branch_id: str | None = None
    auto_hold_earliest_slot: bool = False


def _sse_frame(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.post("/knowledge/ingest", status_code=status.HTTP_201_CREATED)
async def ingest_clinical_knowledge(
    payload: KnowledgeIngestRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    if principal.role not in {"PLATFORM_SUPERADMIN", "HOSPITAL_ADMIN", "BRANCH_MANAGER"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only hospital administrators can ingest clinical knowledge.",
        )

    adapter = get_ai_adapter()
    async with request.app.state.db_pool.connection() as conn:
        chunk_id = await upsert_knowledge_chunk(
            conn,
            adapter,
            hospital_id=payload.hospital_id,
            specialist_type_id=payload.specialist_type_id,
            specialist_id=payload.specialist_id,
            source_type=payload.source_type,
            title=payload.title,
            content=payload.content,
            metadata=payload.metadata,
        )
    return {"id": chunk_id, "status": "indexed"}


@router.post("/chat/stream")
async def stream_triage_agent(
    payload: TriageChatRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> StreamingResponse:
    session_id = str(uuid.uuid4())
    adapter = get_ai_adapter()
    tool_client = CoreAPIToolClient(bearer_token=principal.raw_token)

    async def event_generator() -> AsyncIterator[str]:
        yield _sse_frame("status", {"session_id": session_id, "step": "searching_clinical_protocols"})

        # 1. RAG retrieval over pgvector
        async with request.app.state.db_pool.connection() as conn:
            rag_matches = await search_clinical_knowledge(
                conn,
                adapter,
                query=payload.message,
                hospital_id=payload.hospital_id,
                top_k=3,
            )

        yield _sse_frame("rag_context", {"matches": rag_matches})

        # 2. Agent Tool Call #1: Fetch matching specialists & open slots from Django
        print("rag matches: ", rag_matches)
        top_specialty_code = rag_matches[0]["specialty_code"] if rag_matches else None
        yield _sse_frame(
            "tool_call",
            {"tool": "find_specialists_and_slots", "specialty_code": top_specialty_code},
        )

        availability = await tool_client.find_specialists_and_slots(
            specialty_code=top_specialty_code,
            hospital_id=payload.hospital_id,
            branch_id=payload.branch_id,
        )
        slots = availability["slots"]
        yield _sse_frame(
            "tool_result",
            {
                "specialists": availability["specialists"],
                "available_slots": slots[:5],
            },
        )

        # 3. Optional Agent Tool Call #2: Hold the earliest slot for payment
        booking_result = None
        if payload.auto_hold_earliest_slot and slots:
            earliest_slot_id = slots[0]["id"]
            yield _sse_frame(
                "tool_call",
                {"tool": "hold_slot_for_patient", "slot_id": earliest_slot_id},
            )
            booking_result = await tool_client.hold_slot_for_patient(
                slot_id=earliest_slot_id,
                chief_complaint=payload.message[:500],
                triage_session_id=session_id,
            )
            yield _sse_frame("tool_result", booking_result)

        # 4. Stream clinical triage narrative tokens
        async for token in adapter.stream_triage_synthesis(
            patient_message=payload.message,
            rag_matches=rag_matches,
            available_slots=slots,
            booking_result=booking_result,
        ):
            yield _sse_frame("token", {"text": token})

        yield _sse_frame("done", {"session_id": session_id})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Prevents NGINX from buffering SSE chunks
        },
    )
