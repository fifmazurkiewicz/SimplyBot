import type { SessionState } from "./analyzeApi";
/** Klient kontraktu tury bot-core (docs/api-reference.md, ADR 0001 §2) + konta (CORE-14). */
import { readSse } from "./sse";
import type { VoiceMode } from "./voiceMode";

export interface Citation {
  doc_id: string;
  title: string;
  /** Etykieta do wyświetlania (Ragger `source.label`); nie parsować. */
  locator: string;
  /** RG-CITATION-SCHEMA: pola strukturalne, obecne tylko gdy Ragger je zwrócił. */
  chunk_id?: string;
  page?: number;
  page_end?: number;
  section?: string;
  /** SHA-256 treści fragmentu: wersja cytowanego tekstu. */
  content_hash?: string;
  url?: string;
}

/** Dodatkowe szczegóły cytatu ponad etykietę: zakres stron, sekcja, skrót wersji treści. */
export function citationDetails(c: Citation): string | null {
  const parts: string[] = [];
  if (typeof c.page === "number" && typeof c.page_end === "number" && c.page_end > c.page) {
    parts.push(`strony ${c.page}–${c.page_end}`);
  }
  if (c.section?.trim()) parts.push(`sekcja: ${c.section.trim()}`);
  if (c.content_hash) parts.push(`wersja treści: ${c.content_hash.slice(0, 8)}`);
  return parts.length > 0 ? parts.join(" · ") : null;
}

export interface Final {
  intent: string;
  route: string;
  citations: Citation[];
  end_conversation: boolean;
  escalation_reason: string | null;
  /** F4: bot dopyta zamiast cytować — UI nie pokazuje „brak źródeł”. */
  clarification_needed: boolean;
  /** Pełna odpowiedź Raggera (search) — podgląd operatorski. */
  ragger_response: Record<string, unknown> | null;
  /** Strukturalna odpowiedź answerera (gdy użyty). */
  knowledge_answer: Record<string, unknown> | null;
  /** Slot produktu sesji z bot-core (`docs/products-catalog.md`, feat/product-context). */
  product_id: string | null;
}

/** Etykiety handlowe (skrót katalogu) — chip UI; nieznane id pokazywane dosłownie. */
export const PRODUCT_LABELS: Record<string, string> = {
  pko_konto_za_zero: "PKO Konto za Zero",
  pko_konto_dla_mlodych: "PKO Konto dla Młodych",
  pko_konto_bez_granic: "PKO Konto bez Granic",
  konto_aurum: "Konto Aurum",
};

export function productLabel(productId: string): string {
  return PRODUCT_LABELS[productId] ?? productId;
}

/** Niepusty string → id; brak/null/śmieci → null. */
export function asProductId(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value.trim() : null;
}

export interface ConversationCreated {
  conversation_id: string;
  greeting: string;
  /** D-125: grupa dokumentów rozmowy (domyślna konta, jeśli nie podano). */
  doc_group?: string;
  /** Zawsze null na create; po deklaracji produktu id idzie w SSE `final`. */
  product_id: string | null;
}

export type TurnEvent =
  | { kind: "filler"; text: string }
  | { kind: "sentence"; text: string }
  | { kind: "delta"; text: string }
  | { kind: "retract" }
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

/** CSRF z cookie sesji (D-61) — też dla voice gateway (`start.csrf_token`). */
export function csrfToken(): string | undefined {
  const match = document.cookie.match(/(?:^|; )sb_csrf=([^;]*)/);
  return match ? decodeURIComponent(match[1]) : undefined;
}

function jsonHeaders(withCsrf = false): HeadersInit {
  const headers: Record<string, string> = {
    "content-type": "application/json",
  };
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
  const response = await fetch("/v1/me", {
    credentials: "same-origin",
    signal,
  });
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
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
    signal,
  });
  if (!response.ok) {
    let code = "password change failed";
    try {
      const body = (await response.json()) as {
        detail?: { error?: { code?: string } };
      };
      if (body.detail?.error?.code) code = body.detail.error.code;
    } catch {
      /* ignore parse errors */
    }
    throw new ApiError(response.status, code);
  }
  return response.json() as Promise<Me>;
}

export interface AccountSummary {
  id: string;
  login: string;
  role: "admin" | "user";
  must_change_password: boolean;
}

export async function fetchAccounts(signal?: AbortSignal): Promise<AccountSummary[]> {
  const response = await fetch("/v1/accounts", {
    credentials: "same-origin",
    signal,
  });
  if (!response.ok) throw await readError(response, "accounts failed");
  const body = (await response.json()) as { accounts: AccountSummary[] };
  return body.accounts;
}

