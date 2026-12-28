import { createContext, useCallback, useContext, useEffect, useId, useRef, useState } from "react";
import {
  ApiError,
  type ConversationSummary,
  type DebugConversation,
  type DebugTurn,
  fetchAdminConversationDebug,
  fetchAdminConversations,
} from "./api";
import { VOICE_MODE_LABELS } from "./voiceMode";

const MESSAGES = {
  loading: "Ładowanie…",
  empty: "Brak rozmów do podglądu.",
  emptyTurns: "Brak tur ze śladem Debug w tej rozmowie.",
  error: "Nie udało się wczytać śladu Debug.",
  copied: "Skopiowano.",
  copyFailed: "Nie udało się skopiować.",
};

function useEscape(onEscape: () => void, enabled: boolean) {
  useEffect(() => {
    if (!enabled) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      onEscape();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled, onEscape]);
}

// React przekazuje `toggle` z zagnieżdżonych <details> do rodziców; reagujemy tylko na własny.
function onOwnToggle(
  event: React.SyntheticEvent<HTMLDetailsElement>,
  setOpen: (open: boolean) => void,
) {
  if (event.target !== event.currentTarget) return;
  setOpen(event.currentTarget.open);
}

// Stan rozwinięcia żyje w widoku (nie w komponencie), więc przeżywa odświeżenie danych i zmianę tury.
const OpenStateContext = createContext<{ scope: string; store: Map<string, boolean> } | null>(null);

function usePersistedOpen(key: string, defaultOpen: boolean) {
  const ctx = useContext(OpenStateContext);
  const full = `${ctx?.scope ?? ""}|${key}`;
  const [open, setOpenState] = useState(() => ctx?.store.get(full) ?? defaultOpen);
  const setOpen = (value: boolean) => {
    ctx?.store.set(full, value);
    setOpenState(value);
  };
  return [open, setOpen] as const;
}

function JsonBlock({
  label,
  value,
  stateKey,
  defaultOpen = false,
}: {
  stateKey: string;
  label: string;
  value: unknown;
  defaultOpen?: boolean;
}) {
  const panelId = useId();
  const [open, setOpen] = usePersistedOpen(`section:${stateKey}:${label}`, defaultOpen);
  const [copyStatus, setCopyStatus] = useState<string | null>(null);
  const text = JSON.stringify(value ?? null, null, 2);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopyStatus(MESSAGES.copied);
    } catch {
      setCopyStatus(MESSAGES.copyFailed);
    }
  }

  return (
    <details
      className="debug-section"
      open={open}
      onToggle={(event) => onOwnToggle(event, setOpen)}
    >
      <summary>{label}</summary>
      <div id={panelId} className="debug-section-body">
        <div className="debug-toolbar">
          <button type="button" className="secondary" onClick={() => void copy()}>
            Kopiuj
          </button>
          {copyStatus ? (
            <span className="status" role="status">
              {copyStatus}
            </span>
          ) : null}
        </div>
        {/* biome-ignore lint/a11y/useAriaPropsSupportedByRole: etykieta dla czytników */}
        <pre className="debug-json" aria-label={label}>
          {text}
        </pre>
      </div>
    </details>
  );
}

// Kolejność kluczy = kolejność etapów w turze; tak sortujemy wiersze.
const STAGE_LABELS: Record<string, string> = {
  stt_ms: "STT",
  classify_ms: "Klasyfikator",
  rewrite_ms: "Przepisanie pytania",
  rewrite_ttft_ms: "Pierwszy token przepisania (od wysłania zapytania)",
  ragger_ms: "Ragger",
  answer_llm_ms: "Odpowiedź LLM",
  answer_ttft_ms: "Pierwszy token odpowiedzi (od startu tury)",
  tts_first_sentence_ms: "Pierwsze zdanie do TTS (od startu tury)",
  tts_first_audio_ms: "Pierwsze audio TTS",
  tts_ms: "TTS",
};
const STAGE_ORDER = Object.keys(STAGE_LABELS);

/** Nieznane klucze na końcu (sort stabilny zachowuje kolejność z backendu). */
function stageRank(key: string): number {
  const rank = STAGE_ORDER.indexOf(key);
  return rank === -1 ? STAGE_ORDER.length : rank;
}

