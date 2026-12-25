import { useEffect, useId, useRef, useState } from "react";
import {
  ApiError,
  askLive,
  type BotProfileSummary,
  createLiveSession,
  csrfToken,
  EMPTY_LIVE_SETTINGS,
  endLive,
  fetchBotProfiles,
  fetchVoiceSettings,
  type LiveSettings,
  postLiveTranscript,
  saveVoiceSettings,
  type VoiceSettings,
} from "./api";
import { NewMessagesButton, useAutoScroll } from "./autoScroll";
import { GroupSelect, useMyGroups } from "./GroupSelect";
import { LiveControls } from "./LiveControls";
import { LivePcmPlayer } from "./live/livePcmPlayer";
import { connectGemini, LiveSession } from "./live/liveSession";
import { isValidPcm16Frame, type StopPcmCapture, startPcmCapture } from "./pcmCapture";
import { TtsPcmPlayer } from "./ttsPcmPlayer";
import { VoiceControls } from "./VoiceControls";
import { parseVoiceInbound, type VoiceInbound, voiceWsUrl } from "./voiceGateway";
import {
  DEFAULT_VOICE_MODE,
  parseVoiceMode,
  VOICE_MODE_LABELS,
  VOICE_MODES,
  type VoiceMode,
} from "./voiceMode";

/** Komunikat po automatycznym rozłączeniu po pożegnaniu (ElevenLabs i Gemini Live). */
const ENDED_BY_BOT = "Rozmowa zakończona.";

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
  invalid_voice_id: "ID głosu ElevenLabs ma zły format.",
  voice_not_found: "Nie ma głosu ElevenLabs o podanym ID.",
  voice_no_access: "Brak dostępu do wybranego głosu ElevenLabs.",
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

const DEFAULT_MAX_CALL_S = 180;
/** Ile po `ready` czekamy na audio powitania, zanim mikrofon ruszy bez niego. */
const GREETING_WAIT_MS = 2_000;
/** Górny limit wyciszenia mikrofonu na czas powitania (np. zawieszony AudioContext). */
const GREETING_MAX_MS = 15_000;
/** Gdy bot ma głos, przerywa mu dopiero tyle mowy (PCM16 16 kHz); trzask i echo nie. */
const BARGE_SPEECH_BYTES = 6_400; // ~200 ms
/** Tyle ciszy kasuje zaczętą próbę przerwania. */
const BARGE_GAP_BYTES = 9_600; // ~300 ms
/** Bufor początku wypowiedzi, dosyłany po uznaniu przerwania. */
const BARGE_PREROLL_BYTES = 19_200; // ~600 ms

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
  /** Przejście do Ustawień → Głos (domyślne ustawienia). */
  onOpenSettings?: () => void;
}

/**
 * VA-01 / D-95 / D-96: mikrofon → PCM 16 kHz po WS; koniec wypowiedzi wykrywa gateway (VAD).
 */
