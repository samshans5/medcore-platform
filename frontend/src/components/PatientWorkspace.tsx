import { useEffect, useState } from "react";
import { Calendar, CreditCard, FileText, RefreshCw } from "lucide-react";
import { api } from "../lib/api";
import { CheckoutModal } from "./CheckoutModal";
import { TriageAssistantPanel } from "./TriageAssistantPanel";
import type { Appointment, Invoice, PaymentIntent, Specialist, TimeSlot } from "../types/medcore";

export function PatientWorkspace() {
  const [specialists, setSpecialists] = useState<Specialist[]>([]);
  const [selectedSpec, setSelectedSpec] = useState<string>("");
  const [slots, setSlots] = useState<TimeSlot[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [complaint, setComplaint] = useState("");
  const [bookingBusy, setBookingBusy] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [invoices, setInvoices] = useState<Record<string, Invoice>>({});
  const [activeCheckout, setActiveCheckout] = useState<{
    intent: PaymentIntent;
    specialistName: string;
    slotStart: string;
  } | null>(null);

  async function loadInitialData() {
    const [specRes, apptRes] = await Promise.all([
      api.get<Specialist[]>("/clinical/specialists/"),
      api.get<Appointment[]>("/clinical/appointments/"),
    ]);
    setSpecialists(specRes.data);
    setAppointments(apptRes.data);
    if (specRes.data.length > 0 && !selectedSpec) {
      setSelectedSpec(specRes.data[0].id);
    }
  }

  useEffect(() => {
    loadInitialData();
  }, []);

  useEffect(() => {
    if (!selectedSpec) return;
    api
      .get<TimeSlot[]>("/clinical/slots/", { params: { specialist_id: selectedSpec } })
      .then((res) => setSlots(res.data));
  }, [selectedSpec]);

  async function handleHoldAndBook(slot: TimeSlot, customComplaint?: string) {
    setBookingBusy(true);
    setBanner(null);
    try {
      const bookRes = await api.post<Appointment>("/clinical/appointments/book/", {
        slot_id: slot.id,
        chief_complaint: customComplaint || complaint || "General specialist consultation",
        hold_for_payment: true,
      });
      const appt = bookRes.data;

      const piRes = await api.post<PaymentIntent>(
        "/billing/payment-intents/",
        { appointment_id: appt.id, currency: "INR" },
        { headers: { "Idempotency-Key": `ui-checkout-${appt.id}` } }
      );

      setActiveCheckout({
        intent: piRes.data,
        specialistName: slot.specialist_name,
        slotStart: slot.start_at,
      });
    } catch (err: any) {
      setBanner(err.response?.data?.detail || "Unable to book slot.");
    } finally {
      setBookingBusy(false);
    }
  }

  async function handleFetchInvoice(appointmentId: string) {
    try {
      const res = await api.get<Invoice>(`/billing/invoices/${appointmentId}/`);
      setInvoices((prev) => ({ ...prev, [appointmentId]: res.data }));
    } catch {
      setBanner("Invoice is generated automatically once payment succeeds.");
    }
  }

  async function handlePaymentComplete(appointmentId: string, succeeded: boolean) {
    setActiveCheckout(null);
    if (!succeeded) {
      setBanner("Payment failed in sandbox. Slot hold was released back to available.");
      await loadInitialData();
      return;
    }

    setBanner("Payment confirmed! Slot is now BOOKED and Celery is generating your PDF invoice...");
    await loadInitialData();
    if (selectedSpec) {
      const sRes = await api.get<TimeSlot[]>("/clinical/slots/", {
        params: { specialist_id: selectedSpec },
      });
      setSlots(sRes.data);
    }

    // Poll up to 5 times for Celery WeasyPrint PDF invoice completion
    for (let i = 0; i < 5; i++) {
      await new Promise((r) => setTimeout(r, 1200));
      try {
        const res = await api.get<Invoice>(`/billing/invoices/${appointmentId}/`);
        setInvoices((prev) => ({ ...prev, [appointmentId]: res.data }));
        if (res.data.status === "issued") break;
      } catch {
        // retry while Celery worker finishes rendering
      }
    }
  }
  async function handleDownloadPdf(inv: Invoice, appointmentId: string) {
  if (inv.download_url?.startsWith("http")) {
    window.open(inv.download_url, "_blank", "noreferrer");
    return;
  }
  const res = await api.get(`/billing/invoices/${appointmentId}/download/`, {
    responseType: "blob",
  });
  const blobUrl = URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
  window.open(blobUrl, "_blank", "noreferrer");
}

  return (
    <div className="space-y-8">
      {activeCheckout && (
        <CheckoutModal
          intent={activeCheckout.intent}
          specialistName={activeCheckout.specialistName}
          slotStart={activeCheckout.slotStart}
          onClose={() => setActiveCheckout(null)}
          onPaymentComplete={handlePaymentComplete}
        />
      )}

      {banner && (
        <div className="p-4 rounded-xl bg-teal-950/80 border border-teal-600 text-teal-100 text-sm flex items-center justify-between">
          <span>{banner}</span>
          <button onClick={() => setBanner(null)} className="text-xs underline ml-4 cursor-pointer">
            Dismiss
          </button>
        </div>
      )}

      {/* 1. AI Triage Assistant */}
      <TriageAssistantPanel
        onSelectSlotFromAI={(slot, symptomSummary) => handleHoldAndBook(slot, symptomSummary)}
      />

      {/* 2. Direct Specialist & Slot Picker */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-5">
          <div className="flex items-center gap-2.5">
            <Calendar className="w-5 h-5 text-teal-400" />
            <h2 className="text-base font-bold text-white">Direct Specialist Directory & Slots</h2>
          </div>
          <select
            value={selectedSpec}
            onChange={(e) => setSelectedSpec(e.target.value)}
            className="px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm text-white"
          >
            {specialists.map((s) => (
              <option key={s.id} value={s.id}>
                Dr. {s.full_name} — {s.specialty_name} (INR {s.consultation_fee})
              </option>
            ))}
          </select>
        </div>

        <div className="mb-4">
          <input
            type="text"
            value={complaint}
            onChange={(e) => setComplaint(e.target.value)}
            placeholder="Optional chief complaint / reason for visit..."
            className="w-full px-4 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-white"
          />
        </div>

        {slots.length === 0 ? (
          <p className="text-sm text-slate-400">No open slots available for this specialist.</p>
        ) : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {slots.map((slot) => (
              <div
                key={slot.id}
                className="p-4 rounded-xl bg-slate-950 border border-slate-800 flex flex-col justify-between gap-3"
              >
                <div>
                  <div className="text-xs font-semibold text-teal-400">{slot.branch_name}</div>
                  <div className="text-sm font-bold text-white mt-0.5">
                    {new Date(slot.start_at).toLocaleString()}
                  </div>
                </div>
                <button
                  disabled={bookingBusy}
                  onClick={() => handleHoldAndBook(slot)}
                  className="w-full py-2 rounded-lg bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
                >
                  <CreditCard className="w-3.5 h-3.5" />
                  Hold & Checkout
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 3. Patient Appointments & Invoices */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-bold text-white">My Appointments & Tax Invoices</h2>
          <button
            onClick={loadInitialData}
            className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>

        <div className="space-y-3">
          {appointments.map((appt) => {
            const inv = invoices[appt.id];
            return (
              <div
                key={appt.id}
                className="p-4 rounded-xl bg-slate-950 border border-slate-800 flex flex-wrap items-center justify-between gap-4"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-white">
                      Dr. {appt.specialist_name} ({appt.specialty_name})
                    </span>
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-800 text-teal-300 uppercase">
                      {appt.status} • Slot: {appt.slot_status}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400 mt-1">
                    {appt.hospital_name} ({appt.branch_name}) •{" "}
                    {new Date(appt.slot_start).toLocaleString()}
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleFetchInvoice(appt.id)}
                    className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5 cursor-pointer"
                  >
                    <FileText className="w-3.5 h-3.5 text-amber-400" />
                    {inv ? `${inv.invoice_number} (${inv.status})` : "Check Invoice"}
                  </button>
                  {inv?.download_url && (
                    // <a
                    //   href={inv.download_url}
                    //   target="_blank"
                    //   rel="noreferrer"
                    //   className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold flex items-center gap-1"
                    // >
                    //   <CheckCircle2 className="w-3.5 h-3.5" />
                    //   PDF
                    // </a>
                      <button onClick={() => handleDownloadPdf(inv, appt.id)}
                      className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold flex items-center gap-1">PDF</button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}