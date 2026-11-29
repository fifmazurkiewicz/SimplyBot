import { vi } from "vitest";
import turnGoodbye from "./fixtures/turn-goodbye.sse?raw";
import turnKnowledge from "./fixtures/turn-knowledge.sse?raw";
import turnNoEvidence from "./fixtures/turn-no-evidence.sse?raw";

export const GREETING = "Dzień dobry, tu SimplyBot. W czym mogę pomóc?";

// Nagrane z prawdziwego bot-core (TestClient, 2026-11-29); kontrakt: docs/api-reference.md.
const FIXTURES = {
  "turn-goodbye": turnGoodbye,
  "turn-knowledge": turnKnowledge,
  "turn-no-evidence": turnNoEvidence,
};

export function fixture(name: keyof typeof FIXTURES): string {
  return FIXTURES[name];
}

export function sse(body: string | ReadableStream<Uint8Array>): Response {
  return new Response(body, { status: 200, headers: { "content-type": "text/event-stream" } });
}

export function event(name: string, data: unknown): string {
  return `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
}

export function final(extra: Record<string, unknown> = {}): string {
  return event("final", {
    intent: "unclassified",
    route: "knowledge",
    citations: [],
    end_conversation: false,
    escalation_reason: null,
    ...extra,
  });
}

/** Strumień, który wysyła podane fragmenty i zostaje otwarty, dopóki żądanie nie zostanie przerwane. */
export function openStream(signal: AbortSignal | null | undefined, ...chunks: string[]) {
  const encoder = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      signal?.addEventListener("abort", () =>
        controller.error(new DOMException("aborted", "AbortError")),
      );
    },
  });
}

type Handler = (init: RequestInit | undefined, call: number) => Response | Promise<Response>;

const TEST_ME = {
  id: "u1",
  login: "tester",
  role: "user" as const,
  must_change_password: false,
};

/** Podmienia `fetch` na granicy sieci: auth + POST /v1/conversations i POST .../turns. */
export function fakeBotCore(turns: Handler[], start?: Handler) {
  let conversations = 0;
  let turnCalls = 0;
  let authed = true;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/v1/me")) {
      return authed
        ? Response.json(TEST_ME)
        : new Response(JSON.stringify({ detail: { error: { code: "unauthenticated" } } }), {
            status: 401,
          });
    }
    if (url.endsWith("/v1/auth/login")) {
      authed = true;
      return Response.json(TEST_ME);
    }
    if (url.endsWith("/v1/auth/logout")) {
      authed = false;
      return new Response(null, { status: 204 });
    }
    if (url.endsWith("/v1/auth/password")) {
      return Response.json(TEST_ME);
    }
    if (url.endsWith("/v1/conversations")) {
      conversations += 1;
      if (start) return start(init, conversations);
      return Response.json(
        { conversation_id: `c${conversations}`, greeting: GREETING },
        { status: 201 },
      );
    }
    const handler = turns[turnCalls] ?? turns[turns.length - 1];
    turnCalls += 1;
    return handler(init, turnCalls);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
