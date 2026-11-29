/** Klient kontraktu tury bot-core (docs/api-reference.md, ADR 0001 §2). */
import { readSse } from "./sse";

export interface Citation {
  doc_id: string;
  title: string;
  locator: string;
}

export interface Final {
  intent: string;
  route: string;
  citations: Citation[];
  end_conversation: boolean;
  escalation_reason: string | null;
}

export type TurnEvent =
  | { kind: "filler"; text: string }
  | { kind: "sentence"; text: string }
  | { kind: "final"; final: Final };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Strumień skończył się bez zdarzenia `final`. */
export class StreamInterrupted extends Error {}

export async function createConversation(
  signal: AbortSignal,
): Promise<{ conversation_id: string; greeting: string }> {
  const response = await fetch("/v1/conversations", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ channel: "text" }),
    signal,
  });
  if (!response.ok) throw new ApiError(response.status, "conversation not created");
  return response.json();
}

export async function* streamTurn(
  conversationId: string,
  text: string,
  signal: AbortSignal,
): AsyncGenerator<TurnEvent> {
  const response = await fetch(`/v1/conversations/${encodeURIComponent(conversationId)}/turns`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ text }),
    signal,
  });
  const type = response.headers.get("content-type") ?? "";
  if (!response.ok || !type.startsWith("text/event-stream") || !response.body) {
    throw new ApiError(response.status, "turn rejected");
  }
  for await (const { event, data } of readSse(response.body)) {
    // Nieznane zdarzenia pomijamy bez parsowania (zgodność w przód).
    if (event === "filler" || event === "sentence") {
      const { text } = JSON.parse(data) as { text: unknown };
      if (typeof text !== "string") throw new StreamInterrupted(`bad ${event} payload`);
      yield { kind: event, text };
    } else if (event === "final") {
      yield { kind: "final", final: JSON.parse(data) as Final };
      return; // kontrakt: final jest ostatni; reszta strumienia jest ignorowana
    }
  }
  throw new StreamInterrupted("stream ended without final");
}
