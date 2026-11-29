from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


@pytest.fixture(scope="session", autouse=True)
def ephemeral_jwt_keys():
    """Creates an ephemeral RS256 keypair in /tmp and mints a valid JWT."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_path = Path("/tmp/test_jwt_public.pem")
    pub_path.write_bytes(pub_pem)

    os.environ["JWT_PUBLIC_KEY_PATH"] = str(pub_path)
    from app.core.config import settings

    if hasattr(settings, "JWT_PUBLIC_KEY_PATH"):
        settings.JWT_PUBLIC_KEY_PATH = str(pub_path)

    now = datetime.now(timezone.utc)
    payload = {
        "sub": "patient-123",
        "user_id": "patient-123",
        "role": "PATIENT",
        "token_type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    if getattr(settings, "JWT_ISSUER", None):
        payload["iss"] = settings.JWT_ISSUER
    if getattr(settings, "JWT_AUDIENCE", None):
        payload["aud"] = settings.JWT_AUDIENCE

    return jwt.encode(payload, priv_pem, algorithm="RS256")


class FakeDBPool:
    """Async context-manager stub for request.app.state.db_pool."""

    @asynccontextmanager
    async def connection(self):
        yield MagicMock()


class FakeGeminiAdapter:
    """Deterministic stub implementing AIProviderAdapter."""

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.01] * 1536 for _ in texts]

    async def stream_triage_synthesis(
        self,
        *,
        patient_message: str,
        rag_matches: list[dict],
        available_slots: list[dict],
        booking_result: dict | None,
    ) -> AsyncIterator[str]:
        for token in ["Based ", "on ", "your ", "symptoms, ", "consult ", "Cardiology."]:
            yield token


def parse_sse_events(raw_body: str) -> list[dict[str, str]]:
    """Parses raw 'event: ...\ndata: ...\n\n' SSE frames into structured dicts."""
    events: list[dict[str, str]] = []
    for block in raw_body.strip().split("\n\n"):
        if not block.strip():
            continue
        event_type = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_type = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        events.append({"event": event_type, "data": "\n".join(data_lines)})
    return events


async def test_chat_stream_emits_full_triage_sse_pipeline(ephemeral_jwt_keys):
    from app.api.v1 import triage as triage_module
    from app.main import app

    app.state.db_pool = FakeDBPool()
    mock_rag_matches = [
        {
            "chunk_id": "doc-1",
            "title": "Chest Pain Triage Protocol",
            "specialty_code": "CARD",
            "specialty_name": "Cardiology",
            "content": "Exertional chest tightness requires prompt cardiac evaluation.",
            "similarity": 0.91,
        }
    ]
    mock_availability = {
        "specialists": [{"id": "doc-rao", "name": "Dr. Ananya Rao", "specialty_code": "CARD"}],
        "slots": [{"id": "slot-101", "start_time": "2026-11-30T10:00:00+05:30"}],
    }

    try:
        with (
            patch.object(
                triage_module,
                "search_clinical_knowledge",
                new=AsyncMock(return_value=mock_rag_matches),
            ),
            patch.object(
                triage_module,
                "get_ai_adapter",
                return_value=FakeGeminiAdapter(),
            ),
            patch.object(
                triage_module.CoreAPIToolClient,
                "find_specialists_and_slots",
                new=AsyncMock(return_value=mock_availability),
            ),
        ):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                async with client.stream(
                    "POST",
                    "/api/v1/triage/chat/stream",
                    json={"message": "I have mild chest tightness when walking uphill"},
                    headers={"Authorization": f"Bearer {ephemeral_jwt_keys}"},
                ) as response:
                    assert response.status_code == 200
                    assert "text/event-stream" in response.headers["content-type"]
                    raw_sse = (await response.aread()).decode("utf-8")

        events = parse_sse_events(raw_sse)
        event_names = [e["event"] for e in events]

        assert event_names[0] == "status"
        assert "rag_context" in event_names
        assert "tool_call" in event_names
        assert "tool_result" in event_names
        assert "token" in event_names
        assert event_names[-1] == "done"

        streamed_text = "".join(
            json.loads(e["data"]).get("text", "")
            for e in events
            if e["event"] == "token"
        )
        assert streamed_text == "Based on your symptoms, consult Cardiology."
    finally:
        if hasattr(app.state, "db_pool"):
            delattr(app.state, "db_pool")


async def test_chat_stream_auto_holds_earliest_slot(ephemeral_jwt_keys):
    from app.api.v1 import triage as triage_module
    from app.main import app

    app.state.db_pool = FakeDBPool()
    mock_rag_matches = [{"specialty_code": "CARD", "content": "Cardiac protocol"}]
    mock_availability = {
        "specialists": [{"id": "doc-rao", "name": "Dr. Ananya Rao"}],
        "slots": [{"id": "slot-101", "start_time": "2026-11-30T10:00:00+05:30"}],
    }
    mock_hold = {"appointment_id": "appt-555", "status": "pending_payment", "slot_id": "slot-101"}

    try:
        with (
            patch.object(
                triage_module,
                "search_clinical_knowledge",
                new=AsyncMock(return_value=mock_rag_matches),
            ),
            patch.object(
                triage_module,
                "get_ai_adapter",
                return_value=FakeGeminiAdapter(),
            ),
            patch.object(
                triage_module.CoreAPIToolClient,
                "find_specialists_and_slots",
                new=AsyncMock(return_value=mock_availability),
            ),
            patch.object(
                triage_module.CoreAPIToolClient,
                "hold_slot_for_patient",
                new=AsyncMock(return_value=mock_hold),
            ) as hold_mock,
        ):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                async with client.stream(
                    "POST",
                    "/api/v1/triage/chat/stream",
                    json={
                        "message": "Book cardiology slot for chest tightness",
                        "auto_hold_earliest_slot": True,
                    },
                    headers={"Authorization": f"Bearer {ephemeral_jwt_keys}"},
                ) as response:
                    assert response.status_code == 200
                    raw_sse = (await response.aread()).decode("utf-8")

        hold_mock.assert_awaited_once()
        events = parse_sse_events(raw_sse)
        tool_calls = [json.loads(e["data"])["tool"] for e in events if e["event"] == "tool_call"]
        assert tool_calls == ["find_specialists_and_slots", "hold_slot_for_patient"]
    finally:
        if hasattr(app.state, "db_pool"):
            delattr(app.state, "db_pool")


async def test_chat_stream_rejects_empty_message(ephemeral_jwt_keys):
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/api/v1/triage/chat/stream",
            json={"message": ""},
            headers={"Authorization": f"Bearer {ephemeral_jwt_keys}"},
        )
    assert response.status_code == 422