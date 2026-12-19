import type { DbMode, HealthResponse, StoreProfile, UiBlock } from "../types/chat";

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch("/api/health");
  if (!res.ok) {
    throw new Error(`Health check failed (${res.status})`);
  }
  return res.json();
}

export async function fetchStores(dbMode?: DbMode): Promise<StoreProfile[]> {
  const qs = dbMode ? `?db_mode=${encodeURIComponent(dbMode)}` : "";
  const res = await fetch(`/api/stores${qs}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch stores (${res.status})`);
  }
  const data = await res.json();
  return data.stores ?? [];
}

export async function runToolPreview(
  storeId: number,
  preset: string,
  dbMode: DbMode
): Promise<{ summary_text: string; ui_blocks: UiBlock[]; db_mode: DbMode }> {
  const res = await fetch("/api/tools/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ store_id: storeId, preset, db_mode: dbMode }),
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `Preview failed (${res.status})`);
  }
  return res.json();
}

export interface StreamCallbacks {
  onToolCall: (name: string) => void;
  onToolResult: (name: string, summary: string) => void;
  onUiBlock: (block: UiBlock) => void;
  onTextDelta: (delta: string) => void;
  onConfigRequired: (message: string) => void;
  onError: (message: string) => void;
  onDone: () => void;
}

export async function streamChat(
  params: {
    storeId: number;
    message: string;
    history: { role: "user" | "assistant"; content: string }[];
    dbMode: DbMode;
  },
  callbacks: StreamCallbacks
): Promise<void> {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      store_id: params.storeId,
      message: params.message,
      history: params.history,
      db_mode: params.dbMode,
    }),
  });

  if (!res.ok || !res.body) {
    throw new Error(`Chat request failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatchEvent = (rawBlock: string) => {
    const lines = rawBlock.split("\n");
    let eventType = "message";
    const dataLines: string[] = [];

    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventType = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (dataLines.length === 0) return;
    const payload = JSON.parse(dataLines.join("\n"));

    switch (eventType) {
      case "tool_call":
        callbacks.onToolCall(payload.name);
        break;
      case "tool_result":
        callbacks.onToolResult(payload.name, payload.summary);
        break;
      case "ui_block":
        callbacks.onUiBlock(payload.block);
        break;
      case "text_delta":
        callbacks.onTextDelta(payload.delta ?? "");
        break;
      case "config_required":
        callbacks.onConfigRequired(payload.message ?? "API key required.");
        break;
      case "error":
        callbacks.onError(payload.message ?? "Unknown error.");
        break;
      case "done":
        callbacks.onDone();
        break;
      default:
        break;
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sepIndex = buffer.indexOf("\n\n");
    while (sepIndex !== -1) {
      const chunk = buffer.slice(0, sepIndex).trim();
      buffer = buffer.slice(sepIndex + 2);
      if (chunk) {
        dispatchEvent(chunk);
      }
      sepIndex = buffer.indexOf("\n\n");
    }
  }
}
