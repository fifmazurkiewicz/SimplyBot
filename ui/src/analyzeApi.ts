/** D-148: sesje „Analizuj i reindeksuj” przez proxy bot-core (kontrakt Raggera). */
import { ApiError, csrfToken } from "./api";

export type SessionState =
  | "analyzing"
  | "awaiting_answers"
  | "planning"
  | "awaiting_plan_approval"
  | "running"
  | "review"
  | "published"
  | "rolled_back"
  | "failed"
  | "cancelled";

export interface Plan {
  plan_id: string;
  version: number;
  summary?: string;
  operations: { op_id: string; description: string }[];
  estimate: {
    cost_usd_min: number;
    cost_usd_max: number;
    duration_s: number;
    items: number;
    documents?: number;
  };
}

export interface Session {
  session_id: string;
  state: SessionState;
  cost: { spent_usd: number; limit_usd: number };
  documents_total: number;
  failure?: { code: string; message: string } | null;
  report?: { findings: { kind: string; summary: string }[] } | null;
  plan?: Plan | null;
  progress?: {
    documents_done: number;
    documents_total: number;
    items_done: number;
    items_total: number | null;
    warnings?: string[];
    /** doc_id → fragmenty, z których nie powstała żadna pozycja. */
    uncovered_chunk_ids?: Record<string, string[]>;
  } | null;
}

export type AnswerValue = string | boolean | string[];
export interface Answer {
  question_id: string;
  value: AnswerValue;
}

export interface Question {
  question_id: string;
  text: string;
  kind: "single_choice" | "multi_choice" | "yes_no" | "free_text";
  why?: string | null;
  options?: string[];
  suggested?: string | null;
}

export interface Proposal {
  proposal_id: string;
  label: string;
  content?: string | null;
  answers?: Answer[];
  request_plan?: boolean;
  recommended?: boolean;
}

export interface Message {
  message_id: string;
  role: "assistant" | "user" | "system";
  content: string;
  questions?: Question[];
  proposals?: Proposal[];
}

export interface PostMessage {
  content?: string;
  answers?: Answer[];
  request_plan?: boolean;
}

export interface ReviewItem {
  item_id: string;
  kind: "note" | "chunk" | "table_row_sentence";
  title?: string | null;
  text: string;
  product: string | null;
  doc_type: string | null;
  source: {
    doc_id: string;
    doc_title?: string;
    page: number;
    source_url?: string | null;
    original_text?: string | null;
    original_chunk_ids?: string[];
    chunk_id?: string | null;
  };
  verification: {
    status: "verified" | "flagged";
    checks: { check: string; result: string; flag?: string | null; value?: string | null }[];
  };
  status: "pending" | "accepted" | "rejected" | "regenerating";
  revision: number;
  edited: boolean;
}

export interface Change {
  seq: number;
  type: "item_added" | "item_updated" | "item_status" | "item_removed" | "source_dropped";
  item_id?: string | null;
  item?: ReviewItem | null;
  reason?: string | null;
}

/** Odpowiedź zbiorczej zmiany statusu (Ragger: POST …/items/bulk). */
export interface BulkResult {
  updated: string[];
  skipped: { item_id: string; reason: string }[];
}

export interface PatchItem {
  base_revision?: number;
  status?: "accepted" | "rejected" | "pending";
  text?: string;
  comment?: string;
}

/** Zakres sesji: cała grupa albo jeden jej dokument. */
export interface Scope {
  groupId: string;
  docId?: string;
}

export function scopeUrl({ groupId, docId }: Scope): string {
  const base = `/v1/analyze-reindex/groups/${encodeURIComponent(groupId)}`;
  return docId ? `${base}/documents/${encodeURIComponent(docId)}` : base;
}

async function fail(response: Response): Promise<ApiError> {
  if (response.status === 401) return new ApiError(401, "unauthenticated");
  const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
  const code = typeof body?.detail === "string" ? body.detail : "request_failed";
  const header = response.headers.get("Retry-After");
  const wait = header === null ? Number.NaN : Number(header);
  return new ApiError(
    response.status,
    code,
    response.status === 429 && Number.isFinite(wait) && wait >= 0 ? wait : undefined,
  );
}

async function request<T>(url: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== "GET") {
    headers["content-type"] = "application/json";
    const csrf = csrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  const response = await fetch(url, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw await fail(response);
  return (await response.json()) as T;
}

export function analyzeApi(scope: Scope) {
  const base = `${scopeUrl(scope)}/sessions`;
  const one = (id: string) => `${base}/${encodeURIComponent(id)}`;
  const item = (id: string, itemId: string) => `${one(id)}/items/${encodeURIComponent(itemId)}`;
  return {
    list: async () => (await request<{ items: Session[] }>(base)).items,
    create: (maxCostUsd: number) => request<Session>(base, "POST", { max_cost_usd: maxCostUsd }),
    get: (id: string) => request<Session>(one(id)),
    cancel: (id: string) => request<Session>(one(id), "DELETE"),
    messages: async (id: string) =>
      (await request<{ items: Message[] }>(`${one(id)}/messages`)).items,
    post: (id: string, message: PostMessage) =>
      request<{ session: Session; message: Message }>(`${one(id)}/messages`, "POST", message),
    approve: (id: string, plan: Plan) =>
      request<Session>(`${one(id)}/plan/approve`, "POST", {
        plan_id: plan.plan_id,
        confirm_cost_usd: plan.estimate.cost_usd_max,
      }),
    /** Wszystkie strony pozycji + numer ostatniej zmiany z pierwszej strony. */
    items: async (id: string) => {
      const items: ReviewItem[] = [];
      let cursor: string | null = null;
      let lastSeq: number | null = null;
      do {
        const query: string = cursor ? `&cursor=${encodeURIComponent(cursor)}` : "";
        const page: { items: ReviewItem[]; next_cursor?: string | null; last_seq: number } =
          await request(`${one(id)}/items?limit=200${query}`);
        items.push(...page.items);
        lastSeq ??= page.last_seq;
        cursor = page.next_cursor ?? null;
      } while (cursor);
      return { items, lastSeq: lastSeq ?? 0 };
    },
    patch: (id: string, itemId: string, patch: PatchItem) =>
      request<ReviewItem>(item(id, itemId), "PATCH", patch),
    bulk: (id: string, itemIds: string[], includeFlagged: boolean) =>
      request<BulkResult>(`${one(id)}/items/bulk`, "POST", {
        item_ids: itemIds,
        status: "accepted",
        include_flagged: includeFlagged,
      }),
    undo: (id: string, itemId: string) => request<ReviewItem>(`${item(id, itemId)}/undo`, "POST"),
    publish: (id: string) => request<Session>(`${one(id)}/publish`, "POST", { confirm: true }),
    rollback: (id: string) => request<Session>(`${one(id)}/rollback`, "POST"),
    events: async (id: string, afterSeq: number, signal: AbortSignal) => {
      const response = await fetch(`${one(id)}/events?after_seq=${afterSeq}`, {
        credentials: "same-origin",
        headers: { Accept: "text/event-stream" },
        signal,
      });
      if (!response.ok || !response.body) throw await fail(response);
      return response.body;
    },
  };
}
