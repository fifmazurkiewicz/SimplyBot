import { useEffect, useId, useRef, useState } from "react";
import {
  ApiError,
  askLive,
  type BotProfileSummary,
  createLiveSession,
  csrfToken,
  fetchBotProfiles,
  fetchVoiceSettings,
  postLiveTranscript,
} from "./api";
import { LivePcmPlayer } from "./live/livePcmPlayer";
import { connectGemini, LiveSession } from "./live/liveSession";
import { isValidPcm16Frame, type StopPcmCapture, startPcmCapture } from "./pcmCapture";
import { parseVoiceInbound, type VoiceInbound, voiceWsUrl } from "./voiceGateway";
import {
  DEFAULT_VOICE_MODE,
  parseVoiceMode,
  VOICE_MODE_LABELS,
  VOICE_MODES,
  type VoiceMode,
} from "./voiceMode";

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
  stt_too_long: "Wypowiedź jest zbyt długa dla rozpoznawania mowy (limit 30 s).",
  pcm_odd_bytes: "Nieprawidłowy format audio — oczekiwano PCM 16-bit (parzysta liczba bajtów).",
  stt_closed_early: "Połączenie rozpoznawania mowy zakończyło się przed końcem wypowiedzi.",
  stt_bad_event: "Nieoczekiwana odpowiedź od usługi rozpoznawania mowy.",
  tts_empty: "Synteza mowy zwróciła pustą odpowiedź.",
  tts_too_large: "Odpowiedź audio jest zbyt duża.",
};

function speechErrorMessage(code: string): string {
  if (ERRORS[code]) return ERRORS[code];
  if (code.startsWith("tts_http:")) return "Synteza mowy została odrzucona przez dostawcę.";
  if (code.startsWith("stt_event:")) return "Usługa rozpoznawania mowy zgłosiła błąd.";
  if (code.startsWith("stt_") || code.startsWith("tts_")) {
    return "Usługa mowy jest chwilowo niedostępna — spróbuj ponownie.";
  }
  return `Błąd bramki głosowej (${code}).`;
}

/** TTS ElevenLabs: PCM 24 kHz mono s16le (`docs/voice-gateway.md`). */
const TTS_SAMPLE_RATE = 24_000;
const DEFAULT_MAX_CALL_S = 60;

function formatCallClock(elapsedSec: number, maxCallS: number): string {
  const remaining = Math.max(0, Math.ceil(maxCallS - elapsedSec));
  const m = Math.floor(remaining / 60);
  const s = remaining % 60;
  return `${m}:${s.toString().padStart(2, "0")}`;
}

interface Props {
  onSessionExpired?: () => void;
  /**
   * Gdy true, opcja Gemini Live jest wybieralna (D-109). App ustawia true;
   * brak GEMINI_API_KEY na serwerze kończy się czytelnym błędem przy starcie.
   */
  geminiLiveAvailable?: boolean;
}

/**
 * VA-01 / D-95 / D-96: mikrofon → PCM 16 kHz po WS; koniec wypowiedzi wykrywa gateway (VAD).
 */
