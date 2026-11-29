from rest_framework import serializers
from apps.billing.models import Invoice, PaymentIntent


class CreatePaymentIntentSerializer(serializers.Serializer):
    appointment_id = serializers.UUIDField()
    currency = serializers.CharField(max_length=3, default="INR")


class PaymentIntentSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentIntent
        fields = ("id", "hospital", "appointment", "amount", "currency", "status", "gateway_reference", "client_secret",
            "refunded_amount", "created_at",)


class InvoiceSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            "id",
            "invoice_number",
            "appointment",
            "subtotal",
            "tax_amount",
            "total_amount",
            "currency",
            "status",
            "download_url",
            "created_at",
        ]

    def get_download_url(self, obj: Invoice) -> str | None:
        if obj.status != Invoice.Status.ISSUED or not obj.s3_object_key:
            return None
        from apps.billing.storage import InvoiceStorageAdapter

        return InvoiceStorageAdapter().generate_download_url(obj.s3_object_key)