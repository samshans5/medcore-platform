from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from django.db import IntegrityError, transaction
from django.utils import timezone
from apps.clinical.models import (
    Appointment,
    DoctorScheduleTemplate,
    Specialist,
    TimeSlot,
)
from apps.common.locks import LockAcquisitionError, distributed_lock
from apps.iam.models import User


class SlotUnavailableError(Exception):
    """Raised when a slot is already booked, held, or locked by another request."""


def generate_slots_for_specialist(
    specialist: Specialist, start_date: date, days: int = 14
) -> int:
    """
    Idempotently materializes concrete UTC TimeSlots from recurring DoctorScheduleTemplates.
    Uses `ignore_conflicts=True` against `(specialist, start_at)` unique constraint so
    reruns never duplicate existing slots.
    """
    templates = list(
        DoctorScheduleTemplate.objects.filter(
            specialist=specialist, is_active=True
        ).select_related("branch", "hospital")
    )
    if not templates:
        return 0

    templates_by_day: dict[int, list[DoctorScheduleTemplate]] = {}
    for tmpl in templates:
        templates_by_day.setdefault(tmpl.day_of_week, []).append(tmpl)

    candidate_slots: list[TimeSlot] = []
    for offset in range(days):
        current_day = start_date + timedelta(days=offset)
        day_templates = templates_by_day.get(current_day.weekday(), [])
        for tmpl in day_templates:
            tz = ZoneInfo(tmpl.branch.timezone)
            cursor_local = datetime.combine(current_day, tmpl.start_time, tzinfo=tz)
            end_local = datetime.combine(current_day, tmpl.end_time, tzinfo=tz)
            duration = timedelta(minutes=tmpl.slot_duration_minutes)
            step = duration + timedelta(minutes=tmpl.buffer_minutes)

            while cursor_local + duration <= end_local:
                slot_start_utc = cursor_local.astimezone(ZoneInfo("UTC"))
                slot_end_utc = (cursor_local + duration).astimezone(ZoneInfo("UTC"))
                candidate_slots.append(
                    TimeSlot(
                        hospital=tmpl.hospital,
                        branch=tmpl.branch,
                        specialist=specialist,
                        start_at=slot_start_utc,
                        end_at=slot_end_utc,
                        status=TimeSlot.Status.AVAILABLE,
                    )
                )
                cursor_local += step

    created = TimeSlot.objects.bulk_create(candidate_slots, ignore_conflicts=True)
    return len(created)


def book_appointment_slot(
    *,
    slot_id: str,
    patient: User,
    chief_complaint: str = "",
    triage_session_id: str | None = None,
    hold_for_payment: bool = False,
) -> Appointment:
    """
    Two-tier concurrency protection against double-booking:
      1. Redis distributed lock (`lock:slot:<slot_id>`) rejects burst collisions immediately.
      2. PostgreSQL `SELECT FOR UPDATE` serializes the row state transition inside ACID tx.
    """
    try:
        with distributed_lock(f"slot:{slot_id}", ttl_ms=5000, blocking_timeout_sec=1.5):
            with transaction.atomic():
                try:
                    slot = (
                        TimeSlot.objects.select_for_update()
                        .select_related("hospital", "branch", "specialist")
                        .get(id=slot_id)
                    )
                except TimeSlot.DoesNotExist as exc:
                    raise SlotUnavailableError("Requested slot does not exist.") from exc

                now = timezone.now()
                # Reclaim expired payment holds automatically
                if (
                    slot.status == TimeSlot.Status.HELD
                    and slot.held_until is not None
                    and slot.held_until <= now
                ):
                    slot.status = TimeSlot.Status.AVAILABLE
                    slot.held_until = None

                if slot.status != TimeSlot.Status.AVAILABLE:
                    raise SlotUnavailableError(
                        f"Slot is no longer available (current status: {slot.status})."
                    )

                if slot.start_at <= now:
                    raise SlotUnavailableError("Cannot book a slot in the past.")

                if hold_for_payment:
                    slot.status = TimeSlot.Status.HELD
                    slot.held_until = now + timedelta(minutes=10)
                else:
                    slot.status = TimeSlot.Status.BOOKED
                    slot.held_until = None

                slot.save(update_fields=["status", "held_until", "updated_at"])

                try:
                    appointment = Appointment.objects.create(
                        hospital=slot.hospital,
                        branch=slot.branch,
                        specialist=slot.specialist,
                        patient=patient,
                        slot=slot,
                        status=Appointment.Status.SCHEDULED,
                        chief_complaint=chief_complaint,
                        triage_session_id=triage_session_id,
                    )
                except IntegrityError as exc:
                    raise SlotUnavailableError("Slot already has an active appointment.") from exc

                return appointment
    except LockAcquisitionError as exc:
        raise SlotUnavailableError("Slot is currently being reserved by another user.") from exc
