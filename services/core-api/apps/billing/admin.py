from django.contrib import admin
from apps.billing.models import Invoice, PaymentIntent, WebhookEventLog


@admin.register(PaymentIntent)
class PaymentIntentAdmin(admin.ModelAdmin):
    list_display = ("gateway_reference", "hospital", "patient", "amount", "currency", "status", "created_at")
    list_filter = ("status", "currency", "hospital")
    search_fields = ("gateway_reference", "idempotency_key", "patient__email")
    list_select_related = ("hospital", "patient", "appointment")
    readonly_fields = (
        "id",
        "idempotency_key",
        "request_hash",
        "gateway_reference",
        "client_secret",
        "created_at",
        "updated_at",
    )


@admin.register(WebhookEventLog)
class WebhookEventLogAdmin(admin.ModelAdmin):
    list_display = ("gateway_event_id", "event_type", "processed_at")
    list_filter = ("event_type",)
    search_fields = ("gateway_event_id",)
    readonly_fields = ("gateway_event_id", "event_type", "payload", "processed_at")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_number", "hospital", "total_amount", "currency", "status", "s3_object_key", "created_at")
    list_filter = ("status", "currency", "hospital")
    search_fields = ("invoice_number", "s3_object_key")
    list_select_related = ("hospital", "appointment", "payment_intent")
    readonly_fields = ("invoice_number", "s3_object_key", "created_at", "updated_at")