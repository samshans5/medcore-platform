import json
import hashlib
import hmac
import os
import uuid
from apps.billing.models import PaymentIntent
from django.shortcuts import get_object_or_404
from django.http import Http404, FileResponse, HttpResponseRedirect
from urllib.parse import urlparse
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.billing.models import Invoice
from apps.billing.serializers import (
    CreatePaymentIntentSerializer,
    InvoiceSerializer,
    PaymentIntentSerializer,
)
from apps.billing.services import (
    IdempotencyConflictError,
    InvalidWebhookSignatureError,
    PaymentStateError,
    create_or_get_payment_intent,
    process_gateway_webhook,
    verify_webhook_signature,
)
from apps.clinical.models import Appointment
from apps.iam.models import Role


class CreatePaymentIntentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        idempotency_key = request.headers.get("Idempotency-Key", "").strip()
        if not idempotency_key:
            return Response(
                {"detail": "Idempotency-Key header is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = CreatePaymentIntentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appointment = get_object_or_404(
            Appointment.objects.select_related("hospital", "specialist", "slot"),
            id=serializer.validated_data["appointment_id"],
        )

        try:
            intent, created = create_or_get_payment_intent(
                appointment=appointment,
                patient=request.user,
                idempotency_key=idempotency_key,
                currency=serializer.validated_data["currency"],
            )
        except IdempotencyConflictError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        except PaymentStateError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        return Response(
            PaymentIntentSerializer(intent).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class PaymentGatewayWebhookView(APIView):
    """Unauthenticated endpoint secured via HMAC-SHA256 signature verification."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw_body = request.body
        signature = request.headers.get("X-Gateway-Signature", "")
        try:
            verify_webhook_signature(raw_body=raw_body, signature_header=signature)
            payload = json.loads(raw_body.decode("utf-8"))
            result = process_gateway_webhook(
                event_id=payload["event_id"],
                event_type=payload["event_type"],
                data=payload["data"],
            )
        except InvalidWebhookSignatureError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_401_UNAUTHORIZED)
        except PaymentStateError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        return Response(result, status=status.HTTP_200_OK)


class InvoiceDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, appointment_id):
        invoice = get_object_or_404(
            Invoice.objects.select_related("appointment"),
            appointment_id=appointment_id,
        )
        user = request.user
        is_owner = invoice.appointment.patient_id == user.id
        is_hospital_staff = (
            user.role != Role.PATIENT and user.hospital_id == invoice.hospital_id
        )
        if user.role != Role.PLATFORM_SUPERADMIN and not (is_owner or is_hospital_staff):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)

        return Response(InvoiceSerializer(invoice).data, status=status.HTTP_200_OK)


class SandboxGatewayConfirmView(APIView):
    """
    Simulates a payment gateway callback by invoking process_gateway_webhook
    directly after verifying JWT auth and PaymentIntent ownership.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if os.getenv("ENABLE_SANDBOX_GATEWAY", "True").lower() != "true":
            return Response(
                {"detail": "Sandbox payment simulator is disabled in this environment."},
                status=status.HTTP_403_FORBIDDEN,
            )

        intent_id = request.data.get("payment_intent_id")
        payment_method = request.data.get("payment_method", "upi")
        outcome = request.data.get("outcome", "succeeded")

        intent = get_object_or_404(
            PaymentIntent.objects.select_related("appointment"),
            id=intent_id,
            appointment__patient=request.user,
        )

        event_type = "payment.succeeded" if outcome == "succeeded" else "payment.failed"
        try:
            result = process_gateway_webhook(
                event_id=f"evt_sandbox_{uuid.uuid4().hex[:16]}",
                event_type=event_type,
                data={
                    "gateway_reference": intent.gateway_reference,
                    "payment_method": payment_method,
                    "amount": str(intent.amount),
                    "currency": intent.currency,
                },
            )
        except PaymentStateError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        return Response(result, status=status.HTTP_200_OK)


class InvoiceDownloadView(APIView):
    """Streams local fallback PDF invoices over HTTP or redirects to S3 presigned URL."""

    permission_classes = [IsAuthenticated]

    def get(self, request, appointment_id):
        invoice = get_object_or_404(
            Invoice.objects.select_related("appointment"),
            appointment_id=appointment_id,
            appointment__patient=request.user,
        )
        file_uri = getattr(invoice, "pdf_url", "") or getattr(invoice, "s3_key", "") or ""
        if file_uri.startswith(("http://", "https://")):
            return HttpResponseRedirect(file_uri)

        local_path = urlparse(file_uri).path if file_uri.startswith("file://") else file_uri
        if not local_path.startswith("/"):
            local_path = os.path.join("/app/media", local_path.lstrip("/"))

        if not os.path.isfile(local_path):
            raise Http404("Invoice PDF file not found on disk.")

        return FileResponse(
            open(local_path, "rb"),
            content_type="application/pdf",
            as_attachment=True,
            filename=f"{invoice.invoice_number}.pdf",
        )