import { type FormEvent, type RefObject, useCallback, useEffect, useRef, useState } from "react";
import { ApiError, type Citation, createConversation, StreamInterrupted, streamTurn } from "./api";

const MAX_CHARS = 2000;
const TURN_TIMEOUT_MS = 30_000;

type Phase = "starting" | "start-error" | "ready" | "sending" | "ended" | "expired";

interface Message {
  id: number;
  role: "user" | "bot";
  text: string;
  citations: Citation[];
  interrupted: boolean;
}

const MESSAGES = {
  startError:
    "Nie mogę połączyć się z SimplyBotem. Sprawdź, czy bot-core działa, i spróbuj ponownie.",
  turnError:
    "Nie udało się uzyskać odpowiedzi. Twoja wiadomość jest w polu — możesz wysłać ją ponownie.",
  interrupted:
    "Odpowiedź została przerwana. Twoja wiadomość jest w polu — możesz wysłać ją ponownie.",
  timeout: "Bot odpowiada zbyt długo. Twoja wiadomość jest w polu — możesz wysłać ją ponownie.",
  expired: "Rozmowa wygasła lub została zakończona. Zacznij nową rozmowę.",
};

interface Props {
  turnTimeoutMs?: number;
}

/**
 * Każda „Nowa rozmowa” montuje czat od nowa (odmontowanie przerywa żądania starej rozmowy).
 * Nagłówek z przyciskiem jest poza czatem, więc fokus nie ginie przy restarcie.
 */
export function App({ turnTimeoutMs = TURN_TIMEOUT_MS }: Props) {
  const [session, setSession] = useState(0);
  const restartButton = useRef<HTMLButtonElement>(null);
  const restart = useCallback(() => setSession((s) => s + 1), []);
  return (
    <div className="app">
      <header className="app-header">
        <h1>SimplyBot</h1>
        <p className="subtitle">Czat z fikcyjnym bankiem · dane wyłącznie testowe</p>
        <button ref={restartButton} type="button" className="secondary" onClick={restart}>
          Nowa rozmowa
        </button>
      </header>
      <Chat
        key={session}
        turnTimeoutMs={turnTimeoutMs}
        onRestart={restart}
        restartButton={restartButton}
        focusOnReady={session > 0}
      />
    </div>
  );
}

interface ChatProps {
  turnTimeoutMs: number;
  onRestart: () => void;
  restartButton: RefObject<HTMLButtonElement | null>;
  focusOnReady: boolean;
}

function Chat({ turnTimeoutMs, onRestart, restartButton, focusOnReady }: ChatProps) {
  const [phase, setPhase] = useState<Phase>("starting");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [filler, setFiller] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  const nextId = useRef(0);
  const turn = useRef<AbortController | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLOListElement>(null);
  const focusedOnStart = useRef(false);

  const add = useCallback((role: Message["role"], text: string) => {
    const id = nextId.current++;
    setMessages((all) => [...all, { id, role, text, citations: [], interrupted: false }]);
    return id;
  }, []);

  const update = useCallback((id: number, change: (m: Message) => Message) => {
    setMessages((all) => all.map((m) => (m.id === id ? change(m) : m)));
  }, []);

  // Założenie rozmowy; „Spróbuj ponownie” montuje czat od nowa. Sprzątanie przerywa żądanie, także w StrictMode.
  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    setPhase("starting");
    createConversation(controller.signal)
      .then(({ conversation_id, greeting }) => {
        setConversationId(conversation_id);
        add("bot", greeting);
        setPhase("ready");
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setError(MESSAGES.startError);
        setPhase("start-error");
      });
    return () => controller.abort();
  }, [add]);

  // Fokus: po końcu rozmowy na „Nowa rozmowa”; po restarcie/ponowieniu na pole wiadomości.
  useEffect(() => {
    if (phase === "ended" || phase === "expired") restartButton.current?.focus();
    if (phase === "ready" && !focusedOnStart.current) {
      focusedOnStart.current = true;
      if (focusOnReady) input.current?.focus();
    }
  }, [phase, restartButton, focusOnReady]);

  // Najnowsza wiadomość zawsze widoczna.
  const lastMessage = messages.at(-1);
  useEffect(() => {
    if (lastMessage && logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [lastMessage]);

  useEffect(() => () => turn.current?.abort(), []);

  async function send(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (phase !== "ready" || !conversationId || text === "") return;

    const controller = new AbortController();
    turn.current = controller;
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, turnTimeoutMs);

    setError(null);
    setDraft("");
    setPhase("sending");
    add("user", text);
    let botId: number | null = null;

    try {
      for await (const ev of streamTurn(conversationId, text, controller.signal)) {
        if (ev.kind === "filler") {
          setFiller(ev.text);
        } else if (ev.kind === "sentence") {
          setFiller("");
          if (botId === null) botId = add("bot", ev.text);
          else update(botId, (m) => ({ ...m, text: `${m.text} ${ev.text}` }));
        } else {
          const { citations, end_conversation } = ev.final;
          if (botId !== null) update(botId, (m) => ({ ...m, citations }));
          setPhase(end_conversation ? "ended" : "ready");
        }
      }
    } catch (failure) {
      if (controller.signal.aborted && !timedOut) return; // nowa rozmowa przerwała turę
      const id = botId;
      if (id !== null) update(id, (m) => ({ ...m, interrupted: true }));
      if (failure instanceof ApiError && (failure.status === 404 || failure.status === 409)) {
        setError(MESSAGES.expired);
        setPhase("expired");
        return;
      }
      setDraft(text);
      setError(
        timedOut
          ? MESSAGES.timeout
          : failure instanceof StreamInterrupted
            ? MESSAGES.interrupted
            : MESSAGES.turnError,
      );
      setPhase("ready");
    } finally {
      clearTimeout(timer);
      setFiller("");
      if (turn.current === controller) turn.current = null;
    }
  }

  const locked = phase !== "ready";

  return (
    <main className="chat">
      <ol
        ref={logRef}
        className="log"
        role="log"
        aria-live="polite"
        aria-busy={phase === "sending"}
        aria-label="Rozmowa"
      >
        {messages.map((m) => (
          <li key={m.id} className={`message ${m.role}`}>
            <span className="visually-hidden">{m.role === "user" ? "Ty:" : "Bot:"}</span>
            <p>
              {m.text}
              {m.interrupted && " (przerwane)"}
            </p>
            {m.citations.length > 0 && (
              <ul className="sources" aria-label="Źródła">
                {m.citations.map((c) => (
                  <li key={`${c.doc_id}|${c.locator}`}>{`${c.title}, ${c.locator}`}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>

      <p className="status" role="status" aria-live="polite">
        {phase === "starting" ? "Łączę z SimplyBotem…" : filler}
      </p>

      {error && (
        <div className="error" role="alert">
          <p>{error}</p>
          {phase === "start-error" && (
            <button type="button" onClick={onRestart}>
              Spróbuj ponownie
            </button>
          )}
        </div>
      )}

      <form className="composer" onSubmit={send}>
        <label htmlFor="message">Twoja wiadomość</label>
        <div className="composer-row">
          <input
            ref={input}
            id="message"
            type="text"
            autoComplete="off"
            maxLength={MAX_CHARS}
            value={draft}
            readOnly={locked}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={
              phase === "ended" ? "Rozmowa zakończona" : "Np. ile kosztuje wypłata z bankomatu?"
            }
          />
          <button type="submit" aria-disabled={locked || draft.trim() === ""}>
            Wyślij
          </button>
        </div>
      </form>
    </main>
  );
}
