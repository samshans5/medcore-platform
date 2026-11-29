import { useState } from "react";
import { Activity, Lock, Mail, Phone, UserPlus, LogIn } from "lucide-react";
import { api, decodeJwtClaims, tokenStore } from "../lib/api";
import type { JwtClaims } from "../types/medcore";

interface Props {
  onAuthenticated: (claims: JwtClaims) => void;
}

export function AuthGateway({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("karthik.nair@example.com");
  const [password, setPassword] = useState("Patient#SecurePass2026");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      if (mode === "register") {
        const res = await api.post("/iam/register/patient/", {
          email,
          full_name: fullName,
          phone,
          password,
        });
        const { access, refresh } = res.data.tokens;
        tokenStore.setTokens(access, refresh);
        const claims = decodeJwtClaims(access);
        if (claims) onAuthenticated(claims);
      } else {
        const res = await api.post("/iam/token/", { email, password });
        const { access, refresh } = res.data;
        tokenStore.setTokens(access, refresh);
        const claims = decodeJwtClaims(access);
        if (claims) onAuthenticated(claims);
      }
    } catch (err: any) {
      const detail =
        err.response?.data?.detail ||
        JSON.stringify(err.response?.data) ||
        "Authentication failed.";
      setError(detail);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-8">
        <div className="flex items-center gap-3 mb-6">
          <div className="p-2.5 rounded-xl bg-teal-500/10 border border-teal-500/30 text-teal-400">
            <Activity className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-white tracking-tight">MedCore Clinical</h1>
            <p className="text-xs text-slate-400">Multi-Tenant Care & AI Triage Platform</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 p-1 bg-slate-950 rounded-xl mb-6 border border-slate-800">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`py-2 text-sm font-medium rounded-lg transition ${
              mode === "login"
                ? "bg-teal-600 text-white shadow"
                : "text-slate-400 hover:text-white"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode("register")}
            className={`py-2 text-sm font-medium rounded-lg transition ${
              mode === "register"
                ? "bg-teal-600 text-white shadow"
                : "text-slate-400 hover:text-white"
            }`}
          >
            Patient Sign Up
          </button>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-rose-950/70 border border-rose-700 text-rose-200 text-xs">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Ananya Rao"
                  className="w-full px-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-white text-sm focus:border-teal-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Phone</label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
                  <input
                    type="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+919876543210"
                    className="w-full pl-10 pr-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-white text-sm focus:border-teal-500 focus:outline-none"
                  />
                </div>
              </div>
            </>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Email</label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full pl-10 pr-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-white text-sm focus:border-teal-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Password</label>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full pl-10 pr-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-white text-sm focus:border-teal-500 focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 rounded-lg bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition cursor-pointer"
          >
            {mode === "register" ? <UserPlus className="w-4 h-4" /> : <LogIn className="w-4 h-4" />}
            {loading
              ? "Authenticating..."
              : mode === "register"
              ? "Create Patient Account"
              : "Sign In to MedCore"}
          </button>
        </form>

        <div className="mt-6 pt-4 border-t border-slate-800 text-[11px] text-slate-400 space-y-1">
          <div className="font-semibold text-slate-300">Quick Role Switch (Local Dev):</div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setEmail("karthik.nair@example.com");
                setPassword("Patient#SecurePass2026");
              }}
              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-teal-300"
            >
              Patient Demo
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setEmail("superadmin@medcore.io");
                setPassword("MedCore#SuperAdmin2026");
              }}
              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-amber-300"
            >
              SuperAdmin Demo
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}