from datetime import timedelta
from decimal import Decimal
import hashlib
import hmac
import json
import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from apps.billing.models import Invoice, PaymentIntent
from apps.clinical.models import Appointment, Specialist, SpecialistType, TimeSlot
from apps.clinical.services import book_appointment_slot
from apps.iam.models import Role, User
from apps.tenancy.models import Hospital, HospitalBranch


def _sign_payload(raw_bytes: bytes, secret: str) -> str:
    mac = hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


@pytest.mark.django_db(transaction=True)
@override_settings(CELERY_TASK_ALWAYS_EAGER=True)
def test_payment_idempotency_webhook_confirmation_and_invoice_pdf(tmp_path):
    hospital = Hospital.objects.create(
        name="Manipal Health",
        slug="manipal-health",
        registration_number="REG-33221",
        contact_email="billing@manipal.test",
    )
    branch = HospitalBranch.objects.create(
        hospital=hospital,
        name="Old Airport Rd",
        code="BLR-OAR",
        city="Bangalore",
        address="HAL Old Airport Rd",
    )
    spec_type = SpecialistType.objects.create(
        hospital=hospital,
        name="Neurology",
        code="NEUR",
        default_consultation_fee=Decimal("1800.00"),
    )
    doc_user = User.objects.create_user(
        email="dr.kiran@manipal.test",
        full_name="Kiran Kumar",
        role=Role.DOCTOR,
        hospital=hospital,
    )
    specialist = Specialist.objects.create(
        hospital=hospital,
        user=doc_user,
        specialist_type=spec_type,
        license_number="KMC-112233",
        consultation_fee=Decimal("1800.00"),
    )
    patient = User.objects.create_user(
        email="anita@example.test",
        full_name="Anita Sharma",
        role=Role.PATIENT,
    )
    slot = TimeSlot.objects.create(
        hospital=hospital,
        branch=branch,
        specialist=specialist,
        start_at=timezone.now() + timedelta(days=1),
        end_at=timezone.now() + timedelta(days=1, minutes=20),
    )

    # 1. Hold slot pending payment
    appointment = book_appointment_slot(
        slot_id=str(slot.id),
        patient=patient,
        chief_complaint="Recurring migraine",
        hold_for_payment=True,
    )
    slot.refresh_from_db()
    assert slot.status == TimeSlot.Status.HELD

    client = APIClient()
    client.force_authenticate(user=patient)
    create_url = reverse("payment-intent-create")

    # 2. First PaymentIntent call -> 201 Created
    resp1 = client.post(
        create_url,
        data={"appointment_id": str(appointment.id), "currency": "INR"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-key-001",
    )
    assert resp1.status_code == 201
    gateway_ref = resp1.data["gateway_reference"]

    # 3. Retry with identical Idempotency-Key & payload -> 200 OK (same intent)
    resp2 = client.post(
        create_url,
        data={"appointment_id": str(appointment.id), "currency": "INR"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-key-001",
    )
    assert resp2.status_code == 200
    assert resp2.data["id"] == resp1.data["id"]

    # 4. Retry with same Idempotency-Key but altered currency -> 422 Conflict
    resp3 = client.post(
        create_url,
        data={"appointment_id": str(appointment.id), "currency": "USD"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-key-001",
    )
    assert resp3.status_code == 422

    # 5. Unsigned / tampered webhook rejected -> 401 Unauthorized
    webhook_url = reverse("gateway-webhook")
    event_body = json.dumps(
        {
            "event_id": "evt_10001",
            "event_type": "payment.succeeded",
            "data": {"gateway_reference": gateway_ref},
        }
    ).encode("utf-8")

    bad_wh = client.post(
        webhook_url,
        data=event_body,
        content_type="application/json",
        HTTP_X_GATEWAY_SIGNATURE="sha256=deadbeef",
    )
    assert bad_wh.status_code == 401

    # 6. Valid HMAC-SHA256 webhook -> confirms BOOKED + triggers WeasyPrint PDF Invoice
    from config.settings import env

    valid_sig = _sign_payload(event_body, env.PAYMENT_WEBHOOK_SECRET)
    ok_wh = client.post(
        webhook_url,
        data=event_body,
        content_type="application/json",
        HTTP_X_GATEWAY_SIGNATURE=valid_sig,
    )
    assert ok_wh.status_code == 200
    assert ok_wh.data["status"] == "processed"

    # 7. Duplicate webhook delivery is safely ignored
    dup_wh = client.post(
        webhook_url,
        data=event_body,
        content_type="application/json",
        HTTP_X_GATEWAY_SIGNATURE=valid_sig,
    )
    assert dup_wh.status_code == 200
    assert dup_wh.data["status"] == "duplicate_ignored"

    slot.refresh_from_db()
    assert slot.status == TimeSlot.Status.BOOKED

    invoice = Invoice.objects.get(appointment=appointment)
    assert invoice.status == Invoice.Status.ISSUED
    assert invoice.s3_object_key.endswith(".pdf")

    # 8. Refund webhook voids invoice & cancels appointment
    refund_body = json.dumps(
        {
            "event_id": "evt_10002",
            "event_type": "payment.refunded",
            "data": {"gateway_reference": gateway_ref},
        }
    ).encode("utf-8")
    refund_wh = client.post(
        webhook_url,
        data=refund_body,
        content_type="application/json",
        HTTP_X_GATEWAY_SIGNATURE=_sign_payload(refund_body, env.PAYMENT_WEBHOOK_SECRET),
    )
    assert refund_wh.status_code == 200

    appointment.refresh_from_db()
    invoice.refresh_from_db()
    assert appointment.status == Appointment.Status.CANCELLED
    assert invoice.status == Invoice.Status.VOID