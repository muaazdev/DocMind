// Chat uses a dedicated streaming Route Handler at /chat-stream
// which pipes the SSE response without buffering (outside /api/ namespace
// to avoid being intercepted by the Next.js rewrite proxy)

export interface Citation {
  filename: string;
  page_number: number;
  doc_id: string;
  chunk_index: number;
}

export type StreamEvent =
  | { type: "token"; content: string }
  | { type: "citations"; citations: Citation[] }
  | { type: "done"; conversation_id: string; tokens_used: number; latency_ms: number }
  | { type: "error"; message: string };

export async function* streamChat(
  apiKey: string,
  query: string,
  collectionName: string,
  conversationId: string | null
): AsyncGenerator<StreamEvent> {
  const res = await fetch("/chat-stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": apiKey,
    },
    body: JSON.stringify({
      query,
      collection_name: collectionName,
      conversation_id: conversationId,
    }),
  });

  if (!res.ok || !res.body) {
    let message = res.statusText;
    try {
      const body = await res.json();
      message = body?.error?.message ?? message;
    } catch {
      // ignore
    }
    yield { type: "error", message };
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const payload = line.slice(6).trim();
      if (payload === "[DONE]") return;

      try {
        const event = JSON.parse(payload) as StreamEvent;
        yield event;
      } catch {
        // malformed line — skip
      }
    }
  }
}
