from celery import shared_task
import structlog
from weasyprint import HTML
from apps.billing.models import Invoice
from apps.billing.storage import InvoiceStorageAdapter

logger = structlog.get_logger(__name__)


def _render_invoice_html(invoice: Invoice) -> str:
    appt = invoice.appointment
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8" />
      <style>
        body {{ font-family: sans-serif; color: #1f2937; margin: 40px; }}
        .header {{ display: flex; justify-content: space-between; border-bottom: 2px solid #0f172a; padding-bottom: 16px; }}
        .title {{ font-size: 22px; font-weight: 700; color: #0f172a; }}
        .meta {{ margin-top: 24px; font-size: 14px; line-height: 1.6; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 28px; }}
        th, td {{ border: 1px solid #cbd5e1; padding: 10px 12px; text-align: left; font-size: 14px; }}
        th {{ background-color: #f1f5f9; }}
        .total {{ text-align: right; font-size: 16px; font-weight: 700; margin-top: 20px; }}
      </style>
    </head>
    <body>
      <div class="header">
        <div>
          <div class="title">{invoice.hospital.name}</div>
          <div>Branch: {appt.branch.name} ({appt.branch.city})</div>
        </div>
        <div>
          <strong>TAX INVOICE</strong><br/>
          Invoice #: {invoice.invoice_number}<br/>
          Date: {invoice.created_at.strftime("%Y-%m-%d %H:%M UTC")}
        </div>
      </div>

      <div class="meta">
        <strong>Patient:</strong> {appt.patient.full_name} ({appt.patient.email})<br/>
        <strong>Specialist:</strong> Dr. {appt.specialist.user.full_name} ({appt.specialist.specialist_type.name})<br/>
        <strong>Appointment Slot:</strong> {appt.slot.start_at.strftime("%Y-%m-%d %H:%M UTC")}
      </div>

      <table>
        <thead>
          <tr>
            <th>Description</th>
            <th>Subtotal</th>
            <th>Tax</th>
            <th>Total</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Specialist Consultation - {appt.specialist.specialist_type.name}</td>
            <td>{invoice.currency} {invoice.subtotal}</td>
            <td>{invoice.currency} {invoice.tax_amount}</td>
            <td>{invoice.currency} {invoice.total_amount}</td>
          </tr>
        </tbody>
      </table>

      <div class="total">Amount Paid: {invoice.currency} {invoice.total_amount}</div>
    </body>
    </html>
    """


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3},)
def generate_and_upload_invoice_pdf(self, invoice_id: str) -> str:
    invoice = (
        Invoice.objects.select_related(
            "hospital",
            "appointment__branch",
            "appointment__patient",
            "appointment__specialist__user",
            "appointment__specialist__specialist_type",
            "appointment__slot",
        )
        .get(id=invoice_id)
    )

    if invoice.status == Invoice.Status.ISSUED and invoice.s3_object_key:
        logger.info("invoice_already_issued", invoice_id=str(invoice.id))
        return invoice.s3_object_key

    html_content = _render_invoice_html(invoice)
    pdf_bytes = HTML(string=html_content).write_pdf()

    object_key = f"invoices/{invoice.hospital_id}/{invoice.invoice_number}.pdf"
    storage = InvoiceStorageAdapter()
    uploaded_key = storage.upload_pdf(object_key=object_key, pdf_bytes=pdf_bytes)

    invoice.s3_object_key = uploaded_key
    invoice.status = Invoice.Status.ISSUED
    invoice.save(update_fields=["s3_object_key", "status", "updated_at"])

    logger.info("invoice_pdf_generated", invoice_id=str(invoice.id), object_key=uploaded_key)
    return uploaded_key