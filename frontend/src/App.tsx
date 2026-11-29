import { useState } from "react";
import { Activity, LogOut } from "lucide-react";
import { AuthGateway } from "./components/AuthGateway";
import { ClinicalOpsDashboard } from "./components/ClinicalOpsDashboard";
import { PatientWorkspace } from "./components/PatientWorkspace";
import { decodeJwtClaims, tokenStore } from "./lib/api";
import type { JwtClaims } from "./types/medcore";

export default function App() {
  const [claims, setClaims] = useState<JwtClaims | null>(() => {
    const existing = tokenStore.getAccess();
    return existing ? decodeJwtClaims(existing) : null;
  });

  if (!claims) {
    return <AuthGateway onAuthenticated={setClaims} />;
  }

  function handleLogout() {
    tokenStore.clear();
    setClaims(null);
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-4 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Activity className="w-6 h-6 text-teal-400" />
            <span className="font-bold text-white tracking-tight">MedCore Platform</span>
            <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-teal-500/15 border border-teal-500/30 text-teal-300 font-semibold">
              {claims.role}
            </span>
          </div>

          <div className="flex items-center gap-4">
            <span className="text-xs text-slate-400 hidden sm:inline">{claims.email}</span>
            <button
              onClick={handleLogout}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5 cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" />
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-8">
        {claims.role === "PATIENT" ? <PatientWorkspace /> : <ClinicalOpsDashboard />}
      </main>
    </div>
  );
}