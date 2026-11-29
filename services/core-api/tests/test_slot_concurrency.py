from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import time, timedelta
from decimal import Decimal
import pytest
from django.db import connections
from django.utils import timezone
from apps.clinical.models import (
    Appointment,
    DoctorScheduleTemplate,
    Specialist,
    SpecialistType,
    TimeSlot,
)
from apps.clinical.services import (
    SlotUnavailableError,
    book_appointment_slot,
    generate_slots_for_specialist,
)
from apps.iam.models import Role, User
from apps.tenancy.models import Hospital, HospitalBranch


@pytest.mark.django_db(transaction=True)
def test_concurrent_slot_booking_prevents_double_booking():
    hospital = Hospital.objects.create(
        name="Apollo Metro",
        slug="apollo-metro",
        registration_number="REG-99881",
        contact_email="admin@apollometro.test",
    )
    branch = HospitalBranch.objects.create(
        hospital=hospital,
        name="Indiranagar Wing",
        code="BLR-IND",
        city="Bangalore",
        address="100 Feet Rd",
    )
    spec_type = SpecialistType.objects.create(
        hospital=hospital,
        name="Cardiology",
        code="CARD",
        default_consultation_fee=Decimal("1200.00"),
    )
    doc_user = User.objects.create_user(
        email="dr.rao@apollometro.test",
        full_name="Anand Rao",
        role=Role.DOCTOR,
        hospital=hospital,
    )
    specialist = Specialist.objects.create(
        hospital=hospital,
        user=doc_user,
        specialist_type=spec_type,
        license_number="KMC-554433",
        years_of_experience=14,
        consultation_fee=Decimal("1500.00"),
    )
    specialist.branches.add(branch)

    tomorrow = (timezone.now() + timedelta(days=1)).date()
    DoctorScheduleTemplate.objects.create(
        hospital=hospital,
        branch=branch,
        specialist=specialist,
        day_of_week=tomorrow.weekday(),
        start_time=time(9, 0),
        end_time=time(10, 0),
        slot_duration_minutes=20,
        buffer_minutes=0,
    )

    created_count = generate_slots_for_specialist(specialist, start_date=tomorrow, days=1)
    assert created_count == 3

    target_slot = TimeSlot.objects.filter(specialist=specialist).order_by("start_at").first()
    assert target_slot is not None

    patients = [
        User.objects.create_user(
            email=f"patient_{i}@example.test",
            full_name=f"Patient {i}",
            role=Role.PATIENT,
        )
        for i in range(10)
    ]

    def attempt_book(patient: User) -> str:
        try:
            appt = book_appointment_slot(
                slot_id=str(target_slot.id),
                patient=patient,
                chief_complaint="Chest tightness on exertion",
            )
            return f"SUCCESS:{appt.id}"
        except SlotUnavailableError:
            return "CONFLICT"
        finally:
            connections.close_all()

    results: list[str] = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(attempt_book, p) for p in patients]
        for fut in as_completed(futures):
            results.append(fut.result())

    successes = [r for r in results if r.startswith("SUCCESS:")]
    conflicts = [r for r in results if r == "CONFLICT"]

    assert len(successes) == 1
    assert len(conflicts) == 9
    assert Appointment.objects.filter(slot=target_slot).count() == 1

    target_slot.refresh_from_db()
    assert target_slot.status == TimeSlot.Status.BOOKED


@pytest.mark.django_db
def test_appointment_state_machine_enforces_valid_transitions():
    hospital = Hospital.objects.create(
        name="Fortis Care",
        slug="fortis-care",
        registration_number="REG-77441",
        contact_email="ops@fortiscare.test",
    )
    branch = HospitalBranch.objects.create(
        hospital=hospital, name="Main", code="MAIN", city="Bangalore", address="BG Rd"
    )
    spec_type = SpecialistType.objects.create(
        hospital=hospital, name="Dermatology", code="DERM", default_consultation_fee=Decimal("800.00")
    )
    doc_user = User.objects.create_user(
        email="dr.mehta@fortis.test", full_name="Priya Mehta", role=Role.DOCTOR, hospital=hospital
    )
    specialist = Specialist.objects.create(
        hospital=hospital,
        user=doc_user,
        specialist_type=spec_type,
        license_number="KMC-889900",
        consultation_fee=Decimal("800.00"),
    )
    patient = User.objects.create_user(email="rahul@example.test", full_name="Rahul K")
    slot = TimeSlot.objects.create(
        hospital=hospital,
        branch=branch,
        specialist=specialist,
        start_at=timezone.now() + timedelta(hours=4),
        end_at=timezone.now() + timedelta(hours=4, minutes=20),
    )

    appt = book_appointment_slot(slot_id=str(slot.id), patient=patient)
    assert appt.status == Appointment.Status.SCHEDULED

    # Cannot jump directly from scheduled -> completed
    with pytest.raises(Exception):
        appt.transition_to(Appointment.Status.COMPLETED)

    appt.transition_to(Appointment.Status.CHECKED_IN)
    appt.transition_to(Appointment.Status.IN_CONSULTATION)
    appt.transition_to(Appointment.Status.COMPLETED)
    appt.save()
    assert appt.status == Appointment.Status.COMPLETED
