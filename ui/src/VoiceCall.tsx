import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import {
  ApiError,
  type BotProfileSummary,
  csrfToken,
  fetchBotProfiles,
  fetchVoiceSettings,
} from "./api";
import { encodeUtterance, parseVoiceInbound, type VoiceInbound, voiceWsUrl } from "./voiceGateway";

type Phase = "idle" | "connecting" | "live" | "ended" | "mic_denied" | "error";

interface Line {
  id: number;
  role: "user" | "bot" | "status";
  text: string;
}

const ERRORS: Record<string, string> = {
  invalid_start: "Nie udało się rozpocząć rozmowy głosowej.",
  unauthenticated: "Sesja wygasła. Zaloguj się ponownie.",
  conversation_unavailable: "Nie udało się utworzyć rozmowy głosowej.",
  audio_too_large: "Wypowiedź jest zbyt długa.",
  session_limit: "Osiągnięto limit wypowiedzi w tej rozmowie.",
  empty_utterance: "Nie usłyszałem wypowiedzi — spróbuj ponownie.",
  unknown_message: "Nieznana wiadomość od bramki głosowej.",
  bot_core_unavailable: "Bot-core jest niedostępny.",
  speech_unavailable: "Usługa mowy (STT/TTS) jest niedostępna.",
};

interface Props {
  onSessionExpired?: () => void;
}

/**
 * VA-01: „Zadzwoń (Track A)” — mikrofon + WS `/v1/voice/ws`.
 * Format audio (Q-49) nieustalony: przy stub STT wysyłamy UTF-8 tekst wypowiedzi jako ramki binarne.
 */
