from decimal import Decimal
import hashlib
import hmac
import json
import secrets
import uuid
from django.db import transaction
from django.utils import timezone
from apps.billing.models import Invoice, PaymentIntent, WebhookEventLog
from apps.billing.tasks import generate_and_upload_invoice_pdf
from apps.clinical.models import Appointment, TimeSlot
from apps.iam.models import User
from config.settings import env


class IdempotencyConflictError(Exception):
    """Raised when an Idempotency-Key is reused with a different request payload."""


class InvalidWebhookSignatureError(Exception):
    """Raised when HMAC-SHA256 webhook signature verification fails."""


class PaymentStateError(Exception):
    """Raised when a payment or refund transition is invalid."""


def _compute_request_hash(appointment_id: str, currency: str) -> str:
    canonical = json.dumps(
        {"appointment_id": str(appointment_id), "currency": currency.upper()},
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> None:
    if not signature_header:
        raise InvalidWebhookSignatureError("Missing X-Gateway-Signature header.")

    expected_mac = hmac.new(
        key=env.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha256,
    ).hexdigest()

    provided_mac = signature_header.removeprefix("sha256=").strip()
    if not hmac.compare_digest(expected_mac, provided_mac):
        raise InvalidWebhookSignatureError("Webhook HMAC signature mismatch.")


def create_or_get_payment_intent(*, appointment: Appointment, patient: User, idempotency_key: str, currency: str = "INR",) -> tuple[PaymentIntent, bool]:
    """
    Returns `(payment_intent, created)`.
    Enforces idempotency per `(hospital, idempotency_key)`.
    """
    if appointment.patient_id != patient.id:
        raise PaymentStateError("You can only pay for your own appointments.")

    if appointment.slot.status not in (TimeSlot.Status.HELD, TimeSlot.Status.BOOKED):
        raise PaymentStateError(
            f"Appointment slot is not in a payable state ({appointment.slot.status})."
        )

    req_hash = _compute_request_hash(str(appointment.id), currency)

    with transaction.atomic():
        existing = (
            PaymentIntent.objects.select_for_update()
            .filter(hospital=appointment.hospital, idempotency_key=idempotency_key)
            .first()
        )
        if existing:
            if existing.request_hash != req_hash:
                raise IdempotencyConflictError(
                    "Idempotency-Key already used with different request parameters."
                )
            return existing, False

        intent = PaymentIntent.objects.create(
            hospital=appointment.hospital,
            appointment=appointment,
            patient=patient,
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            amount=appointment.specialist.consultation_fee,
            currency=currency.upper(),
            status=PaymentIntent.Status.REQUIRES_PAYMENT,
            gateway_reference=f"pi_mock_{uuid.uuid4().hex[:20]}",
            client_secret=f"secret_{secrets.token_urlsafe(24)}",
        )
        return intent, True
    return None, False


def process_gateway_webhook(*, event_id: str, event_type: str, data: dict) -> dict:
    """
    Idempotently handles payment gateway events:
      - `payment.succeeded`: confirms slot BOOKED, marks PaymentIntent SUCCEEDED,
        creates Invoice, and triggers async PDF generation on commit.
      - `payment.failed`: marks PaymentIntent FAILED and releases HELD slot back to AVAILABLE.
      - `payment.refunded`: marks PaymentIntent REFUNDED and cancels uncompleted appointment.
    """
    with transaction.atomic():
        if WebhookEventLog.objects.filter(gateway_event_id=event_id).exists():
            return {"status": "duplicate_ignored", "event_id": event_id}

        WebhookEventLog.objects.create(
            gateway_event_id=event_id,
            event_type=event_type,
            payload=data,
        )

        gateway_ref = data.get("gateway_reference")
        intent = (
            PaymentIntent.objects.select_for_update()
            .select_related("appointment__slot", "hospital")
            .get(gateway_reference=gateway_ref)
        )
        appointment = intent.appointment
        slot = appointment.slot

        if event_type == "payment.succeeded":
            if intent.status == PaymentIntent.Status.SUCCEEDED:
                return {"status": "already_succeeded", "gateway_reference": gateway_ref}

            intent.status = PaymentIntent.Status.SUCCEEDED
            intent.save(update_fields=["status", "updated_at"])

            slot.status = TimeSlot.Status.BOOKED
            slot.held_until = None
            slot.save(update_fields=["status", "held_until", "updated_at"])

            invoice_number = f"INV-{timezone.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"
            invoice = Invoice.objects.create(
                hospital=intent.hospital,
                appointment=appointment,
                payment_intent=intent,
                invoice_number=invoice_number,
                subtotal=intent.amount,
                tax_amount=Decimal("0.00"),
                total_amount=intent.amount,
                currency=intent.currency,
            )

            transaction.on_commit(
                lambda: generate_and_upload_invoice_pdf.delay(str(invoice.id))
            )
            return {
                "status": "processed",
                "payment_status": intent.status,
                "invoice_id": str(invoice.id),
            }

        if event_type == "payment.failed":
            intent.status = PaymentIntent.Status.FAILED
            intent.failure_reason = data.get("failure_reason", "Gateway declined payment.")
            intent.save(update_fields=["status", "failure_reason", "updated_at"])

            if slot.status == TimeSlot.Status.HELD:
                slot.status = TimeSlot.Status.AVAILABLE
                slot.held_until = None
                slot.save(update_fields=["status", "held_until", "updated_at"])

            return {"status": "processed", "payment_status": intent.status}

        if event_type == "payment.refunded":
            if intent.status != PaymentIntent.Status.SUCCEEDED:
                raise PaymentStateError("Only succeeded payments can be refunded.")

            intent.status = PaymentIntent.Status.REFUNDED
            intent.refunded_amount = intent.amount
            intent.save(update_fields=["status", "refunded_amount", "updated_at"])

            if appointment.status in (Appointment.Status.SCHEDULED, Appointment.Status.CHECKED_IN):
                appointment.transition_to(Appointment.Status.CANCELLED)
                appointment.save(update_fields=["status", "updated_at"])

            if hasattr(intent, "invoice"):
                intent.invoice.status = Invoice.Status.VOID
                intent.invoice.save(update_fields=["status", "updated_at"])

            return {"status": "processed", "payment_status": intent.status}

        return {"status": "unhandled_event_type", "event_type": event_type}
    return None