type LlmTiming = {
  llm_request_ms?: number | null;
  total_ms?: number | null;
  ttft_ms?: number | null;
  prompt_tokens?: number | null;
  cached_tokens?: number | null;
  cache_write_tokens?: number | null;
  output_tokens?: number | null;
  tokens_per_s?: number | null;
};

/** Szczegóły wywołania LLM obok czasu etapu; brak TTFT (bez streamingu) pomijamy. */
function llmDetails(llm: LlmTiming | undefined, stageMs: number): string {
  if (!llm) return "";
  const parts: string[] = [];
  // Przepisanie może biec równolegle z klasyfikacją: etap to wtedy tylko czekanie.
  if (typeof llm.total_ms === "number" && Math.abs(llm.total_ms - stageMs) > 100) {
    parts.push(`wywołanie: ${llm.total_ms} ms`);
  }
  if (typeof llm.llm_request_ms === "number") {
    parts.push(`wysłanie od startu tury: ${llm.llm_request_ms} ms`);
  }
  if (typeof llm.ttft_ms === "number") parts.push(`pierwszy token: ${llm.ttft_ms} ms`);
  if (typeof llm.prompt_tokens === "number") parts.push(`wejście: ${llm.prompt_tokens} tokenów`);
  // 0 to informacja („cache nie trafił”); brak pola u dostawcy pomijamy.
  if (typeof llm.cached_tokens === "number") parts.push(`z cache: ${llm.cached_tokens}`);
  if (llm.cache_write_tokens) parts.push(`zapis cache: ${llm.cache_write_tokens}`);
  if (llm.output_tokens) parts.push(`${llm.output_tokens} tokenów`);
  if (llm.tokens_per_s) parts.push(`${llm.tokens_per_s} tok/s`);
  return parts.length ? ` (${parts.join(", ")})` : "";
}

type Timing = {
  stages?: Record<string, number | null>;
  llm?: Record<string, LlmTiming>;
  turn_limit_ms?: number | null;
  timeout_stage?: string | null;
};

function StageTimings({ timing }: { timing: Timing | null | undefined }) {
  if (!timing?.stages) return null;
  const rows = (
    Object.entries(timing.stages).filter(([, ms]) => typeof ms === "number") as [string, number][]
  ).sort(([a], [b]) => stageRank(a) - stageRank(b));
  if (rows.length === 0 && !timing.timeout_stage) return null;
  const timeoutKey = timing.timeout_stage ? `${timing.timeout_stage}_ms` : null;
  return (
    <section className="debug-timing" aria-label="Czasy etapów">
      <h4>Czasy etapów</h4>
      <ul>
        {rows.map(([key, ms]) => (
          <li key={key}>
            {STAGE_LABELS[key] ?? key}: {ms} ms
            {llmDetails(timing.llm?.[key], ms)}
            {key === timeoutKey ? " — przekroczono limit tury" : ""}
          </li>
        ))}
      </ul>
      {typeof timing.turn_limit_ms === "number" ? (
        <p className="hint">Limit tury: {timing.turn_limit_ms} ms</p>
      ) : null}
    </section>
  );
}

const ABSTAIN_LABELS: Record<string, string> = {
  no_hits: "Ragger nie zwrócił dokumentów",
  model_declined: "Model uznał, że dokumenty nie odpowiadają na pytanie",
  guard_rejected: "Strażnik odrzucił odpowiedź modelu",
  wrong_product: "Dokumenty dotyczą innego produktu niż w pytaniu",
  timeout: "Przekroczono limit czasu",
  provider_error: "Błąd dostawcy modelu lub bazy wiedzy",
  clarify: "Bot dopytał zamiast odpowiedzieć",
  unknown: "Przyczyna nieustalona",
};

type AnswerTrace = {
  outcome?: string;
  abstain_reason?: string | null;
  detail?: string | null;
  documents?: string[];
  rejected_sentences?: string[];
  model?: {
    sentences?: string[];
    sources?: { index: number; title: string; locator: string }[];
    reason?: string;
  };
};

