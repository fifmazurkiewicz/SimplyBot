import { useEffect, useState } from "react";
import {
  ApiError,
  type ConversationDetail,
  type ConversationSummary,
  fetchAdminConversation,
  fetchAdminConversations,
} from "./api";

const CHANNEL = { text: "tekst", voice: "głos" } as const;

const MESSAGES = {
  loading: "Ładuję rozmowy…",
  empty: "Brak rozmów.",
  unavailable: "Podgląd rozmów jest jeszcze niedostępny (API CORE-12 nie jest wdrożone).",
  error: "Nie udało się pobrać rozmów.",
  detailError: "Nie udało się pobrać rozmowy.",
};

function errorMessage(failure: unknown, fallback: string): string {
  return failure instanceof ApiError && failure.status === 404 ? MESSAGES.unavailable : fallback;
}

/** Podgląd rozmów dla admina (CORE-12, D-59, D-73): lista + transkrypt. */
export function ConversationsView({ onSessionExpired }: { onSessionExpired: () => void }) {
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchAdminConversations(controller.signal)
      .then(setItems)
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
        else setError(errorMessage(failure, MESSAGES.error));
      });
    return () => controller.abort();
  }, [onSessionExpired]);

  return (
    <main className="conversations">
      <h2>Rozmowy</h2>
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
      {items?.length === 0 && <p className="status">{MESSAGES.empty}</p>}
      {items && items.length > 0 && (
        <ul className="conversation-list" aria-label="Lista rozmów">
          {items.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                className="secondary conversation-item"
                aria-current={selected === c.id ? "true" : undefined}
                onClick={() => setSelected(c.id)}
              >
                <span className="badge">{CHANNEL[c.channel]}</span>{" "}
                {new Date(c.started_at).toLocaleString("pl-PL")} · tur: {c.turn_count}
                {c.intents.length > 0 && ` · ${c.intents.join(", ")}`}
                {c.escalation_reason && ` · eskalacja: ${c.escalation_reason}`}
                {c.ended && " · zakończona"}
              </button>
            </li>
          ))}
        </ul>
      )}
      {selected && <Detail key={selected} id={selected} onSessionExpired={onSessionExpired} />}
    </main>
  );
}

function Detail({ id, onSessionExpired }: { id: string; onSessionExpired: () => void }) {
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchAdminConversation(id, controller.signal)
      .then(setDetail)
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
        else setError(errorMessage(failure, MESSAGES.detailError));
      });
    return () => controller.abort();
  }, [id, onSessionExpired]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!detail)
    return (
      <p className="status" role="status">
        {MESSAGES.loading}
      </p>
    );

  return (
    <section className="conversation-detail" aria-label="Szczegóły rozmowy">
      <h3>
        Rozmowa ({CHANNEL[detail.channel]}){detail.ended && " — zakończona"}
      </h3>
      {detail.escalation_reason && <p>Eskalacja: {detail.escalation_reason}</p>}
      <ol className="log" aria-label="Transkrypt">
        {detail.transcript.map((t, i) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: transkrypt jest tylko do odczytu, kolejność stała
          <li key={i} className={`message ${t.role}`}>
            <span className="visually-hidden">{t.role === "user" ? "Rozmówca:" : "Bot:"}</span>
            <p>{t.text}</p>
            {t.intent && <p className="hint">intencja: {t.intent}</p>}
          </li>
        ))}
      </ol>
      {detail.knowledge_calls.length > 0 && (
        <>
          <h4>Wywołania Raggera</h4>
          <ul aria-label="Wywołania Raggera">
            {detail.knowledge_calls.map((k, i) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: lista tylko do odczytu
              <li key={i}>
                {k.query} →{" "}
                {k.citations.map((c) => `${c.title}, ${c.locator}`).join("; ") || "brak"}
              </li>
            ))}
          </ul>
        </>
      )}
      {detail.recording_url && (
        // biome-ignore lint/a11y/useMediaCaption: nagranie rozmowy, transkrypt jest obok
        <audio controls src={detail.recording_url} aria-label="Nagranie rozmowy" />
      )}
      {detail.langfuse_url && (
        <p>
          <a href={detail.langfuse_url} target="_blank" rel="noreferrer noopener">
            Otwórz w Langfuse
          </a>
        </p>
      )}
    </section>
  );
}
