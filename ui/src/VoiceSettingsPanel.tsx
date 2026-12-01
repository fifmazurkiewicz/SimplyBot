import { useEffect, useId, useState } from "react";
import {
  ApiError,
  type BotProfileSummary,
  fetchBotProfiles,
  fetchVoiceSettings,
  resetVoiceSettings,
  saveVoiceSettings,
} from "./api";

interface Props {
  onSessionExpired?: () => void;
}

/**
 * F3: Ustawienia → głos / tempo / profil, używane przy „Zadzwoń (Track A)”.
 * Kontrakt: GET/PUT/DELETE `/v1/me/voice-settings` (null = dziedzicz z profilu).
 */
export function VoiceSettingsPanel({ onSessionExpired }: Props) {
  const profileId = useId();
  const voiceId = useId();
  const rateId = useId();
  const [profiles, setProfiles] = useState<BotProfileSummary[]>([]);
  const [profile, setProfile] = useState("");
  const [voice, setVoice] = useState("");
  const [rate, setRate] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [ok, setOk] = useState(false);

  useEffect(() => {
    const ac = new AbortController();
    void (async () => {
      try {
        const catalog = await fetchBotProfiles(ac.signal);
        if (ac.signal.aborted) return;
        setProfiles(catalog.profiles ?? []);
        try {
          const settings = await fetchVoiceSettings(ac.signal);
          if (ac.signal.aborted) return;
          setProfile(settings.profile_id ?? "");
          setVoice(settings.elevenlabs_voice_id ?? "");
          setRate(
            settings.speech_rate === null || settings.speech_rate === undefined
              ? ""
              : String(settings.speech_rate),
          );
        } catch (settingsFailure) {
          if (ac.signal.aborted) return;
          if (settingsFailure instanceof ApiError && settingsFailure.status === 401) {
            onSessionExpired?.();
            return;
          }
          // 404: backend F3 jeszcze nie wdrożony — pusty formularz, zapis wymaga API.
          setProfile("");
          setVoice("");
          setRate("");
        }
        setLoadError(null);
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
    const trimmedVoice = voice.trim();
    const trimmedRate = rate.trim();
    let speech_rate: number | null = null;
    if (trimmedRate !== "") {
      const n = Number(trimmedRate);
      speech_rate = Number.isFinite(n) ? n : null;
    }
    return {
      profile_id: profile.trim() || null,
      elevenlabs_voice_id: trimmedVoice || null,
      speech_rate,
    };
  }

  async function save() {
    setSaveError(null);
    setOk(false);
    setBusy(true);
    try {
      const data = await saveVoiceSettings(bodyFromForm());
      setProfile(data.profile_id ?? "");
      setVoice(data.elevenlabs_voice_id ?? "");
      setRate(
        data.speech_rate === null || data.speech_rate === undefined ? "" : String(data.speech_rate),
      );
      setOk(true);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionExpired?.();
        return;
      }
      setSaveError("Zapis ustawień głosu nie powiódł się.");
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    setSaveError(null);
    setOk(false);
    setBusy(true);
    try {
      await resetVoiceSettings();
      setProfile("");
      setVoice("");
      setRate("");
      setOk(true);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionExpired?.();
        return;
      }
      setSaveError("Reset ustawień głosu nie powiódł się.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <section className="prompt-settings" aria-busy="true">
        <h3>Głos (Track A)</h3>
        <p className="hint">Wczytywanie…</p>
      </section>
    );
  }

  if (loadError) {
    return (
      <section className="prompt-settings">
        <h3>Głos (Track A)</h3>
        <p className="error" role="alert">
          {loadError}
        </p>
      </section>
    );
  }

  return (
    <section className="prompt-settings">
      <h3>Głos (Track A)</h3>
      <p className="hint">
        Profil, ID głosu ElevenLabs i tempo używane przy „Zadzwoń”. Puste pola dziedziczą z profilu
        bota.
      </p>
      <label htmlFor={profileId}>Profil bota</label>
      <select
        id={profileId}
        value={profile}
        disabled={busy}
        onChange={(e) => {
          setProfile(e.target.value);
          setOk(false);
        }}
      >
        <option value="">Domyślny z katalogu</option>
        {profiles.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
      <label htmlFor={voiceId}>ElevenLabs voice ID</label>
      <input
        id={voiceId}
        type="text"
        value={voice}
        disabled={busy}
        autoComplete="off"
        placeholder="z profilu"
        onChange={(e) => {
          setVoice(e.target.value);
          setOk(false);
        }}
      />
      <label htmlFor={rateId}>Tempo mowy</label>
      <input
        id={rateId}
        type="number"
        min={0.5}
        max={2}
        step={0.01}
        value={rate}
        disabled={busy}
        placeholder="z profilu"
        onChange={(e) => {
          setRate(e.target.value);
          setOk(false);
        }}
      />
      {saveError ? (
        <p className="error" role="alert">
          {saveError}
        </p>
      ) : null}
      {ok ? (
        <p className="status" role="status">
          Ustawienia głosu zapisane.
        </p>
      ) : null}
      <div className="composer-row">
        <button type="button" disabled={busy} onClick={() => void save()}>
          {busy ? "Zapisywanie…" : "Zapisz głos"}
        </button>
        <button type="button" className="secondary" disabled={busy} onClick={() => void reset()}>
          Przywróć domyślne
        </button>
      </div>
    </section>
  );
}