export function VoiceCall({
  onSessionExpired,
  geminiLiveAvailable = false,
  onOpenSettings,
}: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [status, setStatus] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [, setAwaitingBot] = useState(false);
  const [maxCallS, setMaxCallS] = useState(DEFAULT_MAX_CALL_S);
  const [elapsedSec, setElapsedSec] = useState(0);
  const callStartedAt = useRef<number | null>(null);
  const nextId = useRef(1);
  const voiceLogRef = useRef<HTMLOListElement>(null);
  const voiceScroll = useAutoScroll(voiceLogRef, lines);
  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MediaStream | null>(null);
  const stopCaptureRef = useRef<StopPcmCapture | null>(null);
  const ttsPlayerRef = useRef<TtsPcmPlayer | null>(null);
  /** Początek możliwego przerwania, gdy bot ma głos. */
  const bargeRef = useRef({ frames: [] as ArrayBuffer[], size: 0, speech: 0, quiet: 0 });
  const serverErrorRef = useRef<string | null>(null);
  /** true gdy bot mówi (TTS) — mikrofon idzie dalej dopiero po wyraźnej mowie (barge-in). */
  const botSpeakingRef = useRef(false);
  /** Do końca powitania mikrofon nie wysyła: trzask lub echo ucinały je i udawały wypowiedź. */
  const greetingRef = useRef<{ readyAt: number | null; heard: boolean } | null>(null);
  const phaseRef = useRef<Phase>(phase);
  const intentionalClose = useRef(false);
  const liveRef = useRef<LiveSession | null>(null);
  const livePlayerRef = useRef<LivePcmPlayer | null>(null);
  const logId = useId();
  const profileSelectId = useId();
  const voiceModeSelectId = useId();
  const modeHelpId = useId();
  const saveNoteId = useId();
  const callNoteId = useId();
  const [voiceProblem, setVoiceProblem] = useState<string | null>(null);
  const [profiles, setProfiles] = useState<BotProfileSummary[]>([]);
  const [profileId, setProfileId] = useState("");
  const [voiceMode, setVoiceMode] = useState<VoiceMode>(DEFAULT_VOICE_MODE);
  const [profilesError, setProfilesError] = useState<string | null>(null);
  const { groups: myGroups, defaultGroup } = useMyGroups(onSessionExpired);
  const [docGroup, setDocGroup] = useState("");
  const chosenGroup = docGroup || defaultGroup;
  const [savedSettings, setSavedSettings] = useState<VoiceSettings | null>(null);
  const [voiceOverride, setVoiceOverride] = useState("");
  const [rateOverride, setRateOverride] = useState("");
  const [liveOverride, setLiveOverride] = useState<LiveSettings>(EMPTY_LIVE_SETTINGS);
  const [voiceSaving, setVoiceSaving] = useState(false);
  const [voiceSaveMsg, setVoiceSaveMsg] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);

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
        setSavedSettings(settings);
        setLiveOverride(settings?.live ?? EMPTY_LIVE_SETTINGS);
        setVoiceOverride(settings?.elevenlabs_voice_id ?? "");
        setRateOverride(
          settings?.speech_rate === null || settings?.speech_rate === undefined
            ? ""
            : String(settings.speech_rate),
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

  const liveDirty =
    savedSettings !== null &&
    JSON.stringify(liveOverride) !== JSON.stringify(savedSettings.live ?? EMPTY_LIVE_SETTINGS);
  const voiceDirty =
    savedSettings !== null &&
    (liveDirty ||
      voiceOverride !== (savedSettings.elevenlabs_voice_id ?? "") ||
      rateOverride !==
        (savedSettings.speech_rate === null || savedSettings.speech_rate === undefined
          ? ""
          : String(savedSettings.speech_rate)));

  /** Wraca do ustawień zapisanych na koncie; nic nie zapisuje ani nie kasuje. */
  function restoreDefaults() {
    if (!savedSettings) return;
    setVoiceOverride(savedSettings.elevenlabs_voice_id ?? "");
    setRateOverride(
      savedSettings.speech_rate === null || savedSettings.speech_rate === undefined
        ? ""
        : String(savedSettings.speech_rate),
    );
    setLiveOverride(savedSettings.live ?? EMPTY_LIVE_SETTINGS);
    setVoiceProblem(null);
    setVoiceSaveMsg(null);
  }

  /** Głos i tempo tej rozmowy dla bramki: tylko to, co różni się od konta (null = z profilu). */
  function callOverrides() {
    const overrides: Record<string, string | number | null> = {};
    if (!savedSettings) return overrides;
    if (voiceOverride !== (savedSettings.elevenlabs_voice_id ?? "")) {
      overrides.elevenlabs_voice_id = voiceOverride || null;
    }
    if (rateOverride !== String(savedSettings.speech_rate ?? "")) {
      overrides.speech_rate = rateOverride === "" ? null : Number(rateOverride);
    }
    return overrides;
  }

  async function saveVoice() {
    if (!savedSettings) return;
    setVoiceSaving(true);
    setVoiceSaveMsg(null);
    try {
      const saved = await saveVoiceSettings({
        ...savedSettings,
        // Niezweryfikowane ID (np. po przełączeniu na Gemini) nie trafia na konto.
        elevenlabs_voice_id: voiceProblem
          ? savedSettings.elevenlabs_voice_id
          : voiceOverride.trim() || null,
        speech_rate: rateOverride === "" ? null : Number(rateOverride),
        live: liveOverride,
      });
      setSavedSettings(saved);
      setVoiceSaveMsg({ ok: true, text: "Zapisano jako domyślne dla konta." });
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionExpired?.();
        return;
      }
      setVoiceSaveMsg({
        ok: false,
        text: "Zapis ustawień głosu nie powiódł się.",
      });
    } finally {
      setVoiceSaving(false);
    }
  }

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
      ttsPlayerRef.current?.close();
      ttsPlayerRef.current = null;
    };
  }, []);

  function ttsPlayer(): TtsPcmPlayer {
    let player = ttsPlayerRef.current;
    if (!player) {
      player = new TtsPcmPlayer();
      ttsPlayerRef.current = player;
    }
    return player;
  }

  function stopPlayback() {
    ttsPlayerRef.current?.stop();
  }

  function frameHasSpeechEnergy(pcm: ArrayBuffer, threshold = 400): boolean {
    const samples = new Int16Array(pcm);
    if (samples.length === 0) return false;
    let sum = 0;
    for (const sample of samples) sum += sample < 0 ? -sample : sample;
    return sum / samples.length >= threshold;
  }

  function greetingPlaying(): boolean {
    const greeting = greetingRef.current;
    if (!greeting) return false;
    if (greeting.readyAt === null) return true;
    const waited = Date.now() - greeting.readyAt;
    if (waited < GREETING_MAX_MS) {
      if (ttsPlayerRef.current?.isActive) {
        greeting.heard = true;
        return true;
      }
      if (!greeting.heard && waited < GREETING_WAIT_MS) return true;
    }
    greetingRef.current = null;
    return false;
  }

  function resetBarge() {
    bargeRef.current = { frames: [], size: 0, speech: 0, quiet: 0 };
  }

  /** Ramki do wysłania, gdy bot ma głos: nic albo całe przerwanie od jego początku. */
  function bargeFrames(pcm: ArrayBuffer): ArrayBuffer[] {
    const barge = bargeRef.current;
    barge.frames.push(pcm);
    barge.size += pcm.byteLength;
    while (barge.size > BARGE_PREROLL_BYTES) {
      barge.size -= barge.frames.shift()?.byteLength ?? barge.size;
    }
    if (frameHasSpeechEnergy(pcm)) {
      barge.speech += pcm.byteLength;
      barge.quiet = 0;
    } else {
      barge.quiet += pcm.byteLength;
      if (barge.quiet >= BARGE_GAP_BYTES) barge.speech = 0;
    }
    if (barge.speech < BARGE_SPEECH_BYTES) return [];
    const { frames } = barge;
    resetBarge();
    return frames;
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
        if (greetingRef.current) greetingRef.current.readyAt = Date.now();
        break;
      case "transcript":
        setError(null);
        push("user", msg.text);
        setAwaitingBot(true);
        // Od transcript do final/barge_in: nie wysyłaj ciszy (unikaj fałszywego barge-in).
        botSpeakingRef.current = true;
        setStatus("Piszę odpowiedź…");
        break;
      case "filler":
      case "sentence":
        ttsPlayer().beginUtterance();
        push("bot", msg.text);
        setStatus(msg.type === "filler" ? msg.text : "Słucham odpowiedzi…");
        break;
      case "final":
        ttsPlayer().flushPending();
        setAwaitingBot(false);
        botSpeakingRef.current = false;
        if (msg.end_conversation) {
          // Nie ucinaj pożegnania: rozłącz dopiero po dograniu kolejki audio.
          setStatus("Bot kończy rozmowę…");
          void (ttsPlayerRef.current?.drained() ?? Promise.resolve()).then(() => {
            hangUp("ended");
            setStatus(ENDED_BY_BOT);
          });
        } else {
          setStatus("Twoja kolej — możesz mówić.");
        }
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
        // Puste rozpoznanie (szum, echo) to nie awaria: informacja w statusie, nie alert.
        if (msg.code === "empty_utterance") {
          setStatus(text);
          return;
        }
        setError(text);
        if (critical) serverErrorRef.current = text;
        if (critical) {
          setAwaitingBot(false);
          setStatus("");
        }
        break;
      }
    }
  }

  /** D-109: Gemini Live — bez bramki; wiedza wyłącznie przez narzędzie bot-core. */
  async function startGemini(stream: MediaStream) {
    setStatus("Łączę z Gemini Live (dźwięk trafia do Google)…");
    const player = new LivePcmPlayer();
    livePlayerRef.current = player;
    try {
      const info = await createLiveSession(
        profileId || undefined,
        undefined,
        docGroup || undefined,
        liveOverride,
      );
      const session = new LiveSession(
        info,
        {
          connect: connectGemini,
          ask: askLive,
          transcript: postLiveTranscript,
          playAudio: (b64) => player.enqueue(b64),
          stopPlayback: () => player.stop(),
          drainPlayback: () => player.drained(),
          end: endLive,
        },
        {
          onLine: (role, text) => push(role, text),
          onError: () => setError("Połączenie z Gemini Live zostało przerwane."),
          onEnded: (reason) => {
            if (liveRef.current !== session) return;
            hangUp("ended");
            if (reason === "limit") {
              setStatus(`Limit rozmowy (${info.max_call_s} s) — rozmowa zakończona.`);
            } else if (reason === "tool_end") {
              setStatus(ENDED_BY_BOT);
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
    // Przed pierwszym `await`, póki przeglądarka widzi kliknięcie.
    if (voiceMode !== VOICE_MODES.gemini_live) ttsPlayer().unlock();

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
    greetingRef.current = { readyAt: null, heard: false };
    resetBarge();
    const ws = new WebSocket(voiceWsUrl());
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      const start: Record<string, string | number | null> = {
        type: "start",
        csrf_token: csrf,
        voice_mode: voiceMode,
        ...callOverrides(),
      };
      if (profileId) start.profile_id = profileId;
      if (docGroup) start.doc_group = docGroup;
      ws.send(JSON.stringify(start));
    };

    ws.onmessage = (event) => {
      if (typeof event.data !== "string") {
        const buffer = event.data instanceof ArrayBuffer ? event.data : null;
        if (buffer) ttsPlayer().enqueue(buffer);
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
          setStatus((prev) => (prev === ENDED_BY_BOT ? prev : "Rozmowa głosowa zakończona."));
        }
        return;
      }
      if (ev.code === 1000) {
        setPhase("ended");
        setStatus((prev) => (prev === ENDED_BY_BOT ? prev : "Rozmowa głosowa zakończona."));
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
        if (greetingPlaying()) return;
        // Gdy bot ma głos: tylko wyraźna mowa (barge-in). Przy słuchaniu: także cisza (VAD).
        const queued = ttsPlayerRef.current?.isActive ?? false;
        if (!botSpeakingRef.current && !queued) {
          resetBarge();
          socket.send(pcm);
          return;
        }
        const frames = bargeFrames(pcm);
        if (frames.length === 0) return;
        if (queued) stopPlayback();
        // Klient mówi dalej: kolejne ramki (także ciszę) wysyłamy, żeby VAD domknął wypowiedź.
        botSpeakingRef.current = false;
        for (const frame of frames) socket.send(frame);
      });
    } catch {
      hangUp("error");
      setError("Nie udało się uruchomić przechwytywania mikrofonu (AudioWorklet).");
    }
  }

  const busy = phase === "connecting";

  const gemini = voiceMode === VOICE_MODES.gemini_live;
  const saveBlocked = !voiceDirty
    ? "Brak zmian: głos jest taki jak domyślny dla konta."
    : gemini
      ? null
      : voiceProblem;
  const callBlocked = profilesError
    ? "Nie można zadzwonić bez profilu bota."
    : !profileId
      ? "Czekam na listę profili bota…"
      : gemini
        ? null
        : voiceProblem;

  const showTimer = phase === "live" || phase === "connecting";
  const clockLabel = formatCallClock(elapsedSec, maxCallS);

  return (
    <section className="voice-call" aria-label="Rozmowa głosowa">
      <h2 className="visually-hidden">Rozmowa głosowa</h2>
      {showTimer ? (
        <div className="voice-call-meta">
          <p className="voice-mode-indicator" data-voice-mode={voiceMode}>
            Tryb: {VOICE_MODE_LABELS[voiceMode]}
          </p>
          <p
            className="voice-call-timer"
            role="timer"
            aria-live="polite"
            aria-label={`Pozostały czas rozmowy ${clockLabel}`}
          >
            {clockLabel}
          </p>
        </div>
      ) : null}
      {(phase === "idle" || phase === "ended" || phase === "error" || phase === "mic_denied") && (
        <div className="voice-call-setup">
          <p className="hint">Wybory na tym ekranie dotyczą tej rozmowy.</p>
          <fieldset className="voice-group">
            <legend>Rozmowa</legend>
            <div className="field-grid">
              <div className="field">
                <label htmlFor={voiceModeSelectId}>Tryb głosu</label>
                <select
                  id={voiceModeSelectId}
                  value={voiceMode}
                  disabled={busy}
                  aria-describedby={modeHelpId}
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
                <p id={modeHelpId} className="hint">
                  Domyślny tryb i profil ustawisz w Ustawieniach → Głos.
                </p>
              </div>
              {myGroups && myGroups.length > 0 ? (
                <GroupSelect
                  groups={myGroups}
                  value={chosenGroup}
                  disabled={busy}
                  onChange={setDocGroup}
                  className="field"
                />
              ) : null}
              {profiles.length > 0 ? (
                <div className="field">
                  <label htmlFor={profileSelectId}>Profil bota</label>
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
            </div>
          </fieldset>
          {savedSettings ? (
            <fieldset className="voice-group">
              <legend>Głos</legend>
              {gemini ? (
                <LiveControls
                  value={liveOverride}
                  disabled={busy || voiceSaving}
                  onChange={(next) => {
                    setLiveOverride(next);
                    setVoiceSaveMsg(null);
                  }}
                />
              ) : (
                <VoiceControls
                  voice={voiceOverride}
                  rate={rateOverride}
                  profile={profiles.find((p) => p.id === profileId)}
                  disabled={busy || voiceSaving}
                  onProblem={setVoiceProblem}
                  onChange={(next) => {
                    setVoiceOverride(next.voice);
                    setRateOverride(next.rate);
                    setVoiceSaveMsg(null);
                  }}
                />
              )}
              <div className="voice-defaults">
                <div className="voice-defaults-actions">
                  <button
                    type="button"
                    className="secondary"
                    disabled={Boolean(saveBlocked) || voiceSaving}
                    aria-busy={voiceSaving || undefined}
                    aria-describedby={saveNoteId}
                    onClick={() => void saveVoice()}
                  >
                    {voiceSaving ? "Zapisywanie…" : "Zapisz jako domyślne dla konta"}
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    disabled={!voiceDirty || voiceSaving}
                    aria-describedby={saveNoteId}
                    onClick={restoreDefaults}
                  >
                    Przywróć domyślne
                  </button>
                  {onOpenSettings ? (
                    <button type="button" className="link-button" onClick={onOpenSettings}>
                      Otwórz ustawienia konta
                    </button>
                  ) : null}
                </div>
                <p id={saveNoteId} className="hint">
                  {saveBlocked ??
                    "Niezapisane zmiany obowiązują tylko w tej rozmowie. Zapis obejmuje głos, nie tryb, grupę ani profil."}
                </p>
                {voiceSaveMsg ? (
                  <p
                    className={voiceSaveMsg.ok ? "status" : "error"}
                    role={voiceSaveMsg.ok ? "status" : "alert"}
                  >
                    {voiceSaveMsg.text}
                  </p>
                ) : null}
              </div>
            </fieldset>
          ) : null}
        </div>
      )}
      {profilesError ? (
        <p className="error" role="alert">
          {profilesError}
        </p>
      ) : null}
      <div className="voice-call-controls">
        {phase === "idle" || phase === "ended" || phase === "error" || phase === "mic_denied" ? (
          <>
            <button
              type="button"
              className="voice-call-primary"
              disabled={Boolean(callBlocked)}
              aria-describedby={callBlocked ? callNoteId : undefined}
              onClick={() => void startCall()}
            >
              Zadzwoń
            </button>
            {callBlocked ? (
              <p id={callNoteId} className="hint">
                {callBlocked}
              </p>
            ) : null}
          </>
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
        <div className="log-wrap">
          <ol
            id={logId}
            ref={voiceLogRef}
            onScroll={voiceScroll.onScroll}
            className="voice-log"
            aria-label="Transkrypt głosu"
            aria-live="polite"
            aria-relevant="additions"
          >
            {lines.map((line) => (
              <li key={line.id} className={`voice-line voice-line-${line.role}`}>
                <span className="visually-hidden">
                  {line.role === "user" ? "Ty:" : line.role === "bot" ? "Bot:" : "Status:"}
                </span>
                {line.text}
              </li>
            ))}
          </ol>
          {voiceScroll.unseen ? <NewMessagesButton onClick={voiceScroll.jumpToLatest} /> : null}
        </div>
      ) : null}
    </section>
  );
}
