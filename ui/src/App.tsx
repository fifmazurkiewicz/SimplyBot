import {
  type FormEvent,
  type RefObject,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {
  type AdminBotProfile,
  ApiError,
  login as apiLogin,
  logout as apiLogout,
  type Citation,
  changePassword,
  createConversation,
  fetchAdminBotProfiles,
  fetchAnswerPrompts,
  fetchMe,
  type Me,
  productLabel,
  StreamInterrupted,
  saveAdminBotProfiles,
  saveAnswerPrompts,
  streamTurn,
} from "./api";
import { ConversationsView } from "./ConversationsView";
import { DebugView } from "./DebugView";
import { botTextFromFinalAnswer } from "./finalAnswerText";
import { GroupDocumentsView } from "./GroupDocumentsView";
import { TrackBCall } from "./TrackBCall";
import { UsersView } from "./UsersView";
import { VoiceCall } from "./VoiceCall";
import { VoiceSettingsPanel } from "./VoiceSettingsPanel";

const MAX_CHARS = 2000;
const TURN_TIMEOUT_MS = 30_000;

type Phase = "starting" | "start-error" | "ready" | "sending" | "ended" | "expired";
type Screen =
  | "loading"
  | "login"
  | "chat"
  | "settings"
  | "conversations"
  | "debug"
  | "users"
  | "group-documents";

interface Message {
  id: number;
  role: "user" | "bot";
  text: string;
  citations: Citation[];
  /** Ścieżka tury z `final.route` — pusty stan Źródeł tylko przy knowledge. */
  route: string;
  /** F4/F5: dopytanie — nie mylić z brakiem źródeł. */
  clarification_needed: boolean;
  ragger_response: Record<string, unknown> | null;
  knowledge_answer: Record<string, unknown> | null;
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
  sessionExpired: "Sesja wygasła. Zaloguj się ponownie. Twój szkic został zachowany.",
  forbidden: "Brak uprawnień do tej operacji.",
  noSources: "Brak źródeł w dokumentach — ta odpowiedź nie ma cytatu.",
  clarifying: "Dopytanie — bez cytatu, bo pytanie wymaga doprecyzowania.",
  badLogin: "Nieprawidłowy login lub hasło.",
  locked: (n: number) => `Zbyt wiele prób, spróbuj za ${n} minut.`,
  noAccount: "Brak konta? Poproś administratora.",
};

const SCREEN_TITLES: Record<Exclude<Screen, "loading">, string> = {
  login: "logowanie",
  chat: "czat",
  settings: "ustawienia",
  conversations: "rozmowy",
  debug: "debug",
  users: "użytkownicy",
  "group-documents": "dokumenty grupy",
};

interface Props {
  turnTimeoutMs?: number;
}

/**
 * Każda „Nowa rozmowa” montuje czat od nowa (odmontowanie przerywa żądania starej rozmowy).
 * Nagłówek z przyciskiem jest poza czatem, więc fokus nie ginie przy restarcie.
 */
export function App({ turnTimeoutMs = TURN_TIMEOUT_MS }: Props) {
  const [me, setMe] = useState<Me | null>(null);
  const [screen, setScreen] = useState<Screen>("loading");
  const [session, setSession] = useState(0);
  const [draftKeep, setDraftKeep] = useState("");
  // Po jawnym logowaniu formularz (i przycisk z fokusem) znika: czat oddaje fokus polu wiadomości.
  const [focusAfterLogin, setFocusAfterLogin] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [chatTurnBusy, setChatTurnBusy] = useState(false);
  const [chatConversationId, setChatConversationId] = useState<string | null>(null);
  const [debugFocusTurn, setDebugFocusTurn] = useState<number | null>(null);
  const restartButton = useRef<HTMLButtonElement>(null);
  const mainRef = useRef<HTMLDivElement>(null);
  const restart = useCallback(() => setSession((s) => s + 1), []);
  // Stabilny: Chat zakłada rozmowę w efekcie zależnym od tego callbacku.
  const expireSession = useCallback(() => {
    setMe(null);
    setScreen("login");
  }, []);
  const onChatTurnBusy = useCallback((busy: boolean) => setChatTurnBusy(busy), []);
  const openDebugTurn = useCallback((conversationId: string, turnIndex: number) => {
    setChatConversationId(conversationId);
    setDebugFocusTurn(turnIndex);
    setScreen("debug");
    queueMicrotask(() => {
      const heading = mainRef.current?.querySelector<HTMLElement>("h2");
      if (!heading) {
        mainRef.current?.focus();
        return;
      }
      if (!heading.hasAttribute("tabindex")) heading.tabIndex = -1;
      heading.focus();
    });
  }, []);

  /** Nawigacja SPA: fokus na h2 ekranu (czat sam ustawia fokus w composerze). */
  const goTo = useCallback((next: Screen) => {
    setScreen(next);
    if (next === "chat") return;
    queueMicrotask(() => {
      const heading = mainRef.current?.querySelector<HTMLElement>("h2");
      if (!heading) {
        mainRef.current?.focus();
        return;
      }
      if (!heading.hasAttribute("tabindex")) heading.tabIndex = -1;
      heading.focus();
    });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    fetchMe(controller.signal)
      .then((user) => {
        setMe(user);
        setScreen(user ? (user.must_change_password ? "settings" : "chat") : "login");
      })
      .catch(() => setScreen("login"));
    return () => controller.abort();
  }, []);

  // Tytuł strony opisuje bieżący ekran (SPA nie przeładowuje strony — WCAG 2.4.2).
  const titleScreen =
    screen === "loading"
      ? "loading"
      : me?.must_change_password
        ? "settings"
        : me
          ? screen
          : "login";
  useEffect(() => {
    if (titleScreen === "loading") return;
    document.title = `SimplyBot — ${SCREEN_TITLES[titleScreen]}`;
  }, [titleScreen]);

  async function handleLogin(loginName: string, password: string) {
    const user = await apiLogin(loginName, password);
    setFocusAfterLogin(true);
    setMe(user);
    setScreen(user.must_change_password ? "settings" : "chat");
  }

  async function handleLogout() {
    if (loggingOut) return;
    setLoggingOut(true);
    try {
      await apiLogout();
    } catch {
      // Sesja UI i tak wraca do logowania (cookie mogło już wygasnąć).
    } finally {
      setMe(null);
      setScreen("login");
      setLoggingOut(false);
    }
  }

  if (screen === "loading") {
    return (
      <div className="app">
        <p className="status" role="status">
          Ładuję…
        </p>
      </div>
    );
  }

  if (screen === "login" || !me) {
    return (
      <div className="app">
        <a href="#main-content" className="skip-link">
          Przejdź do treści
        </a>
        <div id="main-content" tabIndex={-1}>
          <LoginForm onLogin={handleLogin} />
        </div>
      </div>
    );
  }

  return (
    <div className="app">
      <a href="#main-content" className="skip-link">
        Przejdź do treści
      </a>
      <header className="app-header">
        <h1>SimplyBot</h1>
        <nav className="app-nav" aria-label="Główne">
          <button
            type="button"
            className="nav-link"
            aria-current={screen === "chat" ? "page" : undefined}
            disabled={me.must_change_password}
            onClick={() => goTo("chat")}
          >
            Czat
          </button>
          {me.role === "admin" && (
            <button
              type="button"
              className="nav-link"
              aria-current={screen === "conversations" ? "page" : undefined}
              disabled={me.must_change_password}
              onClick={() => goTo("conversations")}
            >
              Rozmowy
            </button>
          )}
          {me.role === "admin" && (
            <button
              type="button"
              className="nav-link"
              aria-current={screen === "debug" ? "page" : undefined}
              disabled={me.must_change_password}
              onClick={() => {
                setDebugFocusTurn(null);
                goTo("debug");
              }}
            >
              Debug
            </button>
          )}
          {me.role === "admin" && (
            <button
              type="button"
              className="nav-link"
              aria-current={screen === "users" ? "page" : undefined}
              disabled={me.must_change_password}
              onClick={() => goTo("users")}
            >
              Użytkownicy
            </button>
          )}
          {me.role === "admin" && (
            <button
              type="button"
              className="nav-link"
              aria-current={screen === "group-documents" ? "page" : undefined}
              disabled={me.must_change_password}
              onClick={() => goTo("group-documents")}
            >
              Dokumenty grupy
            </button>
          )}
        </nav>
        <div className="account-menu">
          <span className="account-label">
            {me.login} ({me.role === "admin" ? "admin" : "użytkownik"})
          </span>
          <button
            type="button"
            className="secondary"
            aria-current={screen === "settings" || me.must_change_password ? "page" : undefined}
            onClick={() => goTo("settings")}
          >
            Ustawienia
          </button>
          <button
            type="button"
            className="secondary"
            disabled={loggingOut}
            aria-busy={loggingOut || undefined}
            onClick={() => void handleLogout()}
          >
            {loggingOut ? "Wylogowywanie…" : "Wyloguj"}
          </button>
          {screen === "chat" && (
            <button
              ref={restartButton}
              type="button"
              className="secondary"
              aria-disabled={chatTurnBusy || undefined}
              aria-busy={chatTurnBusy || undefined}
              title={chatTurnBusy ? "Poczekaj na koniec tury" : undefined}
              onClick={() => {
                if (chatTurnBusy) return;
                restart();
              }}
            >
              Nowa rozmowa
            </button>
          )}
        </div>
        <p className="subtitle">
          Rozmowy są zapisywane i widoczne dla administratora. Dane testowe, nie podawaj prawdziwych
          danych.
        </p>
      </header>
      <div id="main-content" ref={mainRef} tabIndex={-1}>
        {/* Czat zostaje zamontowany (ukryty) przy zmianie ekranu: nie gubimy rozmowy. */}
        {!me.must_change_password && (
          <div hidden={screen !== "chat"}>
            <Chat
              key={session}
              turnTimeoutMs={turnTimeoutMs}
              onRestart={restart}
              restartButton={restartButton}
              focusOnReady={session > 0 || focusAfterLogin}
              active={screen === "chat"}
              initialDraft={draftKeep}
              onDraftKeep={setDraftKeep}
              onSessionExpired={expireSession}
              onTurnBusy={onChatTurnBusy}
              onConversationId={setChatConversationId}
              showKnowledgeDebug={me.role === "admin"}
              onOpenDebugTurn={me.role === "admin" ? openDebugTurn : undefined}
            />
            <VoiceCall onSessionExpired={expireSession} />
            <TrackBCall />
          </div>
        )}
        {screen === "conversations" && me.role === "admin" && !me.must_change_password && (
          <ConversationsView onSessionExpired={expireSession} onOpenDebugTurn={openDebugTurn} />
        )}
        {screen === "debug" && me.role === "admin" && !me.must_change_password && (
          <DebugView
            onSessionExpired={expireSession}
            initialConversationId={chatConversationId}
            focusTurnIndex={debugFocusTurn}
          />
        )}
        {screen === "users" && me.role === "admin" && !me.must_change_password && (
          <UsersView onSessionExpired={expireSession} />
        )}
        {screen === "group-documents" && me.role === "admin" && !me.must_change_password && (
          <GroupDocumentsView onSessionExpired={expireSession} />
        )}
        {(screen === "settings" || me.must_change_password) && (
          <SettingsPanel
            me={me}
            onDone={() => goTo("chat")}
            onPasswordChanged={(user) => setMe(user)}
            onSessionExpired={expireSession}
          />
        )}
      </div>
    </div>
  );
}

function LoginForm({ onLogin }: { onLogin: (login: string, password: string) => Promise<void> }) {
  const [loginName, setLoginName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const loginInput = useRef<HTMLInputElement>(null);

  // Ekran logowania ma jedno zadanie: fokus od razu w polu (też po wylogowaniu/wygaśnięciu sesji).
  useEffect(() => {
    loginInput.current?.focus();
  }, []);

  // Po błędzie: fokus gdy pola znów są odblokowane (disabled podczas busy).
  useEffect(() => {
    if (error && !busy) loginInput.current?.focus();
  }, [error, busy]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await onLogin(loginName, password);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 429) {
        const minutes = Math.max(1, Math.ceil((failure.retryAfterSec ?? 900) / 60));
        setError(MESSAGES.locked(minutes));
      } else {
        setError(MESSAGES.badLogin);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <h1>SimplyBot</h1>
      <p className="subtitle">Zaloguj się, aby prowadzić rozmowy testowe.</p>
      <form
        className="login-form"
        onSubmit={(e) => void submit(e)}
        onKeyDown={(e) => {
          if (e.key !== "Escape" || busy) return;
          if (!loginName && !password && !error) return;
          e.preventDefault();
          setLoginName("");
          setPassword("");
          setShowPassword(false);
          setError(null);
          loginInput.current?.focus();
        }}
      >
        <label htmlFor="login">Login</label>
        <input
          ref={loginInput}
          id="login"
          name="username"
          autoComplete="username"
          value={loginName}
          disabled={busy}
          onChange={(e) => {
            setLoginName(e.target.value);
            if (error) setError(null);
          }}
          required
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "login-error" : undefined}
        />
        <label htmlFor="password">Hasło</label>
        <div className="password-row">
          <input
            id="password"
            name="password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            value={password}
            disabled={busy}
            onChange={(e) => {
              setPassword(e.target.value);
              if (error) setError(null);
            }}
            required
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? "login-error" : undefined}
          />
          <button
            type="button"
            className="secondary"
            aria-pressed={showPassword}
            aria-controls="password"
            disabled={busy}
            onClick={() => setShowPassword((v) => !v)}
          >
            {showPassword ? "Ukryj" : "Pokaż"}
          </button>
        </div>
        {error && (
          <p id="login-error" className="error" role="alert">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy || !loginName.trim() || !password}
          aria-busy={busy || undefined}
        >
          {busy ? "Logowanie…" : "Zaloguj się"}
        </button>
        <p className="hint">{MESSAGES.noAccount}</p>
      </form>
    </main>
  );
}

function passwordChangeError(failure: unknown): string {
  if (failure instanceof ApiError) {
    if (failure.message === "weak_password") return "Hasło nie spełnia wymagań.";
    if (failure.message === "invalid_credentials") return "Obecne hasło jest nieprawidłowe.";
  }
  return "Nie udało się zmienić hasła.";
}

function AdminBotProfilesPanel({ onSessionExpired }: { onSessionExpired?: () => void }) {
  const [rows, setRows] = useState<AdminBotProfile[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const ac = new AbortController();
    void (async () => {
      try {
        const data = await fetchAdminBotProfiles(ac.signal);
        if (ac.signal.aborted) return;
        setRows(data.profiles ?? []);
        setLoadError(null);
      } catch (failure) {
        if (ac.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onSessionExpired?.();
          return;
        }
        setLoadError("Nie udało się wczytać profili bota.");
      } finally {
        if (!ac.signal.aborted) setLoading(false);
      }
    })();
    return () => ac.abort();
  }, [onSessionExpired]);

  async function save() {
    setSaveError(null);
    setOk(false);
    setBusy(true);
    try {
      const payload = rows.map((row) => ({
        ...row,
        voice_prompt: row.voice_prompt?.trim() ? row.voice_prompt : null,
      }));
      const data = await saveAdminBotProfiles({ profiles: payload });
      setRows(data.profiles ?? []);
      setOk(true);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionExpired?.();
        return;
      }
      setSaveError("Zapis profili nie powiódł się.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <section className="prompt-settings" aria-busy="true">
        <h3>Profile bota (głos)</h3>
        <p className="hint">Wczytywanie…</p>
      </section>
    );
  }

  if (loadError) {
    return (
      <section className="prompt-settings">
        <h3>Profile bota (głos)</h3>
        <p className="error" role="alert">
          {loadError}
        </p>
      </section>
    );
  }

  return (
    <section className="prompt-settings">
      <h3>Profile bota (głos)</h3>
      <p className="hint">
        Głos ElevenLabs, tempo i opcjonalne reguły odpowiedzi (prompt głosowy) per profil. Puste ID
        głosu → zmienna <code>VOICE_GATEWAY_ELEVENLABS_VOICE_ID</code> na bramce. Globalne reguły
        text/voice są w panelu „Prompty odpowiedzi”; tu nadpisanie tylko dla kanału głosowego.
      </p>
      {rows.map((row, index) => (
        <fieldset key={row.id} className="profile-row">
          <legend>{row.name}</legend>
          <label htmlFor={`profile-voice-${row.id}`}>ElevenLabs voice ID</label>
          <input
            id={`profile-voice-${row.id}`}
            type="text"
            value={row.elevenlabs_voice_id}
            disabled={busy}
            onChange={(e) => {
              const next = [...rows];
              next[index] = { ...row, elevenlabs_voice_id: e.target.value };
              setRows(next);
            }}
          />
          <label htmlFor={`profile-rate-${row.id}`}>Tempo mowy</label>
          <input
            id={`profile-rate-${row.id}`}
            type="number"
            min={0.5}
            max={2}
            step={0.01}
            value={row.speech_rate}
            disabled={busy}
            onChange={(e) => {
              const next = [...rows];
              next[index] = { ...row, speech_rate: Number(e.target.value) };
              setRows(next);
            }}
          />
          <label htmlFor={`profile-prompt-${row.id}`}>Reguły odpowiedzi (prompt głosowy)</label>
          <textarea
            id={`profile-prompt-${row.id}`}
            rows={6}
            value={row.voice_prompt ?? ""}
            disabled={busy}
            placeholder="Puste = reguły z panelu „Prompty odpowiedzi” (voice)."
            onChange={(e) => {
              const next = [...rows];
              next[index] = { ...row, voice_prompt: e.target.value };
              setRows(next);
              if (saveError) setSaveError(null);
              if (ok) setOk(false);
            }}
          />
        </fieldset>
      ))}
      {saveError ? (
        <p className="error" role="alert">
          {saveError}
        </p>
      ) : null}
      {ok ? (
        <p className="status" role="status">
          Profile zapisane.
        </p>
      ) : null}
      <button
        type="button"
        disabled={busy}
        aria-busy={busy || undefined}
        onClick={() => void save()}
      >
        {busy ? "Zapisywanie…" : "Zapisz profile"}
      </button>
    </section>
  );
}

