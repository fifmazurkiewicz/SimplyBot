import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  adminConversationRecordingUrl,
  type ConversationDetail,
  type ConversationSummary,
  fetchAdminConversation,
  fetchAdminConversations,
} from "./api";
import { debugTurnIndexForTranscript } from "./finalAnswerText";
import { VOICE_MODE_LABELS } from "./voiceMode";

function useEscape(onEscape: () => void, enabled: boolean) {
  useEffect(() => {
    if (!enabled) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onEscape();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled, onEscape]);
}

const CHANNEL = { text: "tekst", voice: "głos" } as const;

type ChannelFilter = "all" | "text" | "voice";

const MESSAGES = {
  loading: "Ładuję rozmowy…",
  empty: "Brak rozmów.",
  error: "Nie udało się pobrać rozmów.",
  detailError: "Nie udało się pobrać rozmowy.",
  notFound: "Nie znaleziono rozmowy.",
  emptyTranscript: "Brak wiadomości w tej rozmowie.",
  loadingDetail: "Ładuję rozmowę…",
  openDebug: "Otwórz w Debug",
};

/** Prefer backend `langfuse_url`; else Cloud EU from `trace_id` (CORE-12 / F19). */
export function langfuseHref(
  detail: Pick<ConversationDetail, "langfuse_url" | "trace_id">,
): string | null {
  if (detail.langfuse_url) return detail.langfuse_url;
  const id = detail.trace_id?.trim();
  if (!id) return null;
  return `https://cloud.langfuse.com/trace/${encodeURIComponent(id)}`;
}

function errorMessage(failure: unknown, fallback: string): string {
  if (failure instanceof ApiError && failure.status === 404) return MESSAGES.notFound;
  return fallback;
}

/** Podgląd rozmów dla admina (CORE-12) — żywe GET /v1/admin/conversations. */
export function ConversationsView({
  onSessionExpired,
  onOpenDebugTurn,
}: {
  onSessionExpired: () => void;
  onOpenDebugTurn?: (conversationId: string, turnIndex: number) => void;
}) {
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [channel, setChannel] = useState<ChannelFilter>("all");
  const selectedButtonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setItems(null);
    setError(null);
    setSelected(null);
    selectedButtonRef.current = null;
    fetchAdminConversations(controller.signal, channel === "all" ? undefined : channel)
      .then(setItems)
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
        else setError(failure instanceof Error ? failure.message : MESSAGES.error);
      });
    return () => controller.abort();
  }, [onSessionExpired, channel]);

  const clearSelected = useCallback(() => {
    const button = selectedButtonRef.current;
    setSelected(null);
    queueMicrotask(() => button?.focus());
  }, []);
  useEscape(clearSelected, selected !== null);

  return (
    <main className="conversations">
      <h2 className="visually-hidden">Rozmowy</h2>
      <fieldset className="channel-filter">
        <legend>Kanał</legend>
        <div role="radiogroup" aria-label="Filtr kanału">
          {(
            [
              ["all", "Wszystkie"],
              ["text", "Tekst"],
              ["voice", "Głos"],
            ] as const
          ).map(([value, label]) => (
            <label key={value}>
              <input
                type="radio"
                name="channel-filter"
                value={value}
                checked={channel === value}
                onChange={() => setChannel(value)}
              />{" "}
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!error && items === null && (
        <p className="status" role="status">
          {MESSAGES.loading}
        </p>
      )}
      {items?.length === 0 && (
        <p className="status" role="status">
          {MESSAGES.empty}
        </p>
      )}
      {items && items.length > 0 && (
        <ul className="conversation-list" aria-label="Lista rozmów">
          {items.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                className="secondary conversation-item"
                aria-current={selected === c.id ? "true" : undefined}
                onClick={(event) => {
                  selectedButtonRef.current = event.currentTarget;
                  setSelected(c.id);
                }}
              >
                <span className="badge">{CHANNEL[c.channel]}</span>{" "}
                {c.voice_mode ? (
                  <span className="badge">{VOICE_MODE_LABELS[c.voice_mode]}</span>
                ) : null}{" "}
                {new Date(c.created_at).toLocaleString("pl-PL")}
                {c.summary && ` · ${c.summary}`}
                {c.escalated ? <span className="badge badge-escalated"> eskalacja</span> : null}
              </button>
            </li>
          ))}
        </ul>
      )}
      {selected && (
        <Detail
          key={selected}
          id={selected}
          onClose={clearSelected}
          onSessionExpired={onSessionExpired}
          onOpenDebugTurn={onOpenDebugTurn}
        />
      )}
    </main>
  );
}

