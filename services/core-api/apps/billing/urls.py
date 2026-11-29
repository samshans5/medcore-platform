from django.urls import path
from apps.billing.views import (
    CreatePaymentIntentView,
    InvoiceDetailView,
    PaymentGatewayWebhookView,
    SandboxGatewayConfirmView,
    InvoiceDownloadView
)

urlpatterns = [
    path("payment-intents/", CreatePaymentIntentView.as_view(), name="payment-intent-create"),
    path("webhooks/gateway/", PaymentGatewayWebhookView.as_view(), name="gateway-webhook"),
    path("invoices/<uuid:appointment_id>/", InvoiceDetailView.as_view(), name="invoice-detail"),
    path("sandbox/confirm-payment/", SandboxGatewayConfirmView.as_view(), name="sandbox-confirm-payment"),
    path("invoices/<uuid:appointment_id>/download/", InvoiceDownloadView.as_view(), name="invoice-download"),
]