function AdminPromptsPanel({ onSessionExpired }: { onSessionExpired?: () => void }) {
  const [text, setText] = useState("");
  const [voice, setVoice] = useState("");
  const [textCustom, setTextCustom] = useState(false);
  const [voiceCustom, setVoiceCustom] = useState(false);
  const [defaults, setDefaults] = useState<{ text: string; voice: string } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const ac = new AbortController();
    void (async () => {
      try {
        const data = await fetchAnswerPrompts(ac.signal);
        if (ac.signal.aborted) return;
        setText(data.text);
        setVoice(data.voice);
        setTextCustom(data.text_is_custom);
        setVoiceCustom(data.voice_is_custom);
        setDefaults(data.defaults);
        setLoadError(null);
      } catch (failure) {
        if (ac.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onSessionExpired?.();
          return;
        }
        setLoadError("Nie udało się wczytać promptów.");
      } finally {
        if (!ac.signal.aborted) setLoading(false);
      }
    })();
    return () => ac.abort();
  }, [onSessionExpired]);

  async function persist(body: {
    text?: string;
    voice?: string;
    reset_text?: boolean;
    reset_voice?: boolean;
  }) {
    setSaveError(null);
    setOk(false);
    setBusy(true);
    try {
      const data = await saveAnswerPrompts(body);
      setText(data.text);
      setVoice(data.voice);
      setTextCustom(data.text_is_custom);
      setVoiceCustom(data.voice_is_custom);
      setDefaults(data.defaults);
      setOk(true);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionExpired?.();
        return;
      }
      setSaveError("Zapis promptów nie powiódł się.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <section className="prompt-settings" aria-busy="true">
        <h3>Prompty odpowiedzi</h3>
        <p className="hint">Wczytywanie…</p>
      </section>
    );
  }

  if (loadError || !defaults) {
    return (
      <section className="prompt-settings">
        <h3>Prompty odpowiedzi</h3>
        <p className="error" role="alert">
          {loadError ?? "Brak danych."}
        </p>
      </section>
    );
  }

  return (
    <section className="prompt-settings">
      <h3>Prompty odpowiedzi</h3>
      <p className="hint">
        Globalne reguły odpowiedzi (text/voice): nie zgadywać, cytować źródła, dopytać przy
        niepewności. Zapis w bazie — bez edycji plików. Nadpisanie głosowe per profil jest w
        „Profile bota”.
      </p>
      <label htmlFor="prompt-text">Czat (text){textCustom ? " — własny" : " — domyślny"}</label>
      <textarea
        id="prompt-text"
        rows={8}
        value={text}
        disabled={busy}
        onChange={(e) => {
          setText(e.target.value);
          if (saveError) setSaveError(null);
          if (ok) setOk(false);
        }}
      />
      <label htmlFor="prompt-voice">Głos (voice){voiceCustom ? " — własny" : " — domyślny"}</label>
      <textarea
        id="prompt-voice"
        rows={8}
        value={voice}
        disabled={busy}
        onChange={(e) => {
          setVoice(e.target.value);
          if (saveError) setSaveError(null);
          if (ok) setOk(false);
        }}
      />
      {saveError && (
        <p className="error" role="alert">
          {saveError}
        </p>
      )}
      {ok && (
        <p className="status" role="status">
          Prompty zapisane.
        </p>
      )}
      <div className="composer-row">
        <button
          type="button"
          disabled={busy || !text.trim() || !voice.trim()}
          aria-busy={busy || undefined}
          onClick={() => void persist({ text, voice })}
        >
          {busy ? "Zapisywanie…" : "Zapisz prompty"}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy || (!textCustom && !voiceCustom)}
          onClick={() => void persist({ reset_text: true, reset_voice: true })}
        >
          Przywróć domyślne
        </button>
      </div>
    </section>
  );
}