export function VoiceCall({ onSessionExpired }: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [status, setStatus] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [draft, setDraft] = useState("");
  const [, setAwaitingBot] = useState(false);
  const nextId = useRef(1);
  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MediaStream | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const pendingAudio = useRef<ArrayBuffer | null>(null);
  const phaseRef = useRef<Phase>(phase);
  const intentionalClose = useRef(false);
  const logId = useId();
  const inputId = useId();
  const profileSelectId = useId();
  const [profiles, setProfiles] = useState<BotProfileSummary[]>([]);
  const [profileId, setProfileId] = useState("");
  const [profilesError, setProfilesError] = useState<string | null>(null);

  useEffect(() => {
    phaseRef.current = phase;
  }, [phase]);

  useEffect(() => {
    const ac = new AbortController();
    void (async () => {
      try {
        const [catalog, settings] = await Promise.all([
          fetchBotProfiles(ac.signal),
          fetchVoiceSettings(ac.signal).catch((failure) => {
            // Brak ustawień konta → katalog; 401 = koniec sesji.
            if (failure instanceof ApiError && failure.status === 401) throw failure;
            return null;
          }),
        ]);
        if (ac.signal.aborted) return;
        setProfiles(catalog.profiles ?? []);
        const preferred = settings?.profile_id?.trim();
        setProfileId(
          preferred && catalog.profiles.some((p) => p.id === preferred)
            ? preferred
            : (catalog.default_profile_id ?? ""),
        );
        setProfilesError(null);
      } catch (failure) {
        if (ac.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onSessionExpired?.();
          return;
        }
        setProfilesError("Nie udało się wczytać profili głosu.");
      }
    })();
    return () => ac.abort();
  }, [onSessionExpired]);

  function push(role: Line["role"], text: string) {
    const id = nextId.current++;
    setLines((prev) => [...prev, { id, role, text }]);
  }

  function stopMic() {
    for (const track of micRef.current?.getTracks() ?? []) track.stop();
    micRef.current = null;
  }

  function closeSocket() {
    const ws = wsRef.current;
    wsRef.current = null;
    if (!ws) return;
    intentionalClose.current = true;
    if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
      try {
        if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "end" }));
      } catch {
        // zamykamy i tak
      }
      ws.close(1000);
    }
  }

  function hangUp(next: Phase = "ended") {
    closeSocket();
    stopMic();
    pendingAudio.current = null;
    setAwaitingBot(false);
    setPhase(next);
    if (next === "ended") setStatus("Rozmowa głosowa zakończona.");
  }

  useEffect(() => {
    return () => {
      const ws = wsRef.current;
      wsRef.current = null;
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        try {
          if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "end" }));
        } catch {
          // unmount
        }
        ws.close(1000);
      }
      for (const track of micRef.current?.getTracks() ?? []) track.stop();
      micRef.current = null;
    };
  }, []);

  function stopPlayback() {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
  }

  async function playBinary(buffer: ArrayBuffer) {
    // Stub TTS zwraca UTF-8 zdania — odtwarzanie może się nie udać; tekst i tak jest w logu.
    try {
      const blob = new Blob([buffer], { type: "audio/mpeg" });
      const url = URL.createObjectURL(blob);
      const audio = audioRef.current ?? new Audio();
      audioRef.current = audio;
      audio.src = url;
      await audio.play();
      URL.revokeObjectURL(url);
    } catch {
      // ponytail: Q-49 — prawdziwy codec później
    }
  }

  function onInbound(msg: VoiceInbound) {
    switch (msg.type) {
      case "ready":
        setPhase("live");
        setStatus("Połączono — możesz mówić (stub: wpisz wypowiedź).");
        push("status", `Rozmowa głosowa ${msg.conversation_id}`);
        break;
      case "transcript":
        push("user", msg.text);
        setAwaitingBot(true);
        setStatus("Piszę odpowiedź…");
        break;
      case "filler":
      case "sentence":
        push("bot", msg.text);
        setStatus(msg.type === "filler" ? msg.text : "Słucham odpowiedzi…");
        break;
      case "final":
        setAwaitingBot(false);
        setStatus(msg.end_conversation ? "Bot zakończył rozmowę." : "Twoja kolej.");
        if (msg.end_conversation) hangUp("ended");
        break;
      case "barge_in":
        stopPlayback();
        setAwaitingBot(false);
        setStatus("Przerwano odpowiedź bota — możesz mówić dalej.");
        break;
      case "error": {
        const critical = !["empty_utterance", "unknown_message"].includes(msg.code);
        const text = ERRORS[msg.code] ?? `Błąd bramki głosowej (${msg.code}).`;
        if (msg.code === "unauthenticated") {
          hangUp("error");
          setError(text);
          onSessionExpired?.();
          return;
        }
        setError(text);
        if (critical && msg.code !== "empty_utterance") {
          // empty już w critical=false; audio_too_large itd. zostawiają gniazdo wg gateway
          setAwaitingBot(false);
          setStatus("");
        }
        break;
      }
    }
  }

  async function startCall() {
    if (phase === "connecting" || phase === "live") return;
    setError(null);
    setLines([]);
    setDraft("");
    setPhase("connecting");
    setStatus("Proszę o dostęp do mikrofonu…");

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setPhase("mic_denied");
      setStatus("");
      setError("Brak zgody na mikrofon. Zezwól w przeglądarce i spróbuj ponownie.");
      return;
    }
    micRef.current = stream;

    const csrf = csrfToken();
    if (!csrf) {
      stopMic();
      setPhase("error");
      setError("Brak tokenu CSRF w sesji. Odśwież stronę lub zaloguj się ponownie.");
      onSessionExpired?.();
      return;
    }

    setStatus("Łączę z bramką głosową…");
    const ws = new WebSocket(voiceWsUrl());
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      const start: Record<string, string> = { type: "start", csrf_token: csrf };
      if (profileId) start.profile_id = profileId;
      ws.send(JSON.stringify(start));
    };

    ws.onmessage = (event) => {
      if (typeof event.data !== "string") {
        const buffer = event.data instanceof ArrayBuffer ? event.data : null;
        if (buffer) {
          pendingAudio.current = buffer;
          void playBinary(buffer);
        }
        return;
      }
      const msg = parseVoiceInbound(event.data);
      if (msg) onInbound(msg);
    };

    ws.onerror = () => {
      setError("Połączenie WebSocket z bramką głosową nie powiodło się.");
      setPhase("error");
    };

    ws.onclose = (ev) => {
      stopMic();
      wsRef.current = null;
      setAwaitingBot(false);
      const intentional = intentionalClose.current;
      intentionalClose.current = false;
      if (intentional || phaseRef.current === "ended") {
        if (phaseRef.current !== "error") {
          setPhase("ended");
          setStatus("Rozmowa głosowa zakończona.");
        }
        return;
      }
      if (ev.code === 1000) {
        setPhase("ended");
        setStatus("Rozmowa głosowa zakończona.");
        return;
      }
      if (ev.code === 1008) {
        setPhase("error");
        setError("Bramka odrzuciła połączenie (sesja lub origin).");
        return;
      }
      if (ev.code === 1011) {
        setPhase("error");
        setError(ERRORS.bot_core_unavailable);
        return;
      }
      if (phaseRef.current !== "error") {
        setPhase("error");
        setError("Połączenie głosowe zostało przerwane.");
      }
    };
  }

  function endSpeech(event: FormEvent) {
    event.preventDefault();
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN || phase !== "live") return;
    const text = draft.trim();
    if (!text) {
      setError("Wpisz treść wypowiedzi (stub STT oczekuje UTF-8).");
      return;
    }
    setError(null);
    ws.send(encodeUtterance(text));
    ws.send(JSON.stringify({ type: "end_of_speech" }));
    setDraft("");
    setAwaitingBot(true);
    setStatus("Wysyłam wypowiedź…");
  }

  const live = phase === "live";
  const busy = phase === "connecting";

  return (
    <section className="voice-call" aria-label="Rozmowa głosowa Track A">
      {profiles.length > 0 && (phase === "idle" || phase === "ended" || phase === "error") ? (
        <div className="voice-profile-picker">
          <label htmlFor={profileSelectId}>Profil bota (ta rozmowa)</label>
          <select
            id={profileSelectId}
            value={profileId}
            disabled={busy}
            onChange={(e) => setProfileId(e.target.value)}
          >
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <p className="hint">Trwały profil i tempo ustawisz w Ustawieniach → Głos.</p>
        </div>
      ) : null}
      {profilesError ? (
        <p className="error" role="alert">
          {profilesError}
        </p>
      ) : null}
      <div className="voice-call-controls">
        {phase === "idle" || phase === "ended" || phase === "error" || phase === "mic_denied" ? (
          <button
            type="button"
            disabled={!profileId || Boolean(profilesError)}
            onClick={() => void startCall()}
          >
            Zadzwoń (Track A)
          </button>
        ) : (
          <button type="button" className="secondary" onClick={() => hangUp("ended")}>
            Rozłącz
          </button>
        )}
      </div>

      {status ? (
        <p className="status" role="status" aria-live="polite">
          {status}
        </p>
      ) : null}

      {error ? (
        <div className="error" role="alert">
          <p>{error}</p>
        </div>
      ) : null}

      {lines.length > 0 ? (
        <ol id={logId} className="voice-log" aria-label="Transkrypt głosu" aria-live="polite">
          {lines.map((line) => (
            <li key={line.id} className={`voice-line voice-line-${line.role}`}>
              <span className="visually-hidden">
                {line.role === "user" ? "Ty:" : line.role === "bot" ? "Bot:" : "Status:"}
              </span>
              {line.text}
            </li>
          ))}
        </ol>
      ) : null}

      {live ? (
        <form className="voice-utterance" onSubmit={endSpeech}>
          <label htmlFor={inputId}>Wypowiedź (stub STT: tekst UTF-8)</label>
          <div className="composer-row">
            <input
              id={inputId}
              type="text"
              autoComplete="off"
              value={draft}
              disabled={busy}
              onChange={(e) => setDraft(e.target.value)}
              aria-describedby={logId}
              placeholder="Np. jakie mam saldo?"
            />
            <button type="submit" disabled={busy || !draft.trim()}>
              Koniec wypowiedzi
            </button>
          </div>
        </form>
      ) : null}
    </section>
  );
}