function Detail({
  id,
  onClose,
  onSessionExpired,
  onOpenDebugTurn,
}: {
  id: string;
  onClose: () => void;
  onSessionExpired: () => void;
  onOpenDebugTurn?: (conversationId: string, turnIndex: number) => void;
}) {
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const titleRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    setCopied(false);
    fetchAdminConversation(id, controller.signal)
      .then(setDetail)
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
        else setError(errorMessage(failure, MESSAGES.detailError));
      });
    return () => controller.abort();
  }, [id, onSessionExpired]);

  useEffect(() => {
    if (detail || error) titleRef.current?.focus();
  }, [detail, error]);

  async function copyTraceId(traceId: string) {
    try {
      await navigator.clipboard.writeText(traceId);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  if (error)
    return (
      <section className="conversation-detail" aria-label="Szczegóły rozmowy">
        <div className="conversation-detail-header">
          <h3 ref={titleRef} tabIndex={-1}>
            Rozmowa
          </h3>
          <button type="button" className="secondary" onClick={onClose}>
            Zamknij
          </button>
        </div>
        <p className="error" role="alert">
          {error}
        </p>
      </section>
    );
  if (!detail)
    return (
      <section className="conversation-detail" aria-label="Szczegóły rozmowy">
        <div className="conversation-detail-header">
          <h3>Rozmowa</h3>
          <button type="button" className="secondary" onClick={onClose}>
            Zamknij
          </button>
        </div>
        <p className="status" role="status">
          {MESSAGES.loadingDetail}
        </p>
      </section>
    );

  const langfuseUrl = langfuseHref(detail);
  const traceId = detail.trace_id?.trim() || null;

  return (
    <section className="conversation-detail" aria-label="Szczegóły rozmowy">
      <div className="conversation-detail-header">
        <h3 ref={titleRef} tabIndex={-1}>
          Rozmowa ({CHANNEL[detail.channel]})
          {detail.voice_mode ? (
            <span className="badge"> {VOICE_MODE_LABELS[detail.voice_mode]}</span>
          ) : null}
          {detail.ended ? <span className="badge badge-ended"> zakończona</span> : null}
          {detail.escalated ? <span className="badge badge-escalated"> eskalacja</span> : null}
        </h3>
        <button type="button" className="secondary" onClick={onClose}>
          Zamknij
        </button>
      </div>
      {detail.escalation_reason ? (
        <p className="hint">
          powód eskalacji: <code>{detail.escalation_reason}</code>
        </p>
      ) : null}
      {traceId ? (
        <p className="hint trace-row">
          ślad: <code>{traceId}</code>{" "}
          <button type="button" className="secondary" onClick={() => void copyTraceId(traceId)}>
            {copied ? "Skopiowano" : "Kopiuj ślad"}
          </button>
          {copied ? (
            <span className="visually-hidden" role="status">
              Skopiowano identyfikator śladu
            </span>
          ) : null}
        </p>
      ) : null}
      {langfuseUrl && (
        <p>
          <a href={langfuseUrl} target="_blank" rel="noreferrer noopener">
            Otwórz w Langfuse (nowa karta)
          </a>
        </p>
      )}
      {detail.channel === "voice" && detail.has_recording ? (
        <p className="voice-recording">
          <span className="hint">nagranie rozmowy (stub / format produkcyjny w Q-49)</span>
          {/* biome-ignore lint/a11y/useMediaCaption: nagranie bez napisów w MVP */}
          <audio controls preload="metadata" src={adminConversationRecordingUrl(detail.id)} />
        </p>
      ) : null}
      {detail.transcript.length === 0 ? (
        <p className="status" role="status">
          {MESSAGES.emptyTranscript}
        </p>
      ) : (
        <ol className="log" aria-label="Transkrypt">
          {detail.transcript.map((t, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: transkrypt jest tylko do odczytu, kolejność stała
            <li key={i} className={`message ${t.role}`}>
              <span className="visually-hidden">{t.role === "user" ? "Rozmówca:" : "Bot:"}</span>
              <p>{t.text}</p>
              {t.intent && <p className="hint">intencja: {t.intent}</p>}
              {t.citations.length > 0 && (
                <p className="hint">
                  źródła:{" "}
                  {t.citations
                    .map((c) => (c.locator ? `${c.title}, ${c.locator}` : c.title))
                    .join("; ")}
                </p>
              )}
              {t.role === "bot" && onOpenDebugTurn ? (
                <p>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() =>
                      onOpenDebugTurn(detail.id, debugTurnIndexForTranscript(detail.transcript, i))
                    }
                  >
                    {MESSAGES.openDebug}
                  </button>
                </p>
              ) : null}
              {t.ragger_response ? (
                <details className="ragger-debug-details">
                  <summary>JSON Raggera</summary>
                  {/* biome-ignore lint/a11y/useAriaPropsSupportedByRole: nazwa dla czytników i testów */}
                  <pre className="ragger-debug-json" aria-label="JSON odpowiedzi Raggera">
                    {JSON.stringify(
                      t.knowledge_answer
                        ? { search: t.ragger_response, answer: t.knowledge_answer }
                        : { search: t.ragger_response },
                      null,
                      2,
                    )}
                  </pre>
                </details>
              ) : null}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
