import { useState } from "react";
import { ShieldCheck, CreditCard, Smartphone, Building2, X, Loader2 } from "lucide-react";
import { api } from "../lib/api";
import type { PaymentIntent } from "../types/medcore";

interface Props {
  intent: PaymentIntent;
  specialistName: string;
  slotStart: string;
  onClose: () => void;
  onPaymentComplete: (appointmentId: string, succeeded: boolean) => void;
}

export function CheckoutModal({
  intent,
  specialistName,
  slotStart,
  onClose,
  onPaymentComplete,
}: Props) {
  const [method, setMethod] = useState<"upi" | "card" | "netbanking">("upi");
  const [upiId, setUpiId] = useState("karthik.nair@okicici");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const subtotal = Number(intent.amount);
  const gst = +(subtotal * 0.18).toFixed(2);
  const grandTotal = +(subtotal + gst).toFixed(2);

  async function handleGatewayAction(outcome: "succeeded" | "failed") {
    setSubmitting(true);
    setError(null);
    try {
      await api.post("/billing/sandbox/confirm-payment/", {
        payment_intent_id: intent.id,
        payment_method: method,
        outcome,
      });
      onPaymentComplete(intent.appointment, outcome === "succeeded");
    } catch (err: any) {
      setError(err.response?.data?.detail || "Gateway confirmation error.");
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-slate-900 border border-slate-700 rounded-2xl shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 bg-slate-950 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-emerald-400" />
            <div>
              <h3 className="text-sm font-bold text-white">MedCore Sandbox Checkout</h3>
              <p className="text-[11px] text-slate-400 font-mono">{intent.gateway_reference}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            disabled={submitting}
            className="text-slate-400 hover:text-white cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-5">
          {/* Summary */}
          <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 text-xs space-y-1.5">
            <div className="flex justify-between text-slate-300">
              <span>Consultation • Dr. {specialistName}</span>
              <span>
                {intent.currency} {subtotal.toFixed(2)}
              </span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Slot Time</span>
              <span>{new Date(slotStart).toLocaleString()}</span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>GST (18%)</span>
              <span>
                {intent.currency} {gst.toFixed(2)}
              </span>
            </div>
            <div className="pt-2 border-t border-slate-800 flex justify-between text-sm font-bold text-white">
              <span>Total Payable</span>
              <span className="text-teal-400">
                {intent.currency} {grandTotal.toFixed(2)}
              </span>
            </div>
          </div>

          {/* Payment Method Tabs */}
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-2">
              Select Sandbox Payment Method
            </label>
            <div className="grid grid-cols-3 gap-2">
              <button
                type="button"
                onClick={() => setMethod("upi")}
                className={`p-2.5 rounded-xl border text-xs font-medium flex flex-col items-center gap-1 cursor-pointer ${
                  method === "upi"
                    ? "bg-teal-950/60 border-teal-500 text-teal-300"
                    : "bg-slate-950 border-slate-800 text-slate-400"
                }`}
              >
                <Smartphone className="w-4 h-4" />
                UPI
              </button>
              <button
                type="button"
                onClick={() => setMethod("card")}
                className={`p-2.5 rounded-xl border text-xs font-medium flex flex-col items-center gap-1 cursor-pointer ${
                  method === "card"
                    ? "bg-teal-950/60 border-teal-500 text-teal-300"
                    : "bg-slate-950 border-slate-800 text-slate-400"
                }`}
              >
                <CreditCard className="w-4 h-4" />
                Card
              </button>
              <button
                type="button"
                onClick={() => setMethod("netbanking")}
                className={`p-2.5 rounded-xl border text-xs font-medium flex flex-col items-center gap-1 cursor-pointer ${
                  method === "netbanking"
                    ? "bg-teal-950/60 border-teal-500 text-teal-300"
                    : "bg-slate-950 border-slate-800 text-slate-400"
                }`}
              >
                <Building2 className="w-4 h-4" />
                NetBanking
              </button>
            </div>
          </div>

          {method === "upi" && (
            <div>
              <label className="block text-xs text-slate-400 mb-1">Sandbox UPI VPA</label>
              <input
                type="text"
                value={upiId}
                onChange={(e) => setUpiId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white"
              />
            </div>
          )}

          {error && (
            <div className="p-2.5 rounded-lg bg-rose-950 border border-rose-700 text-rose-200 text-xs">
              {error}
            </div>
          )}

          {/* Actions */}
          <div className="space-y-2 pt-1">
            <button
              type="button"
              disabled={submitting}
              onClick={() => handleGatewayAction("succeeded")}
              className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 cursor-pointer"
            >
              {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
              Pay {intent.currency} {grandTotal.toFixed(2)} (Simulate Success)
            </button>

            <button
              type="button"
              disabled={submitting}
              onClick={() => handleGatewayAction("failed")}
              className="w-full py-2 rounded-xl bg-slate-800 hover:bg-rose-950/70 text-slate-300 hover:text-rose-200 text-xs font-medium cursor-pointer"
            >
              Simulate Payment Failure (Releases Hold)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}