function SettingsPanel({
  me,
  onDone,
  onPasswordChanged,
  onSessionExpired,
}: {
  me: Me;
  onDone: () => void;
  onPasswordChanged: (me: Me) => void;
  onSessionExpired?: () => void;
}) {
  const [currentPassword, setCurrent] = useState("");
  const [newPassword, setNew] = useState("");
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const currentRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    currentRef.current?.focus();
  }, []);

  // Fokus po błędzie, gdy pola znów są odblokowane (disabled podczas busy).
  useEffect(() => {
    if (error && !busy) currentRef.current?.focus();
  }, [error, busy]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setOk(false);
    setBusy(true);
    try {
      const updated = await changePassword(currentPassword, newPassword);
      onPasswordChanged(updated);
      setCurrent("");
      setNew("");
      setShowCurrent(false);
      setShowNew(false);
      setOk(true);
    } catch (failure) {
      setError(passwordChangeError(failure));
    } finally {
      setBusy(false);
    }
  }

  const errorIds = error ? "password-change-error" : undefined;
  const newDescribedBy =
    [errorIds, "new-password-policy-hint"].filter(Boolean).join(" ") || undefined;

  return (
    <main className="settings">
      <h2>Ustawienia</h2>
      <p>
        Konto: {me.login} ({me.role === "admin" ? "admin" : "użytkownik"})
      </p>
      {!me.must_change_password && <VoiceSettingsPanel onSessionExpired={onSessionExpired} />}
      {me.role === "admin" && !me.must_change_password && (
        <>
          <AdminPromptsPanel onSessionExpired={onSessionExpired} />
          <AdminBotProfilesPanel onSessionExpired={onSessionExpired} />
        </>
      )}
      <form onSubmit={(e) => void submit(e)}>
        <h3>Zmień hasło</h3>
        {me.must_change_password && (
          <p role="status">Przed kontynuowaniem musisz zmienić hasło tymczasowe.</p>
        )}
        <label htmlFor="current-password">Obecne hasło</label>
        <div className="password-row">
          <input
            ref={currentRef}
            id="current-password"
            type={showCurrent ? "text" : "password"}
            autoComplete="current-password"
            value={currentPassword}
            disabled={busy}
            onChange={(e) => {
              setCurrent(e.target.value);
              if (error) setError(null);
              if (ok) setOk(false);
            }}
            required
            aria-invalid={error ? true : undefined}
            aria-describedby={errorIds}
          />
          <button
            type="button"
            className="secondary"
            aria-pressed={showCurrent}
            aria-controls="current-password"
            disabled={busy}
            onClick={() => setShowCurrent((value) => !value)}
          >
            {showCurrent ? "Ukryj" : "Pokaż"}
          </button>
        </div>
        <label htmlFor="new-password">Nowe hasło</label>
        <div className="password-row">
          <input
            id="new-password"
            type={showNew ? "text" : "password"}
            autoComplete="new-password"
            value={newPassword}
            disabled={busy}
            onChange={(e) => {
              setNew(e.target.value);
              if (error) setError(null);
              if (ok) setOk(false);
            }}
            required
            minLength={12}
            aria-invalid={error ? true : undefined}
            aria-describedby={newDescribedBy}
          />
          <button
            type="button"
            className="secondary"
            aria-pressed={showNew}
            aria-controls="new-password"
            disabled={busy}
            onClick={() => setShowNew((value) => !value)}
          >
            {showNew ? "Ukryj" : "Pokaż"}
          </button>
        </div>
        <p id="new-password-policy-hint" className="hint">
          Minimum 12 znaków.
        </p>
        {error && (
          <p id="password-change-error" className="error" role="alert">
            {error}
          </p>
        )}
        {ok && (
          <p className="status" role="status">
            Hasło zmienione.
          </p>
        )}
        <div className="composer-row">
          <button
            type="submit"
            disabled={busy || newPassword.length < 12}
            aria-busy={busy || undefined}
          >
            {busy ? "Zapisywanie…" : "Zapisz hasło"}
          </button>
          {!me.must_change_password && (
            <button type="button" className="secondary" disabled={busy} onClick={onDone}>
              Wróć do czatu
            </button>
          )}
        </div>
      </form>
    </main>
  );
}

