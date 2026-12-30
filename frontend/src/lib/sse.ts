import type { ChatStreamEvent, PipelineStreamEvent } from "./types";
import { API_BASE_URL } from "./utils";

export interface PipelineStreamHandlers {
  onEvent: (evt: PipelineStreamEvent) => void;
  onStatusChange?: (status: "connected" | "connecting" | "offline") => void;
}

export function subscribePipelineEvents(handlers: PipelineStreamHandlers): () => void {
  if (typeof window === "undefined") return () => {};

  let source: EventSource | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let closed = false;

  const connect = () => {
    if (closed) return;
    handlers.onStatusChange?.("connecting");
    try {
      source = new EventSource(`${API_BASE_URL}/api/v1/stream/events`);
    } catch {
      handlers.onStatusChange?.("offline");
      retryTimer = setTimeout(connect, 5000);
      return;
    }

    source.onopen = () => {
      handlers.onStatusChange?.("connected");
    };

    const handleNamed = (eventName: string) => (ev: MessageEvent) => {
      let data: Record<string, unknown> = {};
      try {
        data = JSON.parse(ev.data);
      } catch {
        data = { raw: ev.data };
      }
      handlers.onEvent({
        event: eventName,
        data,
        receivedAt: new Date().toISOString(),
      });
    };

    const eventTypes = [
      "frame_processed",
      "event_logged",
      "alert_raised",
      "session_complete",
    ];
    eventTypes.forEach((t) => source?.addEventListener(t, handleNamed(t) as EventListener));

    source.onmessage = (ev) => {
      let data: Record<string, unknown> = {};
      try {
        data = JSON.parse(ev.data);
      } catch {
        data = { raw: ev.data };
      }
      const eventName = String(data.type ?? data.event ?? "message");
      handlers.onEvent({
        event: eventName,
        data,
        receivedAt: new Date().toISOString(),
      });
    };

    source.onerror = () => {
      handlers.onStatusChange?.("offline");
      source?.close();
      source = null;
      if (!closed) {
        retryTimer = setTimeout(connect, 5000);
      }
    };
  };

  connect();

  return () => {
    closed = true;
    if (retryTimer) clearTimeout(retryTimer);
    source?.close();
  };
}

export interface ChatStreamPayload {
  session_id?: string | null;
  video_id?: string | null;
  message: string;
  history?: Array<{ role: "user" | "assistant"; content: string }>;
}

export async function streamAnalystChat(
  payload: ChatStreamPayload,
  onEvent: (evt: ChatStreamEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/v1/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Chat API error ${res.status}: ${text || res.statusText}`);
  }

  if (!res.body) {
    // Fallback if non-streaming JSON returned
    const json = await res.json();
    if (json?.answer || json?.message) {
      onEvent({ type: "token", text: String(json.answer || json.message) });
    }
    onEvent({ type: "done" });
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line || line.startsWith(":")) continue;
      if (line.startsWith("data:")) {
        const dataStr = line.slice(5).trim();
        if (!dataStr || dataStr === "[DONE]") {
          if (dataStr === "[DONE]") onEvent({ type: "done" });
          continue;
        }
        try {
          const parsed = JSON.parse(dataStr) as ChatStreamEvent;
          onEvent(parsed);
        } catch {
          onEvent({ type: "token", text: dataStr });
        }
      }
    }
  }

  if (buffer.trim().startsWith("data:")) {
    const dataStr = buffer.trim().slice(5).trim();
    if (dataStr && dataStr !== "[DONE]") {
      try {
        onEvent(JSON.parse(dataStr) as ChatStreamEvent);
      } catch {
        onEvent({ type: "token", text: dataStr });
      }
    }
  }
}
