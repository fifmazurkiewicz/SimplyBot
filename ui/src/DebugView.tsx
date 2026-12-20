import { useCallback, useEffect, useId, useRef, useState } from "react";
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

function JsonBlock({
  label,
  value,
  defaultOpen = false,
}: {
  label: string;
  value: unknown;
  defaultOpen?: boolean;
}) {
  const panelId = useId();
  const [open, setOpen] = useState(defaultOpen);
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
      onToggle={(event) => setOpen((event.target as HTMLDetailsElement).open)}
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
  const [open, setOpen] = useState(defaultOpen);
  const debug = turn.debug;

  return (
    <details
      ref={focusRef}
      className="debug-turn"
      open={open}
      onToggle={(event) => setOpen((event.target as HTMLDetailsElement).open)}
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
            <JsonBlock label="Prompty" value={debug.prompts} />
            <JsonBlock label="Klasyfikator" value={debug.classifier} />
            <JsonBlock label="Query rewrite (D-110)" value={debug.query_rewrite} defaultOpen />
            <JsonBlock label="Ragger" value={debug.ragger} />
            <JsonBlock label="Akcje mock-bank" value={debug.bank_actions} />
            <JsonBlock label="Wynik / powód" value={debug.outcome} defaultOpen />
            <JsonBlock label="Produkt sesji (D-106)" value={debug.product} />
            <JsonBlock label="Stan dialogu" value={debug.dialog_state} />
            <JsonBlock label="Cały ślad (JSON)" value={debug} />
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
  );
}