interface ChatProps {
  turnTimeoutMs: number;
  onRestart: () => void;
  restartButton: RefObject<HTMLButtonElement | null>;
  focusOnReady: boolean;
  /** Czat jest widoczny (poza ekranem czatu zostaje zamontowany, ale ukryty). */
  active: boolean;
  initialDraft: string;
  onDraftKeep: (draft: string) => void;
  onSessionExpired: () => void;
  /** true podczas starting/sending — nagłówek blokuje „Nowa rozmowa”. */
  onTurnBusy: (busy: boolean) => void;
  /** Bieżące conversation_id — domyślna rozmowa w zakładce Debug. */
  onConversationId?: (id: string | null) => void;
  /** Admin/operator: panel z pełnym JSON Raggera pod odpowiedzią. */
  showKnowledgeDebug: boolean;
  /** Admin: przejście do zakładki Debug dla tury z JSON Raggera. */
  onOpenDebugTurn?: (conversationId: string, turnIndex: number) => void;
}

/** Indeks tury Debug (pary user→bot) dla wiadomości bota w logu czatu. */
function debugTurnIndexForMessage(messages: Message[], messageId: number): number {
  let index = -1;
  let awaitingBot = false;
  for (const message of messages) {
    if (message.role === "user") {
      awaitingBot = true;
      continue;
    }
    if (message.role === "bot" && awaitingBot) {
      index += 1;
      if (message.id === messageId) return index;
      awaitingBot = false;
    }
  }
  return Math.max(index, 0);
}

