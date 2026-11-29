import httpx
from app.core.config import settings


class CoreAPIToolClient:
    """Executes agent tool calls against Django core-api using the caller's JWT."""

    def __init__(self, bearer_token: str) -> None:
        self.base_url = settings.CORE_API_INTERNAL_URL.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {bearer_token}",
            "Content-Type": "application/json",
        }

    async def find_specialists_and_slots(
        self,
        *,
        specialty_code: str | None = None,
        hospital_id: str | None = None,
        branch_id: str | None = None,
    ) -> dict:
        params: dict[str, str] = {}
        if specialty_code:
            params["specialty_code"] = specialty_code
        if hospital_id:
            params["hospital_id"] = hospital_id
        if branch_id:
            params["branch_id"] = branch_id

        async with httpx.AsyncClient(timeout=10.0) as client:
            spec_resp = await client.get(
                f"{self.base_url}/api/v1/clinical/specialists/",
                params=params,
                headers=self.headers,
            )
            spec_resp.raise_for_status()
            specialists = spec_resp.json()

            slot_params: dict[str, str] = {}
            if hospital_id:
                slot_params["hospital_id"] = hospital_id
            if branch_id:
                slot_params["branch_id"] = branch_id
            if specialists:
                slot_params["specialist_id"] = specialists[0]["id"]

            slot_resp = await client.get(
                f"{self.base_url}/api/v1/clinical/slots/",
                params=slot_params,
                headers=self.headers,
            )
            slot_resp.raise_for_status()
            slots = slot_resp.json()

        return {"specialists": specialists, "slots": slots}

    async def hold_slot_for_patient(
        self,
        *,
        slot_id: str,
        chief_complaint: str,
        triage_session_id: str,
    ) -> dict:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/v1/clinical/appointments/book/",
                headers=self.headers,
                json={
                    "slot_id": slot_id,
                    "chief_complaint": chief_complaint,
                    "triage_session_id": triage_session_id,
                    "hold_for_payment": True,
                },
            )
            if resp.status_code == 201:
                return {"booked": True, "appointment": resp.json()}
            return {"booked": False, "reason": resp.json().get("detail", "Slot unavailable")}
        return None