function AbstainReason({ answer }: { answer: AnswerTrace | null | undefined }) {
  if (!answer?.abstain_reason) return null;
  const { model } = answer;
  return (
    <section className="debug-abstain" aria-label="Dlaczego brak odpowiedzi">
      <h4>Dlaczego brak odpowiedzi</h4>
      <p>
        <strong>{ABSTAIN_LABELS[answer.abstain_reason] ?? answer.abstain_reason}</strong>
        {answer.detail ? ` (${answer.detail})` : ""}
      </p>
      {model?.reason ? <p>Uzasadnienie modelu: {model.reason}</p> : null}
      {answer.rejected_sentences?.length ? (
        <>
          <p>Odrzucone zdania:</p>
          <ul>
            {answer.rejected_sentences.map((sentence) => (
              <li key={sentence}>{sentence}</li>
            ))}
          </ul>
        </>
      ) : null}
      {answer.documents?.length ? (
        <p className="hint">Dokumenty dla modelu: {answer.documents.join("; ")}</p>
      ) : null}
    </section>
  );
}

function TurnPanel({
  turn,
  defaultOpen,
  focusRef,
}: {
  turn: DebugTurn;
  defaultOpen: boolean;
  focusRef?: (node: HTMLDetailsElement | null) => void;
}) {
  const panelId = useId();
  const [open, setOpen] = usePersistedOpen(`turn:${turn.index}`, defaultOpen);
  const debug = turn.debug;

  return (
    <details
      ref={focusRef}
      className="debug-turn"
      open={open}
      onToggle={(event) => onOwnToggle(event, setOpen)}
    >
      <summary>
        Tura {turn.index + 1}
        {turn.intent ? ` · ${turn.intent}` : ""}
        {debug?.outcome && typeof debug.outcome === "object" && debug.outcome !== null
          ? ` · ${(debug.outcome as { reason?: string }).reason ?? ""}`
          : ""}
      </summary>
      <div id={panelId} className="debug-turn-body">
        <p className="debug-utterance">
          <strong>Klient:</strong> {turn.user_text || "—"}
        </p>
        <p className="debug-utterance">
          <strong>Bot:</strong> {turn.bot_text || "—"}
        </p>
        {!debug ? (
          <p className="status" role="status">
            Brak śladu Debug dla tej tury.
          </p>
        ) : (
          <>
            <JsonBlock stateKey={String(turn.index)} label="Prompty" value={debug.prompts} />
            <JsonBlock
              stateKey={String(turn.index)}
              label="Klasyfikator"
              value={debug.classifier}
            />
            <JsonBlock
              stateKey={String(turn.index)}
              label="Query rewrite (D-110)"
              value={debug.query_rewrite}
              defaultOpen
            />
            <JsonBlock
              stateKey={String(turn.index)}
              label="Etapy Raggera (gemini_decisions)"
              value={ragStages(debug.ragger)}
              defaultOpen
            />
            <JsonBlock stateKey={String(turn.index)} label="Ragger" value={debug.ragger} />
            <StageTimings timing={debug.timing as Timing | null | undefined} />
            <JsonBlock
              stateKey={String(turn.index)}
              label="Akcje mock-bank"
              value={debug.bank_actions}
            />
            <AbstainReason answer={debug.answer as AnswerTrace | null | undefined} />
            <JsonBlock
              stateKey={String(turn.index)}
              label="Odpowiedź (surowy wynik modelu)"
              value={debug.answer}
              defaultOpen={Boolean((debug.answer as AnswerTrace | null)?.abstain_reason)}
            />
            <JsonBlock
              stateKey={String(turn.index)}
              label="Wynik / powód"
              value={debug.outcome}
              defaultOpen
            />
            <JsonBlock
              stateKey={String(turn.index)}
              label="Produkt sesji (D-106)"
              value={debug.product}
            />
            <JsonBlock
              stateKey={String(turn.index)}
              label="Stan dialogu"
              value={debug.dialog_state}
            />
            <JsonBlock stateKey={String(turn.index)} label="Cały ślad (JSON)" value={debug} />
            {typeof debug.turn_total_ms === "number" ? (
              <p className="hint">Czas całkowity tury: {debug.turn_total_ms} ms</p>
            ) : null}
          </>
        )}
      </div>
    </details>
  );
}