/** Fokus zginął (np. kliknięty przycisk zniknął albo stał się `disabled`). */
function focusLost(): boolean {
  const active = document.activeElement;
  return (
    !active || active === document.body || (active instanceof HTMLButtonElement && active.disabled)
  );
}

function Chat({
  turnTimeoutMs,
  onRestart,
  restartButton,
  focusOnReady,
  active,
  initialDraft,
  onDraftKeep,
  onSessionExpired,
  onTurnBusy,
  onConversationId,
  showKnowledgeDebug,
  onOpenDebugTurn,
}: ChatProps) {
  const [phase, setPhase] = useState<Phase>("starting");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [activeProductId, setActiveProductId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [filler, setFiller] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState(initialDraft);
  const [openSourcesId, setOpenSourcesId] = useState<number | null>(null);
  const [openRaggerId, setOpenRaggerId] = useState<number | null>(null);

  const nextId = useRef(0);
  const turn = useRef<AbortController | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLOListElement>(null);
  const startRetry = useRef<HTMLButtonElement>(null);
  const focusedOnStart = useRef(false);
  const draftConsumed = useRef(false);
  const wasSending = useRef(false);
  const wasActive = useRef(active);

  const add = useCallback((role: Message["role"], text: string, citations: Citation[] = []) => {
    const id = nextId.current++;
    setMessages((all) => [
      ...all,
      {
        id,
        role,
        text,
        citations,
        route: "",
        clarification_needed: false,
        ragger_response: null,
        knowledge_answer: null,
        interrupted: false,
      },
    ]);
    return id;
  }, []);

  const update = useCallback((id: number, change: (m: Message) => Message) => {
    setMessages((all) => all.map((m) => (m.id === id ? change(m) : m)));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    setPhase("starting");
    createConversation(controller.signal)
      .then(({ conversation_id, greeting, product_id }) => {
        setConversationId(conversation_id);
        onConversationId?.(conversation_id);
        if (product_id) setActiveProductId(product_id);
        add("bot", greeting);
        setPhase("ready");
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onSessionExpired();
          return;
        }
        setError(MESSAGES.startError);
        setPhase("start-error");
      });
    return () => {
      controller.abort();
      onConversationId?.(null);
    };
  }, [add, onConversationId, onSessionExpired]);

  useEffect(() => {
    if (phase === "ended" || phase === "expired") restartButton.current?.focus();
    if (phase === "start-error") startRetry.current?.focus();
    if (phase === "ready" && !focusedOnStart.current) {
      focusedOnStart.current = true;
      if (focusOnReady) input.current?.focus();
    }
    // Wysłanie przyciskiem blokuje go (`disabled`) i fokus spada na <body>: po turze wracamy do pola.
    if (phase === "ready" && wasSending.current) {
      if (focusLost()) input.current?.focus();
    }
    wasSending.current = phase === "sending";
  }, [phase, restartButton, focusOnReady]);

  // Powrót na ekran czatu (np. z Ustawień): przycisk „Wróć” znika, więc oddajemy fokus polu.
  useEffect(() => {
    if (active && !wasActive.current && phase === "ready" && focusLost()) input.current?.focus();
    wasActive.current = active;
  }, [active, phase]);

  const lastMessage = messages.at(-1);
  // `active` w zależnościach: ukryty czat (display: none) traci pozycję przewinięcia, więc po
  // powrocie na ekran czatu przewijamy log do najnowszej wiadomości.
  useEffect(() => {
    if (active && lastMessage && logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [lastMessage, active]);

  useEffect(() => () => turn.current?.abort(), []);

  // Nowa tura: zwijamy otwarte Źródła / Ragger JSON, żeby nie zasłaniały strumienia.
  useEffect(() => {
    if (phase === "sending") {
      setOpenSourcesId(null);
      setOpenRaggerId(null);
    }
  }, [phase]);

  // Layout: odblokuj „Nowa rozmowa” zanim efekt fokusu (ended/expired) ustawi fokus na przycisku.
  useLayoutEffect(() => {
    onTurnBusy(phase === "starting" || phase === "sending");
    return () => onTurnBusy(false);
  }, [phase, onTurnBusy]);

  // Szkic zachowany po wygaśnięciu sesji wraca tylko raz: czyścimy go po użyciu, żeby kolejne
  // „Nowa rozmowa” nie odtwarzały starego tekstu.
  useEffect(() => {
    if (draftConsumed.current) return;
    draftConsumed.current = true;
    if (initialDraft) onDraftKeep("");
  }, [initialDraft, onDraftKeep]);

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
          const {
            citations,
            end_conversation,
            ragger_response,
            knowledge_answer,
            product_id,
            route,
            clarification_needed,
          } = ev.final;
          if (product_id) setActiveProductId(product_id);
          // Cytaty z wiedzy (Ragger / FakeKnowledge) w `final` — lista odnośników pod turą (D-63).
          // H2/W7: treść (kwoty) z ramki knowledge_answer, nie z chwilowego streamu.
          if (botId !== null) {
            update(botId, (m) => ({
              ...m,
              text: botTextFromFinalAnswer(m.text, knowledge_answer),
              citations,
              route,
              clarification_needed,
              ragger_response,
              knowledge_answer,
            }));
          } else if (
            citations.length > 0 ||
            ragger_response ||
            route === "knowledge" ||
            clarification_needed
          ) {
            const id = add("bot", "", citations);
            update(id, (m) => ({
              ...m,
              route,
              clarification_needed,
              ragger_response,
              knowledge_answer,
            }));
          }
          setPhase(end_conversation ? "ended" : "ready");
        }
      }
    } catch (failure) {
      if (controller.signal.aborted && !timedOut) return;
      const id = botId;
      if (id !== null) update(id, (m) => ({ ...m, interrupted: true }));
      if (failure instanceof ApiError && failure.status === 401) {
        onDraftKeep(text);
        setError(MESSAGES.sessionExpired);
        onSessionExpired();
        return;
      }
      if (failure instanceof ApiError && failure.status === 403) {
        setDraft(text);
        setError(MESSAGES.forbidden);
        setPhase("ready");
        return;
      }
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
  const statusText =
    phase === "starting"
      ? "Łączę z SimplyBotem…"
      : filler || (phase === "sending" ? "Piszę odpowiedź…" : "");
  const composerClosed = phase === "ended" || phase === "expired";
  const showCharCount = phase === "ready";
  const nearLimit = draft.length >= MAX_CHARS - 200;

  return (
    <main className="chat">
      {activeProductId ? (
        <p className="session-product" role="status" aria-live="polite">
          Produkt sesji:{" "}
          <span className="badge badge-product">{productLabel(activeProductId)}</span>
        </p>
      ) : null}
      <ol
        ref={logRef}
        className="log"
        role="log"
        aria-live="polite"
        aria-busy={phase === "starting" || phase === "sending"}
        aria-label="Rozmowa"
      >
        {messages.map((m) => (
          <li
            key={m.id}
            className={
              m.interrupted ? `message ${m.role} message-interrupted` : `message ${m.role}`
            }
          >
            <span className="visually-hidden">{m.role === "user" ? "Ty:" : "Bot:"}</span>
            <p>{m.text}</p>
            {m.interrupted ? (
              <span
                className="badge badge-interrupted"
                role="status"
                aria-label="odpowiedź przerwana"
              >
                przerwane
              </span>
            ) : null}
            {m.citations.length > 0 ? (
              <SourcesPanel
                citations={m.citations}
                open={openSourcesId === m.id}
                onOpenChange={(next) => setOpenSourcesId(next ? m.id : null)}
              />
            ) : m.clarification_needed ? (
              <p className="sources-empty sources-clarifying" role="status">
                {MESSAGES.clarifying}
              </p>
            ) : m.route === "knowledge" ? (
              <p className="sources-empty" role="status">
                {MESSAGES.noSources}
              </p>
            ) : null}
            {showKnowledgeDebug && m.ragger_response ? (
              <RaggerDebugPanel
                raggerResponse={m.ragger_response}
                knowledgeAnswer={m.knowledge_answer}
                open={openRaggerId === m.id}
                onOpenChange={(next) => setOpenRaggerId(next ? m.id : null)}
                onOpenInDebug={
                  onOpenDebugTurn && conversationId
                    ? () =>
                        onOpenDebugTurn(conversationId, debugTurnIndexForMessage(messages, m.id))
                    : undefined
                }
              />
            ) : null}
          </li>
        ))}
      </ol>

      {statusText ? (
        <p id="chat-status" className="status" role="status" aria-live="polite">
          {statusText}
        </p>
      ) : null}

      {error && (
        <div id="chat-turn-error" className="error" role="alert">
          <p>{error}</p>
          {phase === "start-error" || composerClosed ? (
            <button
              ref={phase === "start-error" ? startRetry : undefined}
              type="button"
              onClick={onRestart}
            >
              {phase === "start-error" ? "Spróbuj ponownie" : "Rozpocznij nową rozmowę"}
            </button>
          ) : phase === "ready" ? (
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setError(null);
                queueMicrotask(() => input.current?.focus());
              }}
            >
              Zamknij
            </button>
          ) : null}
        </div>
      )}

      <form
        className="composer"
        aria-busy={phase === "starting" || phase === "sending" || undefined}
        onSubmit={(e) => void send(e)}
      >
        <label htmlFor="message">Twoja wiadomość</label>
        <div className="composer-row">
          <input
            ref={input}
            id="message"
            type="text"
            autoComplete="off"
            maxLength={MAX_CHARS}
            value={draft}
            disabled={locked}
            aria-invalid={error && phase === "ready" ? true : undefined}
            onChange={(e) => {
              setDraft(e.target.value);
              if (error && phase === "ready") setError(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape" && !locked && draft) {
                e.preventDefault();
                // Bez stopPropagation Escape by też zwinął otwarte Źródła (listener na window).
                e.stopPropagation();
                setDraft("");
              }
            }}
            aria-describedby={
              [
                error && (phase === "ready" || phase === "start-error" || composerClosed)
                  ? "chat-turn-error"
                  : null,
                statusText ? "chat-status" : null,
                showCharCount ? "message-char-count" : null,
              ]
                .filter(Boolean)
                .join(" ") || undefined
            }
            aria-busy={phase === "starting" || phase === "sending" || undefined}
            placeholder={
              composerClosed
                ? "Rozmowa zakończona — użyj „Nowa rozmowa”"
                : phase === "sending"
                  ? "Piszę odpowiedź…"
                  : phase === "starting"
                    ? "Łączę z SimplyBotem…"
                    : "Np. ile kosztuje wypłata z bankomatu?"
            }
          />
          {!locked && draft ? (
            <button
              type="button"
              className="secondary"
              aria-label="Wyczyść szkic"
              onClick={() => {
                setDraft("");
                queueMicrotask(() => input.current?.focus());
              }}
            >
              Wyczyść
            </button>
          ) : null}
          <button
            type="submit"
            disabled={locked || draft.trim() === ""}
            aria-busy={phase === "starting" || phase === "sending" || undefined}
          >
            {phase === "starting" ? "Łączę…" : phase === "sending" ? "Wysyłanie…" : "Wyślij"}
          </button>
        </div>
        {showCharCount ? (
          <p
            id="message-char-count"
            className={
              nearLimit ? "hint composer-count composer-count-warn" : "hint composer-count"
            }
            aria-live={nearLimit ? "polite" : "off"}
          >
            {draft.length}/{MAX_CHARS}
          </p>
        ) : null}
        {composerClosed && !error ? (
          <p className="composer-closed-actions">
            <button type="button" className="secondary" onClick={onRestart}>
              Rozpocznij nową rozmowę
            </button>
          </p>
        ) : null}
      </form>
    </main>
  );
}