export interface AnswerPrompts {
  text: string;
  voice: string;
  text_is_custom: boolean;
  voice_is_custom: boolean;
  defaults: { text: string; voice: string };
}

export async function fetchAnswerPrompts(signal?: AbortSignal): Promise<AnswerPrompts> {
  const response = await fetch("/v1/admin/settings/prompts", {
    credentials: "same-origin",
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (response.status === 403) throw new ApiError(403, "forbidden");
  if (!response.ok) throw await readError(response, "prompts failed");
  return response.json() as Promise<AnswerPrompts>;
}

export interface BotProfileSummary {
  id: string;
  name: string;
  default: boolean;
  /** Głos i tempo profilu (wartości „z profilu”). */
  elevenlabs_voice_id?: string;
  speech_rate?: number;
}

export interface VoiceOption {
  id: string;
  name: string;
  /** Kod języka (np. "pl") albo pusty. */
  language: string;
  preview_url: string | null;
}

export interface VoiceListResponse {
  /** `elevenlabs` = pełna lista dostawcy; `profiles` = tylko głosy z profili bota. */
  source: "elevenlabs" | "profiles";
  voices: VoiceOption[];
}

/** Lista głosów z voice gateway (klucz ElevenLabs zostaje na serwerze). */
export async function fetchVoices(signal?: AbortSignal): Promise<VoiceListResponse> {
  const response = await fetch("/v1/voice/voices", {
    credentials: "same-origin",
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readError(response, "voice list failed");
  return response.json() as Promise<VoiceListResponse>;
}

/** ID z biblioteki ElevenLabs: same litery i cyfry (ta sama reguła co w voice gateway). */
export const VOICE_ID_PATTERN = /^[A-Za-z0-9]{10,40}$/;

const VOICE_CHECK_MESSAGES: Record<string, string> = {
  voice_not_found:
    "Nie ma głosu o tym ID. Sprawdź ID albo dodaj głos do swojej biblioteki ElevenLabs.",
  voice_no_access: "Brak dostępu do tego głosu w ElevenLabs.",
  invalid_voice_id: "ID głosu to 10–40 liter i cyfr, bez spacji i innych znaków.",
};

export type VoiceCheck =
  | { status: "ok"; voice: VoiceOption }
  /** `unavailable` = nie udało się sprawdzić; nie blokuje zapisu ani rozmowy. */
  | { status: "rejected" | "unavailable"; message: string };

export async function checkVoice(id: string, signal?: AbortSignal): Promise<VoiceCheck> {
  if (!VOICE_ID_PATTERN.test(id)) {
    return {
      status: "rejected",
      message: VOICE_CHECK_MESSAGES.invalid_voice_id,
    };
  }
  const unavailable: VoiceCheck = {
    status: "unavailable",
    message: "Nie udało się teraz sprawdzić ID głosu. Sprawdzimy je przy połączeniu.",
  };
  try {
    const response = await fetch(`/v1/voice/voices/${id}`, {
      credentials: "same-origin",
      signal,
    });
    if (response.ok) return { status: "ok", voice: (await response.json()) as VoiceOption };
    const body = (await response.json().catch(() => null)) as {
      detail?: { code?: string };
    } | null;
    const message = VOICE_CHECK_MESSAGES[body?.detail?.code ?? ""];
    return message ? { status: "rejected", message } : unavailable;
  } catch {
    return unavailable;
  }
}

export interface BotProfilesResponse {
  profiles: BotProfileSummary[];
  default_profile_id: string;
}

export async function fetchBotProfiles(signal?: AbortSignal): Promise<BotProfilesResponse> {
  const response = await fetch("/v1/bot-profiles", {
    credentials: "same-origin",
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readError(response, "bot profiles failed");
  return response.json() as Promise<BotProfilesResponse>;
}

export interface AdminBotProfile {
  id: string;
  name: string;
  elevenlabs_voice_id: string;
  speech_rate: number;
  voice_prompt: string | null;
  default: boolean;
  /** D-127: opcje Gemini Live ustawiane przez admina (wysyłane tylko, gdy model je wspiera). */
  live_temperature?: number | null;
  live_affective_dialog?: boolean;
  live_proactive_audio?: boolean | null;
}

export interface AdminBotProfilesResponse {
  profiles: AdminBotProfile[];
  defaults: AdminBotProfile[];
  live_capabilities?: Partial<Record<LiveCapability, boolean>>;
}

export async function fetchAdminBotProfiles(
  signal?: AbortSignal,
): Promise<AdminBotProfilesResponse> {
  const response = await fetch("/v1/admin/settings/bot-profiles", {
    credentials: "same-origin",
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (response.status === 403) throw new ApiError(403, "forbidden");
  if (!response.ok) throw await readError(response, "admin bot profiles failed");
  return response.json() as Promise<AdminBotProfilesResponse>;
}

export async function saveAdminBotProfiles(
  body: { profiles: AdminBotProfile[] } | { reset: true },
  signal?: AbortSignal,
): Promise<AdminBotProfilesResponse> {
  const response = await fetch("/v1/admin/settings/bot-profiles", {
    method: "PUT",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: JSON.stringify(body),
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (response.status === 403) throw new ApiError(403, "forbidden");
  if (!response.ok) throw await readError(response, "admin bot profiles save failed");
  return response.json() as Promise<AdminBotProfilesResponse>;
}

/** F3: nadpisania głosu per konto (`null` = dziedzicz z profilu bota). */
export interface VoiceSettings {
  profile_id: string | null;
  elevenlabs_voice_id: string | null;
  speech_rate: number | null;
  /** D-109: domyślny tryb rozmowy (Ustawienia → Głos); brak = chained_elevenlabs. */
  voice_mode?: VoiceMode | null;
  /** D-127: ustawienia Gemini Live (null = domyślne modelu / serwera). */
  live?: LiveSettings;
}

export type LiveCapability =
  | "language_code"
  | "affective_dialog"
  | "proactive_audio"
  | "temperature";
export type LiveSensitivity = "low" | "high";
export type LivePace = "slow" | "normal" | "fast";

/** Biała lista ustawień Live; model, instrukcja i narzędzia nigdy nie pochodzą z klienta. */
export interface LiveSettings {
  voice_name: string | null;
  language_code: string | null;
  silence_ms: number | null;
  start_sensitivity: LiveSensitivity | null;
  end_sensitivity: LiveSensitivity | null;
  pace: LivePace | null;
}

export const EMPTY_LIVE_SETTINGS: LiveSettings = {
  voice_name: null,
  language_code: null,
  silence_ms: null,
  start_sensitivity: null,
  end_sensitivity: null,
  pace: null,
};

export interface LiveOptions {
  voices: string[];
  languages: string[];
  silence_ms_min: number;
  silence_ms_max: number;
  capabilities: Partial<Record<LiveCapability, boolean>>;
  audition_url: string;
}

export async function fetchLiveOptions(signal?: AbortSignal): Promise<LiveOptions> {
  const response = await fetch("/v1/live/options", {
    credentials: "same-origin",
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readError(response, "live options failed");
  return response.json() as Promise<LiveOptions>;
}

export async function fetchVoiceSettings(signal?: AbortSignal): Promise<VoiceSettings> {
  const response = await fetch("/v1/me/voice-settings", {
    credentials: "same-origin",
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readError(response, "voice settings failed");
  return response.json() as Promise<VoiceSettings>;
}

export async function saveVoiceSettings(
  body: VoiceSettings,
  signal?: AbortSignal,
): Promise<VoiceSettings> {
  const response = await fetch("/v1/me/voice-settings", {
    method: "PUT",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: JSON.stringify(body),
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readError(response, "voice settings save failed");
  return response.json() as Promise<VoiceSettings>;
}

export async function resetVoiceSettings(signal?: AbortSignal): Promise<void> {
  const response = await fetch("/v1/me/voice-settings", {
    method: "DELETE",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok && response.status !== 204) {
    throw await readError(response, "voice settings reset failed");
  }
}

export async function saveAnswerPrompts(
  body: {
    text?: string;
    voice?: string;
    reset_text?: boolean;
    reset_voice?: boolean;
  },
  signal?: AbortSignal,
): Promise<AnswerPrompts> {
  const response = await fetch("/v1/admin/settings/prompts", {
    method: "PUT",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: JSON.stringify(body),
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (response.status === 403) throw new ApiError(403, "forbidden");
  if (!response.ok) throw await readError(response, "prompts save failed");
  return response.json() as Promise<AnswerPrompts>;
}

export async function createAccount(
  input: {
    login: string;
    password: string;
    role: "admin" | "user";
    must_change_password?: boolean;
  },
  signal?: AbortSignal,
): Promise<AccountSummary> {
  const response = await fetch("/v1/accounts", {
    method: "POST",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: JSON.stringify({
      login: input.login,
      password: input.password,
      role: input.role,
      must_change_password: input.must_change_password ?? true,
    }),
    signal,
  });
  if (!response.ok) {
    let code = "account create failed";
    try {
      const body = (await response.json()) as {
        detail?: { error?: { code?: string } };
      };
      if (body.detail?.error?.code) code = body.detail.error.code;
    } catch {
      /* ignore parse errors */
    }
    throw new ApiError(response.status, code);
  }
  return response.json() as Promise<AccountSummary>;
}

export async function createConversation(
  signal: AbortSignal,
  docGroup?: string,
): Promise<ConversationCreated> {
  const response = await fetch("/v1/conversations", {
    method: "POST",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: JSON.stringify(docGroup ? { channel: "text", doc_group: docGroup } : { channel: "text" }),
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readError(response, "conversation not created");
  const body = (await response.json()) as {
    conversation_id: string;
    greeting: string;
    product_id?: unknown;
    doc_group?: string;
  };
  return {
    conversation_id: body.conversation_id,
    greeting: body.greeting,
    doc_group: body.doc_group,
    product_id: asProductId(body.product_id),
  };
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
  if (response.status === 403) throw new ApiError(403, "forbidden");
  const type = response.headers.get("content-type") ?? "";
  if (!response.ok || !type.startsWith("text/event-stream") || !response.body) {
    throw await readError(response, "turn rejected");
  }
  for await (const { event, data } of readSse(response.body)) {
    // Nieznane zdarzenia pomijamy bez parsowania (zgodność w przód).
    if (event === "retract") {
      yield { kind: "retract" };
    } else if (event === "filler" || event === "sentence" || event === "delta") {
      const { text } = JSON.parse(data) as { text: unknown };
      if (typeof text !== "string") throw new StreamInterrupted(`bad ${event} payload`);
      yield { kind: event, text };
    } else if (event === "final") {
      yield { kind: "final", final: parseFinal(data) };
      return; // kontrakt: final jest ostatni; reszta strumienia jest ignorowana
    }
  }
  throw new StreamInterrupted("stream ended without final");
}

/** Kilka trafień Raggera z tego samego dokumentu/miejsca daje identyczne źródła: pokazujemy raz. */
export function dedupeCitations(citations: Citation[]): Citation[] {
  const seen = new Set<string>();
  return citations.filter((c) => {
    // Ta sama etykieta, ale inna wersja treści (reindeks) to osobne źródło.
    const key = `${c.doc_id}|${c.locator}|${c.content_hash ?? ""}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** Tylko cytaty z niepustym doc_id i title — bez fałszywych „Dokument” / pustych etykiet. */
export function realCitations(citations: Citation[]): Citation[] {
  return dedupeCitations(citations.filter((c) => c.doc_id.trim() !== "" && c.title.trim() !== ""));
}

function asObjectOrNull(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

/** Normalizuje `citations` z SSE `final` (brak/null → []) i opcjonalne `product_id`. */
function parseFinal(data: string): Final {
  const raw = JSON.parse(data) as Partial<Final> & {
    citations?: unknown;
    product_id?: unknown;
    clarification_needed?: unknown;
    knowledge_answer?: unknown;
  };
  const valid = Array.isArray(raw.citations)
    ? raw.citations.filter(
        (item): item is Citation =>
          !!item &&
          typeof item === "object" &&
          typeof (item as Citation).doc_id === "string" &&
          typeof (item as Citation).title === "string" &&
          typeof (item as Citation).locator === "string",
      )
    : [];
  const citations = realCitations(valid);
  const knowledge_answer = asObjectOrNull(raw.knowledge_answer);
  const clarificationFromAnswer = knowledge_answer?.needs_clarification === true;
  return {
    intent: typeof raw.intent === "string" ? raw.intent : "",
    route: typeof raw.route === "string" ? raw.route : "",
    citations,
    end_conversation: Boolean(raw.end_conversation),
    escalation_reason:
      typeof raw.escalation_reason === "string" || raw.escalation_reason === null
        ? (raw.escalation_reason ?? null)
        : null,
    clarification_needed: raw.clarification_needed === true || clarificationFromAnswer,
    ragger_response: asObjectOrNull(raw.ragger_response),
    knowledge_answer,
    product_id: asProductId(raw.product_id),
  };
}

/** CORE-12 — żywe API bot-core: GET /v1/admin/conversations[/{id}], tylko admin. */
export interface ConversationSummary {
  id: string;
  channel: "text" | "voice";
  voice_mode: VoiceMode | null;
  created_at: string;
  escalated: boolean;
  summary: string;
}

export interface TranscriptTurn {
  role: "user" | "bot";
  text: string;
  intent: string | null;
  citations: Citation[];
  ragger_response: Record<string, unknown> | null;
  knowledge_answer: Record<string, unknown> | null;
}

export interface ConversationDetail {
  id: string;
  channel: "text" | "voice";
  voice_mode: VoiceMode | null;
  created_at: string;
  ended: boolean;
  escalated: boolean;
  escalation_reason: string | null;
  transcript: TranscriptTurn[];
  trace_id: string | null;
  langfuse_url: string | null;
  has_recording: boolean;
}

export function adminConversationRecordingUrl(id: string): string {
  return `/v1/admin/conversations/${encodeURIComponent(id)}/recording`;
}

interface AdminListRow {
  conversation_id: string;
  channel: "text" | "voice";
  voice_mode?: VoiceMode | null;
  created_at: string;
  escalated: boolean;
  summary: string;
}

interface AdminTurnRow {
  role: "user" | "bot";
  text: string;
  intent?: string;
  citations?: Citation[];
  ragger_response?: Record<string, unknown> | null;
  knowledge_answer?: Record<string, unknown> | null;
}

interface AdminDetailRow {
  conversation_id: string;
  channel: "text" | "voice";
  voice_mode?: VoiceMode | null;
  created_at: string;
  ended: boolean;
  escalated: boolean;
  escalation_reason?: string;
  turns: AdminTurnRow[];
  trace_id?: string;
  langfuse_url?: string;
  has_recording?: boolean;
}

function mapSummary(row: AdminListRow): ConversationSummary {
  return {
    id: row.conversation_id,
    channel: row.channel,
    voice_mode: row.voice_mode ?? null,
    created_at: row.created_at,
    escalated: row.escalated,
    summary: row.summary,
  };
}

function mapDetail(row: AdminDetailRow): ConversationDetail {
  return {
    id: row.conversation_id,
    channel: row.channel,
    voice_mode: row.voice_mode ?? null,
    created_at: row.created_at,
    ended: row.ended,
    escalated: row.escalated,
    escalation_reason: row.escalation_reason ?? null,
    transcript: row.turns.map((turn) => ({
      role: turn.role,
      text: turn.text,
      intent: turn.intent ?? null,
      citations: realCitations(turn.citations ?? []),
      ragger_response: asObjectOrNull(turn.ragger_response),
      knowledge_answer: asObjectOrNull(turn.knowledge_answer),
    })),
    trace_id: row.trace_id?.trim() ? row.trace_id : null,
    langfuse_url: row.langfuse_url ?? null,
    has_recording: Boolean(row.has_recording),
  };
}

export async function fetchAdminConversations(
  signal?: AbortSignal,
  channel?: "text" | "voice",
): Promise<ConversationSummary[]> {
  const query = channel ? `?channel=${encodeURIComponent(channel)}` : "";
  const response = await fetch(`/v1/admin/conversations${query}`, {
    credentials: "same-origin",
    signal,
  });
  if (!response.ok) throw await readError(response, "conversations failed");
  const body = (await response.json()) as { conversations: AdminListRow[] };
  return body.conversations.map(mapSummary);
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
  return mapDetail((await response.json()) as AdminDetailRow);
}

/** D-105 — ślad Debug per tura (tylko admin). */
export interface DebugTurn {
  index: number;
  user_text: string;
  bot_text: string;
  intent: string | null;
  debug: Record<string, unknown> | null;
  latency_ms?: Record<string, number> | null;
}

export interface DebugConversation {
  conversation_id: string;
  channel: "text" | "voice";
  created_at: string;
  product_id: string | null;
  profile_id: string | null;
  turns: DebugTurn[];
}

interface AdminDebugRow {
  conversation_id: string;
  channel: "text" | "voice";
  created_at: string;
  product_id?: string | null;
  profile_id?: string | null;
  turns: Array<{
    index: number;
    user_text: string;
    bot_text: string;
    intent?: string | null;
    debug?: Record<string, unknown> | null;
    latency_ms?: Record<string, number> | null;
  }>;
}

export async function fetchAdminConversationDebug(
  id: string,
  signal?: AbortSignal,
): Promise<DebugConversation> {
  const response = await fetch(`/v1/admin/conversations/${encodeURIComponent(id)}/debug`, {
    credentials: "same-origin",
    signal,
  });
  if (!response.ok) throw await readError(response, "debug failed");
  const row = (await response.json()) as AdminDebugRow;
  return {
    conversation_id: row.conversation_id,
    channel: row.channel,
    created_at: row.created_at,
    product_id: row.product_id ?? null,
    profile_id: row.profile_id ?? null,
    turns: row.turns.map((turn) => ({
      index: turn.index,
      user_text: turn.user_text,
      bot_text: turn.bot_text,
      intent: turn.intent ?? null,
      debug: turn.debug ?? null,
      latency_ms: turn.latency_ms ?? null,
    })),
  };
}

/** F1 — dokumenty grupy simplybot (admin). */
export interface GroupDocument {
  doc_id: string;
  filename: string;
  title: string;
  status: string;
  job_id: string | null;
  version?: number;
  /** ISO-8601; brak przy starszym Raggerze (kontrakt < 2.1.0). */
  created_at?: string | null;
  updated_at?: string | null;
}

export interface GroupDocumentJob {
  job_id: string;
  doc_id: string;
  status: string;
  chunks_count: number;
  error_code: string | null;
}

async function readDetailError(response: Response, fallback: string): Promise<ApiError> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.trim()) {
      const { retryAfterSec } = await readError(response, fallback);
      return new ApiError(response.status, body.detail.trim(), retryAfterSec);
    }
  } catch {
    /* ignore parse errors */
  }
  return readError(response, fallback);
}

export interface GroupDocumentsListing {
  documents: GroupDocument[];
  /** Formaty i limit uploadu z serwera (flaga DOCX); brak pola = tylko PDF. */
  upload: { formats: string[]; max_bytes: number };
}

export const DEFAULT_GROUP_UPLOAD = {
  formats: ["pdf"],
  max_bytes: 25 * 1024 * 1024,
};

function groupQuery(groupId?: string): string {
  return groupId ? `?group_id=${encodeURIComponent(groupId)}` : "";
}

export async function fetchGroupDocuments(
  groupId?: string,
  signal?: AbortSignal,
): Promise<GroupDocumentsListing> {
  const response = await fetch(`/v1/group-documents${groupQuery(groupId)}`, {
    credentials: "same-origin",
    signal,
  });
  if (!response.ok) throw await readDetailError(response, "group documents failed");
  const body = (await response.json()) as {
    documents: GroupDocument[];
    upload?: GroupDocumentsListing["upload"];
  };
  return {
    documents: body.documents,
    upload: body.upload ?? DEFAULT_GROUP_UPLOAD,
  };
}

export async function uploadGroupDocument(
  file: File,
  groupId?: string,
  signal?: AbortSignal,
): Promise<GroupDocument[]> {
  const form = new FormData();
  form.append("file", file, file.name);
  const headers: Record<string, string> = {};
  const csrf = csrfToken();
  if (csrf) headers["X-CSRF-Token"] = csrf;
  const response = await fetch(`/v1/group-documents${groupQuery(groupId)}`, {
    method: "POST",
    credentials: "same-origin",
    headers,
    body: form,
    signal,
  });
  if (!response.ok) throw await readDetailError(response, "upload failed");
  const body = (await response.json()) as { documents: GroupDocument[] };
  return body.documents;
}

/** Analiza, która zniknie razem z dokumentem; `shared` = dotyczy też innych dokumentów. */
export interface DocumentAnalysis {
  session_id: string;
  scope: "document" | "group";
  state: SessionState;
  shared: boolean;
}

/** Sprawdzenie przed „Usuń z grupy”; `last_group` = dokument nie ma innej grupy (trafi do kosza). */
export interface DocumentRemovalCheck {
  sessions: DocumentAnalysis[];
  last_group: boolean;
}

export async function fetchDocumentAnalyses(
  docId: string,
  groupId: string,
  signal?: AbortSignal,
): Promise<DocumentRemovalCheck> {
  const response = await fetch(
    `/v1/group-documents/${encodeURIComponent(docId)}/analysis${groupQuery(groupId)}`,
    { credentials: "same-origin", signal },
  );
  if (!response.ok) throw await readDetailError(response, "analysis check failed");
  const body = (await response.json()) as Partial<DocumentRemovalCheck>;
  // Brak znacznika traktujemy jak ostatnią grupę: ostrzeżenie o koszu jest bezpieczniejsze.
  return { sessions: body.sessions ?? [], last_group: body.last_group !== false };
}

/** „Usuń z grupy”: odpina dokument od tej grupy (ostatnia grupa → kosz Raggera). `analyses` to analizy, na które jest zgoda. */
export async function removeGroupDocument(
  docId: string,
  groupId: string,
  analyses: DocumentAnalysis[] = [],
): Promise<void> {
  const headers: Record<string, string> = {};
  const csrf = csrfToken();
  if (csrf) headers["X-CSRF-Token"] = csrf;
  const query = new URLSearchParams({ group_id: groupId });
  for (const { session_id, state } of analyses) {
    query.append("discard", `${session_id}:${state === "published" ? "published" : "active"}`);
  }
  const response = await fetch(`/v1/group-documents/${encodeURIComponent(docId)}?${query}`, {
    method: "DELETE",
    credentials: "same-origin",
    headers,
  });
  if (!response.ok) throw await readDetailError(response, "remove failed");
}

export async function fetchGroupDocumentJob(
  jobId: string,
  groupId?: string,
  signal?: AbortSignal,
): Promise<GroupDocumentJob> {
  const response = await fetch(
    `/v1/group-documents/jobs/${encodeURIComponent(jobId)}${groupQuery(groupId)}`,
    {
      credentials: "same-origin",
      signal,
    },
  );
  if (!response.ok) throw await readDetailError(response, "job failed");
  return response.json() as Promise<GroupDocumentJob>;
}

export interface DocumentChunk {
  chunk_id: string;
  text: string;
  kind: "text" | "table";
  page: number | null;
  page_end: number | null;
  section: string | null;
}

export interface DocumentChunkPage {
  items: DocumentChunk[];
  next_offset: number | null;
}

export async function fetchDocumentChunks(
  docId: string,
  groupId: string,
  offset: number,
  signal?: AbortSignal,
): Promise<DocumentChunkPage> {
  const response = await fetch(
    `/v1/group-documents/${encodeURIComponent(docId)}/chunks${groupQuery(groupId)}&offset=${offset}&limit=20`,
    { credentials: "same-origin", signal },
  );
  if (!response.ok) throw await readDetailError(response, "chunks failed");
  return response.json() as Promise<DocumentChunkPage>;
}

/** D-109: sesja Gemini Live (token efemeryczny; klucz API zostaje na serwerze). */
export interface LiveSessionInfo {
  conversation_id: string;
  token: string;
  model: string;
  expires_at: string;
  max_call_s: number;
  system_instruction: string;
  tool: Record<string, unknown>;
  /** Wszystkie narzędzia zablokowane w tokenie (ask_simplybot + end_call). */
  tools?: Record<string, unknown>[];
  greeting: string;
  /** D-127: ustawienia zablokowane w tokenie; klient łączy się dokładnie z nimi. */
  speech_config?: Record<string, unknown> | null;
  realtime_input_config?: Record<string, unknown> | null;
  enable_affective_dialog?: boolean | null;
  proactivity?: Record<string, unknown> | null;
  temperature?: number | null;
}

export interface LiveAskResult {
  answer: string;
  clarification_needed: boolean;
  end_conversation: boolean;
  escalated: boolean;
  sources: string[];
}

async function liveRequest<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    credentials: "same-origin",
    headers: jsonHeaders(true),
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readError(response, "live request failed");
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export function createLiveSession(
  profileId?: string,
  signal?: AbortSignal,
  docGroup?: string,
  live?: Partial<LiveSettings>,
): Promise<LiveSessionInfo> {
  // Tylko wartości z białej listy i tylko ustawione (null = zostaje z konta).
  const chosen = Object.fromEntries(Object.entries(live ?? {}).filter(([, v]) => v != null));
  const body = {
    ...(profileId ? { profile_id: profileId } : {}),
    ...(docGroup ? { doc_group: docGroup } : {}),
    ...(Object.keys(chosen).length > 0 ? { live: chosen } : {}),
  };
  return liveRequest<LiveSessionInfo>(
    "/v1/live/sessions",
    Object.keys(body).length > 0 ? body : undefined,
    signal,
  );
}

export function askLive(conversationId: string, query: string): Promise<LiveAskResult> {
  return liveRequest<LiveAskResult>(`/v1/live/${encodeURIComponent(conversationId)}/ask`, {
    query,
  });
}

/** Narzędzie `end_call`: zapisz rozmowę jako zakończoną (ended=true). */
export function endLive(conversationId: string): Promise<void> {
  return liveRequest<void>(`/v1/live/${encodeURIComponent(conversationId)}/end`);
}

export function postLiveTranscript(
  conversationId: string,
  role: "user" | "bot",
  text: string,
): Promise<void> {
  return liveRequest<void>(`/v1/live/${encodeURIComponent(conversationId)}/transcript`, {
    role,
    text,
  });
}

/** D-125: grupy dokumentów użytkownika (własność i członkostwo). */
export interface DocGroupMember {
  account_id: string;
  login: string;
  role: "owner" | "member";
}

export interface DocGroup {
  group_id: string;
  name: string;
  /** Rola wywołującego: admin | owner | member | default (grupa bazowa). */
  access: "admin" | "owner" | "member" | "default";
  is_default: boolean;
  members?: DocGroupMember[];
}

export interface MyGroups {
  groups: DocGroup[];
  default_group: string;
}

async function groupRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...init,
    headers: init.method && init.method !== "GET" ? jsonHeaders(true) : undefined,
  });
  if (response.status === 401) throw new ApiError(401, "unauthenticated");
  if (!response.ok) throw await readDetailError(response, "group request failed");
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export function fetchMyGroups(): Promise<MyGroups> {
  return groupRequest<MyGroups>("/v1/me/groups");
}

export function createDocGroup(name: string): Promise<DocGroup> {
  return groupRequest<DocGroup>("/v1/groups", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export function setDefaultDocGroup(groupId: string): Promise<void> {
  return groupRequest<void>("/v1/me/groups/default", {
    method: "PUT",
    body: JSON.stringify({ group_id: groupId }),
  });
}

export async function fetchGroupMembers(groupId: string): Promise<DocGroupMember[]> {
  const body = await groupRequest<{ members: DocGroupMember[] }>(
    `/v1/groups/${encodeURIComponent(groupId)}/members`,
  );
  return body.members;
}

export async function addGroupMember(groupId: string, login: string): Promise<DocGroupMember[]> {
  const body = await groupRequest<{ members: DocGroupMember[] }>(
    `/v1/groups/${encodeURIComponent(groupId)}/members`,
    { method: "POST", body: JSON.stringify({ login }) },
  );
  return body.members;
}

export function removeGroupMember(groupId: string, accountId: string): Promise<void> {
  return groupRequest<void>(
    `/v1/groups/${encodeURIComponent(groupId)}/members/${encodeURIComponent(accountId)}`,
    { method: "DELETE" },
  );
}

export async function fetchAdminGroups(): Promise<DocGroup[]> {
  const body = await groupRequest<{ groups: DocGroup[] }>("/v1/admin/groups");
  return body.groups;
}

/** Kaskadowo usuwa grupę w Raggerze; serwer wymaga `confirm` równego id grupy. */
export function deleteDocGroup(groupId: string): Promise<void> {
  return groupRequest<void>(
    `/v1/admin/groups/${encodeURIComponent(groupId)}?confirm=${encodeURIComponent(groupId)}`,
    { method: "DELETE" },
  );
}

export function changeConversationGroup(
  conversationId: string,
  docGroup: string,
): Promise<{ doc_group: string }> {
  return groupRequest<{ doc_group: string }>(
    `/v1/conversations/${encodeURIComponent(conversationId)}/doc-group`,
    { method: "PUT", body: JSON.stringify({ doc_group: docGroup }) },
  );
}

export const LOG_SERVICES = [
  { id: "bot-core", label: "Bot-core" },
  { id: "voice-gateway", label: "Voice gateway" },
  { id: "mock-bank", label: "Mock bank" },
  { id: "ragger", label: "Ragger" },
] as const;

export type LogService = (typeof LOG_SERVICES)[number]["id"];

export interface LogFilters {
  level: string;
  q: string;
  conversation_id: string;
  request_id: string;
}

export interface LogEntry {
  key: string;
  ts: string | null;
  level: string;
  logger: string | null;
  msg: string;
  request_id: string | null;
  conversation_id: string | null;
  turn_id: string | null;
  route: string | null;
  status: number | string | null;
  duration_ms: number | null;
  details: Record<string, unknown>;
}

export type LogEvent =
  | { type: "status"; status: string; detail: string | null }
  | { type: "logs"; items: LogEntry[] };

/** Strumień logów admina; kończy się, gdy serwer prosi o ponowne połączenie (`end`). */
export async function* streamLogs(
  service: LogService,
  filters: LogFilters,
  signal: AbortSignal,
): AsyncGenerator<LogEvent> {
  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  const response = await fetch(`/v1/admin/logs/${service}/stream?${params}`, {
    credentials: "same-origin",
    signal,
  });
  if (!response.ok || !response.body) throw await readError(response, "logs failed");
  for await (const { event, data } of readSse(response.body)) {
    if (event === "end") return;
    if (event === "status") yield { type: "status", ...JSON.parse(data) };
    if (event === "logs") yield { type: "logs", items: JSON.parse(data).items };
  }
}
