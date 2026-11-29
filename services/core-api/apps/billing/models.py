from decimal import Decimal
from django.conf import settings
from django.db import models
from apps.clinical.models import Appointment
from apps.common.models import TimeStampedUUIDModel
from apps.tenancy.models import Hospital


class PaymentIntent(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        REQUIRES_PAYMENT = "requires_payment", "Requires Payment"
        PROCESSING = "processing", "Processing"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    hospital = models.ForeignKey(
        Hospital, on_delete=models.CASCADE, related_name="payment_intents"
    )
    appointment = models.OneToOneField(
        Appointment, on_delete=models.PROTECT, related_name="payment_intent"
    )
    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payment_intents"
    )
    idempotency_key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)  # SHA-256 of canonical request params

    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.REQUIRES_PAYMENT, db_index=True
    )
    gateway_reference = models.CharField(max_length=128, unique=True)
    client_secret = models.CharField(max_length=128)
    refunded_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    failure_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "billing_payment_intent"
        constraints = [
            models.UniqueConstraint(
                fields=["hospital", "idempotency_key"],
                name="uq_payment_idempotency_per_hospital",
            )
        ]
        indexes = [
            models.Index(fields=["hospital", "status", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.gateway_reference} ({self.status})"


class WebhookEventLog(TimeStampedUUIDModel):
    """Deduplicates gateway webhook retries by gateway_event_id."""

    gateway_event_id = models.CharField(max_length=128, unique=True)
    event_type = models.CharField(max_length=64, db_index=True)
    payload = models.JSONField()
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "billing_webhook_event_log"


class Invoice(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        PENDING_GENERATION = "pending_generation", "Pending Generation"
        ISSUED = "issued", "Issued"
        VOID = "void", "Void"

    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name="invoices")
    appointment = models.OneToOneField(
        Appointment, on_delete=models.PROTECT, related_name="invoice"
    )
    payment_intent = models.OneToOneField(
        PaymentIntent, on_delete=models.PROTECT, related_name="invoice"
    )
    invoice_number = models.CharField(max_length=64, unique=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.PENDING_GENERATION
    )
    s3_object_key = models.CharField(max_length=512, blank=True, default="")

    class Meta:
        db_table = "billing_invoice"
        indexes = [
            models.Index(fields=["hospital", "created_at"]),
        ]