/** F15: cytaty wiedzy schowane za przyciskiem „Źródła” (domyślnie zwinięte; max jeden otwarty). */
function SourcesPanel({
  citations,
  open,
  onOpenChange,
}: {
  citations: Citation[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const panelId = useId();
  const toggleRef = useRef<HTMLButtonElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const count = citations.length;
  const label = open ? `Ukryj źródła (${count})` : `Źródła (${count})`;

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      onOpenChange(false);
      toggleRef.current?.focus();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onOpenChange]);

  useEffect(() => {
    if (open) listRef.current?.focus();
  }, [open]);

  return (
    <div className="sources-panel">
      <button
        ref={toggleRef}
        type="button"
        className="secondary sources-toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => onOpenChange(!open)}
      >
        {label}
      </button>
      {open ? (
        <ul ref={listRef} id={panelId} className="sources" aria-label="Źródła" tabIndex={-1}>
          {citations.map((c) => (
            <li key={`${c.doc_id}|${c.locator}`}>
              <cite>{c.title.trim()}</cite>
              {c.locator ? <span className="sources-locator">{c.locator}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/** Pełny JSON odpowiedzi Raggera (i opcjonalnie answerera) — tylko admin/operator. */
function RaggerDebugPanel({
  raggerResponse,
  knowledgeAnswer,
  open,
  onOpenChange,
  onOpenInDebug,
}: {
  raggerResponse: Record<string, unknown>;
  knowledgeAnswer: Record<string, unknown> | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onOpenInDebug?: () => void;
}) {
  const panelId = useId();
  const toggleRef = useRef<HTMLButtonElement>(null);
  const preRef = useRef<HTMLPreElement>(null);
  const payload =
    knowledgeAnswer != null
      ? { search: raggerResponse, answer: knowledgeAnswer }
      : { search: raggerResponse };
  const label = open ? "Ukryj JSON Raggera" : "JSON Raggera";

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      onOpenChange(false);
      toggleRef.current?.focus();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onOpenChange]);

  useEffect(() => {
    if (open) preRef.current?.focus();
  }, [open]);

  return (
    <div className="sources-panel ragger-debug-panel">
      <div className="ragger-debug-actions">
        <button
          ref={toggleRef}
          type="button"
          className="secondary sources-toggle"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => onOpenChange(!open)}
        >
          {label}
        </button>
        {onOpenInDebug ? (
          <button type="button" className="secondary sources-toggle" onClick={onOpenInDebug}>
            Otwórz w Debug
          </button>
        ) : null}
      </div>
      {open ? (
        // biome-ignore lint/a11y/useAriaPropsSupportedByRole: nazwa dla czytników i testów
        <pre
          ref={preRef}
          id={panelId}
          className="ragger-debug-json"
          aria-label="JSON odpowiedzi Raggera"
          tabIndex={-1}
        >
          {JSON.stringify(payload, null, 2)}
        </pre>
      ) : null}
    </div>
  );
}