export function VoiceCall({ onSessionExpired, geminiLiveAvailable = false }: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [status, setStatus] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [, setAwaitingBot] = useState(false);
  const [maxCallS, setMaxCallS] = useState(DEFAULT_MAX_CALL_S);
  const [elapsedSec, setElapsedSec] = useState(0);
  const callStartedAt = useRef<number | null>(null);
  const nextId = useRef(1);
  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MediaStream | null>(null);
  const stopCaptureRef = useRef<StopPcmCapture | null>(null);
  const playbackCtxRef = useRef<AudioContext | null>(null);
  const playbackTimeRef = useRef(0);
  /** true gdy bot mówi (TTS) — wtedy wysyłamy tylko energiczne ramki (barge-in), nie ciszę. */
  const serverErrorRef = useRef<string | null>(null);
  const botSpeakingRef = useRef(false);
  const phaseRef = useRef<Phase>(phase);
  const intentionalClose = useRef(false);
  const liveRef = useRef<LiveSession | null>(null);
  const livePlayerRef = useRef<LivePcmPlayer | null>(null);
  const logId = useId();
  const profileSelectId = useId();
  const voiceModeSelectId = useId();
  const [profiles, setProfiles] = useState<BotProfileSummary[]>([]);
  const [profileId, setProfileId] = useState("");
  const [voiceMode, setVoiceMode] = useState<VoiceMode>(DEFAULT_VOICE_MODE);
  const [profilesError, setProfilesError] = useState<string | null>(null);

  useEffect(() => {
    phaseRef.current = phase;
  }, [phase]);

  useEffect(() => {
    if (phase !== "live" || callStartedAt.current == null) return;
    const tick = () => {
      const started = callStartedAt.current;
      if (started == null) return;
      setElapsedSec((Date.now() - started) / 1000);
    };
    tick();
    const id = window.setInterval(tick, 250);
    return () => window.clearInterval(id);
  }, [phase]);

  useEffect(() => {
    const ac = new AbortController();
    void (async () => {
      try {
        const [catalog, settings] = await Promise.all([
          fetchBotProfiles(ac.signal),
          fetchVoiceSettings(ac.signal).catch((failure) => {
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
        const preferredMode = parseVoiceMode(settings?.voice_mode);
        setVoiceMode(
          preferredMode === VOICE_MODES.gemini_live && !geminiLiveAvailable
            ? DEFAULT_VOICE_MODE
            : preferredMode,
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
  }, [onSessionExpired, geminiLiveAvailable]);

  function push(role: Line["role"], text: string) {
    const id = nextId.current++;
    setLines((prev) => [...prev, { id, role, text }]);
  }

  function stopMic() {
    stopCaptureRef.current?.();
    stopCaptureRef.current = null;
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

  function closeLive() {
    const session = liveRef.current;
    liveRef.current = null; // przed stop(): onEnded nie wywoła hangUp drugi raz
    session?.stop();
    livePlayerRef.current?.close();
    livePlayerRef.current = null;
  }

  function hangUp(next: Phase = "ended") {
    closeLive();
    closeSocket();
    stopMic();
    stopPlayback();
    setAwaitingBot(false);
    callStartedAt.current = null;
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
      liveRef.current?.stop();
      liveRef.current = null;
      livePlayerRef.current?.close();
      livePlayerRef.current = null;
      stopCaptureRef.current?.();
      stopCaptureRef.current = null;
      for (const track of micRef.current?.getTracks() ?? []) track.stop();
      micRef.current = null;
      const ctx = playbackCtxRef.current;
      playbackCtxRef.current = null;
      if (ctx) void ctx.close();
    };
  }, []);

  function stopPlayback() {
    const ctx = playbackCtxRef.current;
    playbackCtxRef.current = null;
    playbackTimeRef.current = 0;
    if (ctx) void ctx.close();
  }

  async function playPcm24(buffer: ArrayBuffer) {
    // Stub TTS bywa UTF-8 — nieparzyste / tekstowe ramki pomijamy przy odtwarzaniu.
    if (!isValidPcm16Frame(buffer)) return;
    try {
      let ctx = playbackCtxRef.current;
      if (!ctx || ctx.state === "closed") {
        ctx = new AudioContext({ sampleRate: TTS_SAMPLE_RATE });
        playbackCtxRef.current = ctx;
        playbackTimeRef.current = 0;
      }
      if (ctx.state === "suspended") await ctx.resume();
      const samples = new Int16Array(buffer);
      const audio = ctx.createBuffer(1, samples.length, TTS_SAMPLE_RATE);
      const channel = audio.getChannelData(0);
      for (let i = 0; i < samples.length; i++) channel[i] = samples[i] / 0x8000;
      const source = ctx.createBufferSource();
      source.buffer = audio;
      source.connect(ctx.destination);
      const startAt = Math.max(ctx.currentTime, playbackTimeRef.current);
      source.start(startAt);
      playbackTimeRef.current = startAt + audio.duration;
    } catch {
      // stub / nieobsługiwany codec — tekst i tak jest w logu
    }
  }

  function frameHasSpeechEnergy(pcm: ArrayBuffer, threshold = 400): boolean {
    const samples = new Int16Array(pcm);
    if (samples.length === 0) return false;
    let sum = 0;
    for (const sample of samples) sum += sample < 0 ? -sample : sample;
    return sum / samples.length >= threshold;
  }

  function onInbound(msg: VoiceInbound) {
    switch (msg.type) {
      case "ready":
        setMaxCallS(msg.max_call_s);
        callStartedAt.current = Date.now();
        setElapsedSec(0);
        setPhase("live");
        setStatus("Połączono — mów swobodnie; koniec wypowiedzi wykryje bramka.");
        push("status", `Rozmowa głosowa ${msg.conversation_id}`);
        botSpeakingRef.current = false;
        break;
      case "transcript":
        push("user", msg.text);
        setAwaitingBot(true);
        // Od transcript do final/barge_in: nie wysyłaj ciszy (unikaj fałszywego barge-in).
        botSpeakingRef.current = true;
        setStatus("Piszę odpowiedź…");
        break;
      case "filler":
      case "sentence":
        push("bot", msg.text);
        setStatus(msg.type === "filler" ? msg.text : "Słucham odpowiedzi…");
        break;
      case "final":
        setAwaitingBot(false);
        botSpeakingRef.current = false;
        setStatus(msg.end_conversation ? "Bot zakończył rozmowę." : "Twoja kolej — możesz mówić.");
        if (msg.end_conversation) hangUp("ended");
        break;
      case "barge_in":
        stopPlayback();
        setAwaitingBot(false);
        botSpeakingRef.current = false;
        setStatus("Przerwano odpowiedź bota — możesz mówić dalej.");
        break;
      case "error": {
        const critical = !["empty_utterance", "unknown_message"].includes(msg.code);
        const text = speechErrorMessage(msg.code);
        if (msg.code === "unauthenticated") {
          hangUp("error");
          setError(text);
          onSessionExpired?.();
          return;
        }
        setError(text);
        if (critical) serverErrorRef.current = text;
        if (critical && msg.code !== "empty_utterance") {
          setAwaitingBot(false);
          setStatus("");
        }
        break;
      }
    }
  }

  /** D-109: Gemini Live — bez bramki; wiedza wyłącznie przez narzędzie bot-core. */
  async function startGemini(stream: MediaStream) {
    setStatus("Łączę z Gemini Live…");
    const player = new LivePcmPlayer();
    livePlayerRef.current = player;
    try {
      const info = await createLiveSession(profileId || undefined);
      const session = new LiveSession(
        info,
        {
          connect: connectGemini,
          ask: askLive,
          transcript: postLiveTranscript,
          playAudio: (b64) => player.enqueue(b64),
          stopPlayback: () => player.stop(),
        },
        {
          onLine: (role, text) => push(role, text),
          onError: () => setError("Połączenie z Gemini Live zostało przerwane."),
          onEnded: (reason) => {
            if (liveRef.current !== session) return;
            hangUp("ended");
            if (reason === "limit") {
              setStatus(`Limit rozmowy (${info.max_call_s} s) — rozmowa zakończona.`);
            }
          },
        },
      );
      liveRef.current = session;
      await session.start();
      stopCaptureRef.current = await startPcmCapture(stream, (pcm) => session.sendAudio(pcm));
      setMaxCallS(info.max_call_s);
      callStartedAt.current = Date.now();
      setElapsedSec(0);
      setPhase("live");
      setStatus("Połączono z Gemini Live — mów swobodnie.");
      push("status", `Rozmowa głosowa ${info.conversation_id}`);
    } catch (failure) {
      hangUp("error");
      if (failure instanceof ApiError && failure.status === 401) {
        setError(ERRORS.unauthenticated);
        onSessionExpired?.();
      } else if (failure instanceof ApiError && failure.status === 503) {
        setError("Gemini Live nie jest skonfigurowany na serwerze (brak GEMINI_API_KEY).");
      } else if (failure instanceof ApiError && failure.status === 429) {
        setError("Za dużo rozmów w krótkim czasie. Spróbuj za chwilę.");
      } else {
        setError("Nie udało się uruchomić Gemini Live.");
      }
    }
  }

  async function startCall() {
    if (phase === "connecting" || phase === "live") return;
    setError(null);
    serverErrorRef.current = null;
    setLines([]);
    setPhase("connecting");
    setStatus("Proszę o dostęp do mikrofonu…");

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
    } catch (failure) {
      const name = failure instanceof DOMException ? failure.name : "";
      const denied = name === "NotAllowedError" || name === "SecurityError";
      setPhase(denied ? "mic_denied" : "error");
      setStatus("");
      if (denied) setError("Brak zgody na mikrofon. Zezwól w przeglądarce i spróbuj ponownie.");
      else if (name === "NotFoundError") setError("Podłącz mikrofon i spróbuj ponownie.");
      else setError("Nie można otworzyć mikrofonu. Sprawdź urządzenie i ustawienia przeglądarki.");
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

    if (voiceMode === VOICE_MODES.gemini_live) {
      await startGemini(stream);
      return;
    }

    setStatus("Łączę z bramką głosową…");
    const ws = new WebSocket(voiceWsUrl());
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      const start: Record<string, string> = {
        type: "start",
        csrf_token: csrf,
        voice_mode: voiceMode,
      };
      if (profileId) start.profile_id = profileId;
      ws.send(JSON.stringify(start));
    };

    ws.onmessage = (event) => {
      if (typeof event.data !== "string") {
        const buffer = event.data instanceof ArrayBuffer ? event.data : null;
        if (buffer) void playPcm24(buffer);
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
        setError(serverErrorRef.current ?? "Bramka odrzuciła połączenie (sesja lub origin).");
        return;
      }
      // Bramka najpierw wysyła `error` z przyczyną, potem zamyka: nie zasłaniamy jej ogólnym tekstem.
      if (ev.code === 1011) {
        setPhase("error");
        setError(serverErrorRef.current ?? ERRORS.bot_core_unavailable);
        return;
      }
      if (phaseRef.current !== "error") {
        setPhase("error");
        setError(serverErrorRef.current ?? "Połączenie głosowe zostało przerwane.");
      }
    };

    try {
      stopCaptureRef.current = await startPcmCapture(stream, (pcm) => {
        const socket = wsRef.current;
        if (!socket || socket.readyState !== WebSocket.OPEN) return;
        if (!isValidPcm16Frame(pcm)) return;
        // Przy TTS: tylko mowa (barge-in). Przy słuchaniu: także cisza (VAD).
        const playback = playbackCtxRef.current;
        const queued = playback && playback.currentTime < playbackTimeRef.current;
        if (botSpeakingRef.current || queued) {
          if (frameHasSpeechEnergy(pcm)) {
            if (queued) stopPlayback();
          } else if (botSpeakingRef.current) return;
        }
        socket.send(pcm);
      });
    } catch {
      hangUp("error");
      setError("Nie udało się uruchomić przechwytywania mikrofonu (AudioWorklet).");
    }
  }

  const busy = phase === "connecting";

  const showTimer = phase === "live" || phase === "connecting";
  const clockLabel = formatCallClock(elapsedSec, maxCallS);

  return (
    <section className="voice-call" aria-label="Rozmowa głosowa">
      <div className="voice-call-heading">
        <h2>Rozmowa głosowa</h2>
        <div className="voice-call-meta">
          {(phase === "live" || phase === "connecting") && (
            <p className="voice-mode-indicator" data-voice-mode={voiceMode}>
              Tryb: {VOICE_MODE_LABELS[voiceMode]}
            </p>
          )}
          {showTimer ? (
            <p
              className="voice-call-timer"
              role="timer"
              aria-live="polite"
              aria-label={`Pozostały czas rozmowy ${clockLabel}`}
            >
              {clockLabel}
            </p>
          ) : null}
        </div>
      </div>
      {(phase === "idle" || phase === "ended" || phase === "error" || phase === "mic_denied") && (
        <div className="voice-call-setup">
          <div className="voice-profile-picker">
            <label htmlFor={voiceModeSelectId}>Tryb głosu (ta rozmowa)</label>
            <select
              id={voiceModeSelectId}
              value={voiceMode}
              disabled={busy}
              onChange={(e) => setVoiceMode(parseVoiceMode(e.target.value))}
            >
              <option value={VOICE_MODES.chained_elevenlabs}>
                {VOICE_MODE_LABELS.chained_elevenlabs}
              </option>
              <option value={VOICE_MODES.gemini_live} disabled={!geminiLiveAvailable}>
                {geminiLiveAvailable
                  ? VOICE_MODE_LABELS.gemini_live
                  : `${VOICE_MODE_LABELS.gemini_live} (wkrótce)`}
              </option>
            </select>
          </div>
          {profiles.length > 0 ? (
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
            </div>
          ) : null}
          <p className="hint">
            Domyślny tryb i profil ustawisz w Ustawieniach → Głos; tu wybierasz je na tę rozmowę.
          </p>
        </div>
      )}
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
            Zadzwoń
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
    </section>
  );
}
