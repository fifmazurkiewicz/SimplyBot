/** Klient kontraktu tury bot-core (docs/api-reference.md, ADR 0001 §2) + konta (CORE-14). */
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

export interface Me {
  id: string;
  login: string;
  role: "admin" | "user";
  must_change_password: boolean;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly retryAfterSec?: number,
  ) {
    super(message);
  }
}

/** Strumień skończył się bez zdarzenia `final`. */
export class StreamInterrupted extends Error {}

function csrfToken(): string | undefined {
  const match = document.cookie.match(/(?:^|; )sb_csrf=([^;]*)/);
  return match ? decodeURIComponent(match[1]) : undefined;
}

function jsonHeaders(withCsrf = false): HeadersInit {
  const headers: Record<string, string> = { "content-type": "application/json" };
  if (withCsrf) {
    const csrf = csrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  return headers;
}

async function readError(response: Response, fallback: string): Promise<ApiError> {
  const retry = response.headers.get("Retry-After");
  const retryAfterSec = retry ? Number(retry) : undefined;
  return new ApiError(
    response.status,
    fallback,
    Number.isFinite(retryAfterSec) ? retryAfterSec : undefined,
  );
}

export async function fetchMe(signal?: AbortSignal): Promise<Me | null> {
  const response = await fetch("/v1/me", { credentials: "same-origin", signal });
  if (response.status === 401) return null;
  if (!response.ok) throw await readError(response, "me failed");
  return response.json() as Promise<Me>;
}

export async function login(
  loginName: string,
  password: string,
  signal?: AbortSignal,
): Promise<Me> {
  const response = await fetch("/v1/auth/login", {
    method: "POST",
    credentials: "same-origin",
    headers: jsonHeaders(),
    body: JSON.stringify({ login: loginName, password }),
    signal,
  });
  if (!response.ok) throw await readError(response, "login failed");
  return response.json() as Promise<Me>;
}

export async function logout(signal?: AbortSignal): Promise<void> {
  const response = await fetch("/v1/auth/logout", {
    method: "POST",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    signal,
  });
  if (!response.ok && response.status !== 204) throw await readError(response, "logout failed");
}

export async function changePassword(
  currentPassword: string,
  newPassword: string,
  signal?: AbortSignal,
): Promise<Me> {
  const response = await fetch("/v1/auth/password", {
    method: "POST",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    signal,
  });
  if (!response.ok) throw await readError(response, "password change failed");
  return response.json() as Promise<Me>;
}

export async function createConversation(
  signal: AbortSignal,
): Promise<{ conversation_id: string; greeting: string }> {
  const response = await fetch("/v1/conversations", {
    method: "POST",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: JSON.stringify({ channel: "text" }),
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readError(response, "conversation not created");
  return response.json();
}

export async function* streamTurn(
  conversationId: string,
  text: string,
  signal: AbortSignal,
): AsyncGenerator<TurnEvent> {
  const response = await fetch(`/v1/conversations/${encodeURIComponent(conversationId)}/turns`, {
    method: "POST",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: JSON.stringify({ text }),
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  const type = response.headers.get("content-type") ?? "";
  if (!response.ok || !type.startsWith("text/event-stream") || !response.body) {
    throw await readError(response, "turn rejected");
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

/**
 * CORE-12 — kontrakt PLANOWANY (TODO: uzgodnić z feat/f2-core12-api; API jeszcze nie na main).
 * GET /v1/admin/conversations i GET /v1/admin/conversations/{id}, tylko admin.
 */
export interface ConversationSummary {
  id: string;
  channel: "text" | "voice";
  started_at: string;
  ended: boolean;
  turn_count: number;
  intents: string[];
  escalation_reason: string | null;
}

export interface TranscriptTurn {
  role: "user" | "bot";
  text: string;
  intent: string | null;
}

export interface KnowledgeCall {
  query: string;
  citations: Citation[];
}

export interface ConversationDetail extends ConversationSummary {
  transcript: TranscriptTurn[];
  knowledge_calls: KnowledgeCall[];
  recording_url: string | null;
  langfuse_url: string | null;
}

export async function fetchAdminConversations(
  signal?: AbortSignal,
): Promise<ConversationSummary[]> {
  const response = await fetch("/v1/admin/conversations", {
    credentials: "same-origin",
    signal,
  });
  if (!response.ok) throw await readError(response, "conversations failed");
  const body = (await response.json()) as { conversations: ConversationSummary[] };
  return body.conversations;
}

export async function fetchAdminConversation(
  id: string,
  signal?: AbortSignal,
): Promise<ConversationDetail> {
  const response = await fetch(`/v1/admin/conversations/${encodeURIComponent(id)}`, {
    credentials: "same-origin",
    signal,
  });
  if (!response.ok) throw await readError(response, "conversation failed");
  return response.json() as Promise<ConversationDetail>;
}