export function DebugView({
  onSessionExpired,
  initialConversationId = null,
  focusTurnIndex = null,
}: {
  onSessionExpired: () => void;
  initialConversationId?: string | null;
  focusTurnIndex?: number | null;
}) {
  const [list, setList] = useState<ConversationSummary[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(initialConversationId);
  const [detail, setDetail] = useState<DebugConversation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [focusTurn, setFocusTurn] = useState<number | null>(focusTurnIndex);
  const turnRef = useRef<HTMLDetailsElement | null>(null);
  const openStore = useRef(new Map<string, boolean>());

  useEffect(() => {
    setSelectedId(initialConversationId);
    setFocusTurn(focusTurnIndex);
  }, [initialConversationId, focusTurnIndex]);

  useEffect(() => {
    const controller = new AbortController();
    setList(null);
    setError(null);
    fetchAdminConversations(controller.signal)
      .then((items) => {
        setList(items);
        setSelectedId((current) => {
          if (current && items.some((item) => item.id === current)) return current;
          return items[0]?.id ?? null;
        });
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
        else setError(failure instanceof Error ? failure.message : MESSAGES.error);
      });
    return () => controller.abort();
  }, [onSessionExpired]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    const controller = new AbortController();
    setDetail(null);
    setError(null);
    fetchAdminConversationDebug(selectedId, controller.signal)
      .then(setDetail)
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
        else setError(failure instanceof Error ? failure.message : MESSAGES.error);
      });
    return () => controller.abort();
  }, [selectedId, onSessionExpired]);

  useEffect(() => {
    if (focusTurn == null || !detail) return;
    queueMicrotask(() => {
      turnRef.current?.scrollIntoView?.({ block: "nearest" });
      turnRef.current?.focus();
    });
  }, [focusTurn, detail]);

  const clearFocus = useCallback(() => setFocusTurn(null), []);
  useEscape(clearFocus, focusTurn != null);

  return (
    <OpenStateContext.Provider value={{ scope: selectedId ?? "", store: openStore.current }}>
      <main className="debug-view">
        <h2 className="visually-hidden">Debug</h2>
        <p className="hint">
          Ślad tury bot-core (prompty, klasyfikator, Ragger, akcje). Dane testowe — bez sekretów.
        </p>

        {error ? (
          <p className="error" role="alert">
            {error}
          </p>
        ) : null}

        {list === null && !error ? (
          <p className="status" role="status">
            {MESSAGES.loading}
          </p>
        ) : null}

        {list?.length === 0 ? (
          <p className="status" role="status">
            {MESSAGES.empty}
          </p>
        ) : null}

        {list && list.length > 0 ? (
          <div className="debug-layout">
            <label className="debug-select">
              Rozmowa
              <select
                value={selectedId ?? ""}
                aria-label="Wybór rozmowy"
                onChange={(event) => {
                  setSelectedId(event.target.value || null);
                  setFocusTurn(null);
                }}
              >
                {list.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.channel}
                    {item.voice_mode ? ` (${VOICE_MODE_LABELS[item.voice_mode]})` : ""} ·{" "}
                    {item.summary || item.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </label>

            {!detail && !error ? (
              <p className="status" role="status">
                {MESSAGES.loading}
              </p>
            ) : null}

            {detail && detail.turns.length === 0 ? (
              <p className="status" role="status">
                {MESSAGES.emptyTurns}
              </p>
            ) : null}

            {detail && detail.turns.length > 0 ? (
              <ul className="debug-turn-list" aria-label="Tury rozmowy">
                {detail.turns.map((turn) => (
                  <li key={turn.index}>
                    <TurnPanel
                      turn={turn}
                      defaultOpen={focusTurn === turn.index || detail.turns.length === 1}
                      focusRef={
                        focusTurn === turn.index
                          ? (node) => {
                              turnRef.current = node;
                            }
                          : undefined
                      }
                    />
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}
      </main>
    </OpenStateContext.Provider>
  );
}

/** Czasy etapów i odrzuceni kandydaci z odpowiedzi Raggera 2.0.0. */
function ragStages(ragger: unknown): unknown {
  const response = (ragger as { response?: { stages?: unknown } } | null)?.response;
  return response?.stages ?? null;
}
