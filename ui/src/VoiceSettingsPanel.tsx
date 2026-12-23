import { useEffect, useId, useState } from "react";
import {
  ApiError,
  type BotProfileSummary,
  EMPTY_LIVE_SETTINGS,
  fetchBotProfiles,
  fetchVoiceSettings,
  type LiveSettings,
  resetVoiceSettings,
  saveVoiceSettings,
} from "./api";
import { LiveControls } from "./LiveControls";
import { VoiceControls } from "./VoiceControls";
import {
  DEFAULT_VOICE_MODE,
  parseVoiceMode,
  VOICE_MODE_DESCRIPTIONS,
  VOICE_MODE_LABELS,
  VOICE_MODES,
  type VoiceMode,
} from "./voiceMode";

interface Props {
  onSessionExpired?: () => void;
}

/**
 * F3/F5: Ustawienia → głos / tempo / profil, używane przy „Zadzwoń”.
 * Kontrakt: GET/PUT/DELETE `/v1/me/voice-settings` (null = dziedzicz z profilu).
 */
export function VoiceSettingsPanel({ onSessionExpired }: Props) {
  const profileId = useId();
  const modeName = useId();
  const [profiles, setProfiles] = useState<BotProfileSummary[]>([]);
  const [profile, setProfile] = useState("");
  const [defaultProfileId, setDefaultProfileId] = useState("");
  const [voice, setVoice] = useState("");
  const [rate, setRate] = useState("");
  const [mode, setMode] = useState<VoiceMode>(DEFAULT_VOICE_MODE);
  const [live, setLive] = useState<LiveSettings>(EMPTY_LIVE_SETTINGS);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [busyKind, setBusyKind] = useState<"save" | "reset" | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [voiceProblem, setVoiceProblem] = useState<string | null>(null);
  const problemId = useId();

  useEffect(() => {
    const ac = new AbortController();
    void (async () => {
      try {
        const catalog = await fetchBotProfiles(ac.signal);
        if (ac.signal.aborted) return;
        setProfiles(catalog.profiles ?? []);
        setDefaultProfileId(catalog.default_profile_id ?? "");
        try {
          const settings = await fetchVoiceSettings(ac.signal);
          if (ac.signal.aborted) return;
          setProfile(settings.profile_id ?? "");
          setVoice(settings.elevenlabs_voice_id ?? "");
          setMode(parseVoiceMode(settings.voice_mode));
          setLive(settings.live ?? EMPTY_LIVE_SETTINGS);
          setRate(
            settings.speech_rate === null || settings.speech_rate === undefined
              ? ""
              : String(settings.speech_rate),
          );
          setLoadError(null);
        } catch (settingsFailure) {
          if (ac.signal.aborted) return;
          if (settingsFailure instanceof ApiError && settingsFailure.status === 401) {
            onSessionExpired?.();
            return;
          }
          setLoadError("Nie udało się wczytać ustawień głosu.");
        }
      } catch (failure) {
        if (ac.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onSessionExpired?.();
          return;
        }
        setLoadError("Nie udało się wczytać ustawień głosu.");
      } finally {
        if (!ac.signal.aborted) setLoading(false);
      }
    })();
    return () => ac.abort();
  }, [onSessionExpired]);

  function bodyFromForm() {
    const n = rate.trim() === "" ? null : Number(rate);
    if (n !== null && !Number.isFinite(n)) return null;
    return {
      profile_id: profile.trim() || null,
      elevenlabs_voice_id: voice.trim() || null,
      speech_rate: n,
      voice_mode: mode,
      live,
    };
  }

  async function save() {
    setSaveError(null);
    setStatus(null);
    const body = bodyFromForm();
    if (!body) {
      setSaveError("Tempo mowy musi być liczbą.");
      return;
    }
    setBusy(true);
    setBusyKind("save");
    try {
      const data = await saveVoiceSettings(body);
      setProfile(data.profile_id ?? "");
      setVoice(data.elevenlabs_voice_id ?? "");
      setMode(parseVoiceMode(data.voice_mode));
      setLive(data.live ?? EMPTY_LIVE_SETTINGS);
      setRate(
        data.speech_rate === null || data.speech_rate === undefined ? "" : String(data.speech_rate),
      );
      setStatus("Ustawienia głosu zapisane.");
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionExpired?.();
        return;
      }
      setSaveError("Zapis ustawień głosu nie powiódł się.");
    } finally {
      setBusy(false);
      setBusyKind(null);
    }
  }

  async function reset() {
    setSaveError(null);
    setStatus(null);
    setBusy(true);
    setBusyKind("reset");
    try {
      await resetVoiceSettings();
      setProfile("");
      setVoice("");
      setRate("");
      setVoiceProblem(null);
      setMode(DEFAULT_VOICE_MODE);
      setLive(EMPTY_LIVE_SETTINGS);
      setStatus("Przywrócono domyślne ustawienia głosu.");
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionExpired?.();
        return;
      }
      setSaveError("Reset ustawień głosu nie powiódł się.");
    } finally {
      setBusy(false);
      setBusyKind(null);
    }
  }

  if (loading) {
    return (
      <section className="prompt-settings" aria-busy="true">
        <h3>Głos</h3>
        <p className="hint">Wczytywanie…</p>
      </section>
    );
  }

  if (loadError) {
    return (
      <section className="prompt-settings">
        <h3>Głos</h3>
        <p className="error" role="alert">
          {loadError}
        </p>
      </section>
    );
  }

  return (
    <section className="prompt-settings">
      <h3>Głos</h3>
      <p className="hint">
        Te ustawienia są używane domyślnie przy „Zadzwoń”. Pola zostawione puste dziedziczą wartości
        z profilu bota.
      </p>
      <fieldset className="voice-mode" disabled={busy}>
        <legend>Tryb rozmowy</legend>
        {(Object.values(VOICE_MODES) as VoiceMode[]).map((m) => (
          <label key={m} className="mode-option" data-checked={mode === m || undefined}>
            <input
              type="radio"
              name={modeName}
              value={m}
              checked={mode === m}
              onChange={() => {
                setMode(m);
                setStatus(null);
              }}
            />
            <span className="mode-option-text">
              <strong>{VOICE_MODE_LABELS[m]}</strong>
              <span className="hint">{VOICE_MODE_DESCRIPTIONS[m]}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <div className="field">
        <label htmlFor={profileId}>Profil bota</label>
        <select
          id={profileId}
          value={profile}
          disabled={busy}
          onChange={(e) => {
            setProfile(e.target.value);
            setStatus(null);
          }}
        >
          <option value="">Domyślny z katalogu</option>
          {profiles.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>
      <fieldset className="voice-group" disabled={busy}>
        <legend>{mode === "gemini_live" ? "Głos Gemini Live" : "Głos ElevenLabs"}</legend>
        {mode === "gemini_live" ? (
          <LiveControls
            value={live}
            disabled={busy}
            onChange={(next) => {
              setLive(next);
              setStatus(null);
              if (saveError) setSaveError(null);
            }}
          />
        ) : (
          <VoiceControls
            voice={voice}
            rate={rate}
            profile={profiles.find((p) => p.id === (profile || defaultProfileId))}
            disabled={busy}
            onProblem={setVoiceProblem}
            onChange={(next) => {
              setVoice(next.voice);
              setRate(next.rate);
              setStatus(null);
              if (saveError) setSaveError(null);
            }}
          />
        )}
      </fieldset>
      {voiceProblem ? (
        <p id={problemId} className="hint" role="status">
          Zapis zablokowany (ID głosu ElevenLabs): {voiceProblem}
        </p>
      ) : null}
      {saveError ? (
        <p className="error" role="alert">
          {saveError}
        </p>
      ) : null}
      {status ? (
        <p className="status" role="status">
          {status}
        </p>
      ) : null}
      <div className="composer-row">
        <button
          type="button"
          disabled={busy || Boolean(voiceProblem)}
          aria-describedby={voiceProblem ? problemId : undefined}
          aria-busy={busyKind === "save" || undefined}
          onClick={() => void save()}
        >
          {busyKind === "save" ? "Zapisywanie…" : "Zapisz głos"}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy}
          aria-busy={busyKind === "reset" || undefined}
          onClick={() => void reset()}
        >
          {busyKind === "reset" ? "Przywracanie…" : "Przywróć domyślne"}
        </button>
      </div>
    </section>
  );
}
