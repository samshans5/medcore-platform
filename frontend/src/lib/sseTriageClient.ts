import { tokenStore } from "./api";
import type { RagMatch, Specialist, TimeSlot } from "../types/medcore";

export interface TriageStreamCallbacks {
  onStatus?: (step: string) => void;
  onRagContext?: (matches: RagMatch[]) => void;
  onToolCall?: (tool: string, args: Record<string, unknown>) => void;
  onToolResult?: (data: {
    specialists?: Specialist[];
    available_slots?: TimeSlot[];
    booked?: boolean;
    appointment?: { id: string };
  }) => void;
  onToken?: (text: string) => void;
  onDone?: (sessionId: string) => void;
  onError?: (message: string) => void;
}

export async function streamTriageChat(
  payload: {
    message: string;
    hospital_id?: string | null;
    auto_hold_earliest_slot?: boolean;
  },
  callbacks: TriageStreamCallbacks
): Promise<void> {
  const token = tokenStore.getAccess();
  const response = await fetch("/api/v1/triage/chat/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok || !response.body) {
    callbacks.onError?.(`AI Triage request failed (HTTP ${response.status})`);
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      if (!frame.trim()) continue;
      let eventType = "message";
      let dataLine = "";

      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLine += line.slice(5).trim();
        }
      }

      if (!dataLine) continue;
      const parsed = JSON.parse(dataLine);

      switch (eventType) {
        case "status":
          callbacks.onStatus?.(parsed.step);
          break;
        case "rag_context":
          callbacks.onRagContext?.(parsed.matches ?? []);
          break;
        case "tool_call":
          callbacks.onToolCall?.(parsed.tool, parsed);
          break;
        case "tool_result":
          callbacks.onToolResult?.(parsed);
          break;
        case "token":
          callbacks.onToken?.(parsed.text ?? "");
          break;
        case "done":
          callbacks.onDone?.(parsed.session_id);
          break;
      }
    }
  }
}