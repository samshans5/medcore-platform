import { useEffect, useState } from "react";
import { Stethoscope, CheckCircle, PlayCircle, XCircle, RefreshCw } from "lucide-react";
import { api } from "../lib/api";
import type { Appointment } from "../types/medcore";

export function ClinicalOpsDashboard() {
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function loadQueue() {
    const res = await api.get<Appointment[]>("/clinical/appointments/");
    setAppointments(res.data);
  }

  useEffect(() => {
    loadQueue();
  }, []);

  async function transitionStatus(id: string, nextStatus: Appointment["status"]) {
    setError(null);
    try {
      await api.patch(`/clinical/appointments/${id}/status/`, { status: nextStatus });
      await loadQueue();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Invalid state transition.");
    }
  }

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6">
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-2.5">
          <Stethoscope className="w-5 h-5 text-amber-400" />
          <div>
            <h2 className="text-base font-bold text-white">Clinical Operations & Encounter Queue</h2>
            <p className="text-xs text-slate-400">
              Enforces server-side Appointment state machine transitions
            </p>
          </div>
        </div>
        <button
          onClick={loadQueue}
          className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5 cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh Queue
        </button>
      </div>

      {error && (
        <div className="mb-4 p-3 rounded-lg bg-rose-950 border border-rose-700 text-rose-200 text-xs">
          {error}
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
              <th className="py-3 px-3">Patient</th>
              <th className="py-3 px-3">Specialist / Branch</th>
              <th className="py-3 px-3">Slot Time</th>
              <th className="py-3 px-3">Chief Complaint</th>
              <th className="py-3 px-3">State</th>
              <th className="py-3 px-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800 text-sm">
            {appointments.map((a) => (
              <tr key={a.id} className="hover:bg-slate-950/60">
                <td className="py-3 px-3">
                  <div className="font-semibold text-white">{a.patient_name}</div>
                  <div className="text-xs text-slate-400">{a.patient_email}</div>
                </td>
                <td className="py-3 px-3">
                  <div className="text-slate-200">Dr. {a.specialist_name}</div>
                  <div className="text-xs text-slate-400">{a.branch_name}</div>
                </td>
                <td className="py-3 px-3 text-xs text-slate-300">
                  {new Date(a.slot_start).toLocaleString()}
                </td>
                <td className="py-3 px-3 text-xs text-slate-300 max-w-xs truncate">
                  {a.chief_complaint || "—"}
                </td>
                <td className="py-3 px-3">
                  <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-800 text-amber-300 uppercase">
                    {a.status}
                  </span>
                </td>
                <td className="py-3 px-3 text-right space-x-1.5">
                  {a.status === "scheduled" && (
                    <button
                      onClick={() => transitionStatus(a.id, "checked_in")}
                      className="px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs inline-flex items-center gap-1 cursor-pointer"
                    >
                      <CheckCircle className="w-3 h-3" /> Check In
                    </button>
                  )}
                  {a.status === "checked_in" && (
                    <button
                      onClick={() => transitionStatus(a.id, "in_progress")}
                      className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-xs inline-flex items-center gap-1 cursor-pointer"
                    >
                      <PlayCircle className="w-3 h-3" /> Start Consult
                    </button>
                  )}
                  {a.status === "in_progress" && (
                    <button
                      onClick={() => transitionStatus(a.id, "completed")}
                      className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs inline-flex items-center gap-1 cursor-pointer"
                    >
                      <CheckCircle className="w-3 h-3" /> Complete
                    </button>
                  )}
                  {(a.status === "scheduled" || a.status === "checked_in") && (
                    <button
                      onClick={() => transitionStatus(a.id, "cancelled")}
                      className="px-2.5 py-1 rounded bg-rose-900 hover:bg-rose-800 text-rose-200 text-xs inline-flex items-center gap-1 cursor-pointer"
                    >
                      <XCircle className="w-3 h-3" /> Cancel
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}