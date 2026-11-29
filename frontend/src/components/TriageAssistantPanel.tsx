import { useState } from "react";
import { Bot, Sparkles, Send, CalendarCheck, ShieldAlert } from "lucide-react";
import { streamTriageChat } from "../lib/sseTriageClient";
import type { RagMatch, TimeSlot } from "../types/medcore";

interface Props {
  onSelectSlotFromAI: (slot: TimeSlot, symptomSummary: string) => void;
}

export function TriageAssistantPanel({ onSelectSlotFromAI }: Props) {
  const [prompt, setPrompt] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [statusStep, setStatusStep] = useState<string | null>(null);
  const [ragMatches, setRagMatches] = useState<RagMatch[]>([]);
  const [recommendedSlots, setRecommendedSlots] = useState<TimeSlot[]>([]);
  const [narrative, setNarrative] = useState("");
  const [lastQuery, setLastQuery] = useState("");

  async function handleRunTriage(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim() || streaming) return;

    const queryText = prompt.trim();
    setLastQuery(queryText);
    setStreaming(true);
    setStatusStep("initializing_triage");
    setRagMatches([]);
    setRecommendedSlots([]);
    setNarrative("");

    await streamTriageChat(
      { message: queryText, auto_hold_earliest_slot: false },
      {
        onStatus: (step) => setStatusStep(step),
        onRagContext: (matches) => setRagMatches(matches),
        onToolCall: (tool) => setStatusStep(`executing_tool:${tool}`),
        onToolResult: (data) => {
          if (data.available_slots) {
            setRecommendedSlots(data.available_slots);
          }
        },
        onToken: (text) => setNarrative((prev) => prev + text),
        onDone: () => {
          setStatusStep(null);
          setStreaming(false);
        },
        onError: (msg) => {
          setNarrative(`Error: ${msg}`);
          setStatusStep(null);
          setStreaming(false);
        },
      }
    );
  }

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-lg bg-indigo-500/15 text-indigo-400 border border-indigo-500/30">
            <Bot className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-white">AI Clinical Triage Orchestrator</h2>
            <p className="text-xs text-slate-400">
              pgvector RAG protocol matching + real-time slot tool-calling
            </p>
          </div>
        </div>
        {statusStep && (
          <span className="text-xs px-2.5 py-1 rounded-full bg-indigo-950 border border-indigo-700 text-indigo-300 animate-pulse">
            {statusStep}
          </span>
        )}
      </div>

      <form onSubmit={handleRunTriage} className="flex gap-2 mb-4">
        <input
          type="text"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Describe symptoms (e.g., chest tightness and palpitations after stairs)..."
          className="flex-1 px-4 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={streaming}
          className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-semibold flex items-center gap-2 cursor-pointer"
        >
          <Send className="w-4 h-4" />
          Triage
        </button>
      </form>

      {ragMatches.length > 0 && (
        <div className="mb-4 p-3 rounded-xl bg-slate-950/80 border border-slate-800">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-indigo-400 mb-1.5 flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5" />
            Matched Clinical Protocols (pgvector Cosine Similarity)
          </div>
          <div className="flex flex-wrap gap-2">
            {ragMatches.map((m) => (
              <span
                key={m.chunk_id}
                className="text-xs px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-slate-200"
              >
                {m.title} ({m.specialty_name ?? "General"}) •{" "}
                <strong className="text-teal-400">{(m.similarity * 100).toFixed(0)}%</strong>
              </span>
            ))}
          </div>
        </div>
      )}

      {narrative && (
        <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-200 leading-relaxed whitespace-pre-line mb-4">
          {narrative}
        </div>
      )}

      {recommendedSlots.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold text-teal-400">
            Live Open Slots Discovered by Agent:
          </div>
          <div className="grid sm:grid-cols-2 gap-2.5">
            {recommendedSlots.slice(0, 4).map((slot) => (
              <button
                key={slot.id}
                type="button"
                onClick={() => onSelectSlotFromAI(slot, lastQuery)}
                className="p-3 rounded-xl bg-slate-950 hover:bg-slate-800/80 border border-teal-800/60 text-left transition flex items-center justify-between cursor-pointer"
              >
                <div>
                  <div className="text-xs font-semibold text-white">
                    Dr. {slot.specialist_name}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {slot.branch_name} • {new Date(slot.start_at).toLocaleString()}
                  </div>
                </div>
                <span className="px-2.5 py-1 rounded-lg bg-teal-600/20 text-teal-300 text-xs font-semibold flex items-center gap-1">
                  <CalendarCheck className="w-3.5 h-3.5" />
                  Book
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="mt-4 flex items-center gap-1.5 text-[11px] text-slate-500">
        <ShieldAlert className="w-3.5 h-3.5 text-amber-500" />
        AI triage assists specialist routing only. Seek immediate emergency care for acute distress.
      </div>
    </div>
  );
}