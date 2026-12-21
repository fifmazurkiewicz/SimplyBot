import { useEffect, useId, useRef, useState } from "react";
import { type BotProfileSummary, fetchVoices, type VoiceOption } from "./api";

export const RATE_MIN = 0.5;
export const RATE_MAX = 2;

interface Props {
  /** Wybrany głos; "" = z profilu. */
  voice: string;
  /** Tempo jako tekst; "" = z profilu. */
  rate: string;
  /** Profil, z którego dziedziczą puste wartości. */
  profile?: BotProfileSummary;
  disabled?: boolean;
  onChange: (next: { voice: string; rate: string }) => void;
}

/** Wybór głosu z listą i odsłuchem, suwak tempa, „Przywróć z profilu”. */
export function VoiceControls({ voice, rate, profile, disabled, onChange }: Props) {
  const voiceId = useId();
  const manualVoiceId = useId();
  const rateId = useId();
  const [options, setOptions] = useState<VoiceOption[]>([]);
  const [source, setSource] = useState<"elevenlabs" | "profiles" | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [previewError, setPreviewError] = useState(false);
  const audio = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    const ac = new AbortController();
    void (async () => {
      try {
        const data = await fetchVoices(ac.signal);
        if (ac.signal.aborted) return;
        setOptions(Array.isArray(data.voices) ? data.voices : []);
        setSource(data.source);
      } catch {
        if (ac.signal.aborted) return;
        setLoadError(true);
      } finally {
        if (!ac.signal.aborted) setLoading(false);
      }
    })();
    return () => ac.abort();
  }, []);

  useEffect(
    () => () => {
      audio.current?.pause();
    },
    [],
  );

  const profileVoice = profile?.elevenlabs_voice_id ?? "";
  const effectiveVoice = voice || profileVoice;
  const selected = options.find((o) => o.id === effectiveVoice);
  const profileRate = profile?.speech_rate ?? 1;
  const numericRate = rate === "" ? profileRate : Number(rate);
  const known = options.some((o) => o.id === voice);

  function stop() {
    audio.current?.pause();
    audio.current = null;
    setPlaying(false);
  }

  function togglePreview() {
    if (playing) {
      stop();
      return;
    }
    if (!selected?.preview_url) return;
    setPreviewError(false);
    const el = new Audio(selected.preview_url);
    audio.current = el;
    el.onended = () => setPlaying(false);
    el.onerror = () => {
      setPlaying(false);
      setPreviewError(true);
    };
    setPlaying(true);
    el.play().catch(() => {
      setPlaying(false);
      setPreviewError(true);
    });
  }

  const profileLabel = profile ? `Z profilu (${profile.name})` : "Z profilu";
  const inherited = voice === "" && rate === "";

  return (
    <div className="voice-controls">
      <label htmlFor={voiceId}>Głos</label>
      <div className="voice-controls-row">
        <select
          id={voiceId}
          value={voice}
          disabled={disabled || loading}
          aria-busy={loading || undefined}
          onChange={(e) => {
            stop();
            onChange({ voice: e.target.value, rate });
          }}
        >
          <option value="">{profileLabel}</option>
          {voice && !known ? <option value={voice}>Własny głos ({voice})</option> : null}
          {options.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
              {o.language ? ` · ${o.language}` : ""}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="secondary"
          disabled={disabled || !selected?.preview_url}
          aria-pressed={playing}
          onClick={togglePreview}
        >
          {playing ? "Zatrzymaj" : "Odsłuchaj"}
        </button>
      </div>
      {loading ? <p className="hint">Wczytywanie listy głosów…</p> : null}
      {loadError ? (
        <>
          <p className="hint">
            Nie udało się wczytać listy głosów. Możesz zostawić głos z profilu lub wpisać ID
            ręcznie.
          </p>
          <label htmlFor={manualVoiceId}>Ręczne ID głosu</label>
          <input
            id={manualVoiceId}
            type="text"
            value={voice}
            disabled={disabled}
            autoComplete="off"
            onChange={(e) => {
              stop();
              onChange({ voice: e.target.value, rate });
            }}
          />
        </>
      ) : null}
      {source === "profiles" ? (
        <p className="hint">Pokazuję głosy z profili bota (pełna lista ElevenLabs niedostępna).</p>
      ) : null}
      {effectiveVoice && !selected?.preview_url && !loading ? (
        <p className="hint">Dla tego głosu nie ma próbki do odsłuchu.</p>
      ) : null}
      {previewError ? (
        <p className="error" role="alert">
          Nie udało się odtworzyć próbki.
        </p>
      ) : null}
      <label htmlFor={rateId}>
        Tempo mowy: <span>{numericRate.toFixed(2)}×</span>
        {rate === "" ? " (z profilu)" : ""}
      </label>
      <input
        id={rateId}
        type="range"
        min={RATE_MIN}
        max={RATE_MAX}
        step={0.05}
        value={Number.isFinite(numericRate) ? numericRate : 1}
        disabled={disabled}
        onChange={(e) => onChange({ voice, rate: e.target.value })}
      />
      <button
        type="button"
        className="secondary"
        disabled={disabled || inherited}
        onClick={() => {
          stop();
          onChange({ voice: "", rate: "" });
        }}
      >
        Przywróć z profilu
      </button>
    </div>
  );
}
