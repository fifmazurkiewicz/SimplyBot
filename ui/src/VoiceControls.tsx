import { useEffect, useId, useRef, useState } from "react";
import {
  type BotProfileSummary,
  checkVoice,
  fetchVoices,
  type VoiceCheck,
  type VoiceOption,
} from "./api";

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
  /** Powód, dla którego ID głosu nie nadaje się do zapisu ani rozmowy; null = w porządku. */
  onProblem?: (problem: string | null) => void;
}

/** Lista głosów jako podpowiedź, pole z ID jako źródło prawdy, odsłuch i tempo. */
export function VoiceControls({ voice, rate, profile, disabled, onChange, onProblem }: Props) {
  const voiceId = useId();
  const manualVoiceId = useId();
  const voiceNoteId = useId();
  const idHelpId = useId();
  const idNoteId = useId();
  const rateId = useId();
  const [options, setOptions] = useState<VoiceOption[]>([]);
  const [source, setSource] = useState<"elevenlabs" | "profiles" | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [previewError, setPreviewError] = useState(false);
  const [check, setCheck] = useState<{ id: string; result: VoiceCheck } | null>(null);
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

  const known = options.some((o) => o.id === voice);
  // Głosy z listy są już potwierdzone; sprawdzamy tylko ID wpisane spoza niej.
  const typed = !loading && voice !== "" && !known ? voice.trim() : "";

  useEffect(() => {
    if (!typed) return;
    const ac = new AbortController();
    const timer = window.setTimeout(() => {
      void checkVoice(typed, ac.signal).then((result) => {
        if (!ac.signal.aborted) setCheck({ id: typed, result });
      });
    }, 500);
    return () => {
      window.clearTimeout(timer);
      ac.abort();
    };
  }, [typed]);

  const result = typed && check?.id === typed ? check.result : null;
  const checking = typed !== "" && result === null;
  const rejected = result?.status === "rejected" ? result.message : null;
  const problem = checking ? "Sprawdzam ID głosu…" : rejected;

  useEffect(() => {
    if (!loading) onProblem?.(problem);
  }, [loading, problem, onProblem]);

  const profileVoice = profile?.elevenlabs_voice_id ?? "";
  const effectiveVoice = voice || profileVoice;
  const selected =
    options.find((o) => o.id === effectiveVoice) ??
    (result?.status === "ok" ? result.voice : undefined);
  const profileRate = profile?.speech_rate ?? 1;
  const numericRate = rate === "" ? profileRate : Number(rate);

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

  const manualOpen = voice !== "" && !known;
  const previewHint = loading
    ? null
    : !effectiveVoice
      ? "Wybierz głos, aby go odsłuchać."
      : !selected?.preview_url
        ? "Dla tego głosu nie ma próbki do odsłuchu."
        : null;

  return (
    <div className="voice-controls field-grid">
      <div className="field field-wide">
        <label htmlFor={voiceId}>Głos</label>
        <div className="inline-row">
          <select
            id={voiceId}
            value={voice}
            disabled={disabled || loading}
            aria-busy={loading || undefined}
            aria-describedby={voiceNoteId}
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
        <div id={voiceNoteId} className="field-notes">
          {loading ? <p className="hint">Wczytywanie listy głosów…</p> : null}
          {loadError ? (
            <p className="hint">
              Nie udało się wczytać listy głosów. Możesz zostawić głos z profilu lub wpisać ID
              ręcznie.
            </p>
          ) : null}
          {source === "profiles" ? (
            <p className="hint">
              Pokazuję głosy z profili bota (pełna lista ElevenLabs niedostępna).
            </p>
          ) : null}
          {previewHint ? <p className="hint">{previewHint}</p> : null}
          {previewError ? (
            <p className="error" role="alert">
              Nie udało się odtworzyć próbki.
            </p>
          ) : null}
        </div>
      </div>

      <details className="advanced field-wide" open={manualOpen || loadError || undefined}>
        <summary>Własne ID głosu z biblioteki ElevenLabs</summary>
        <div className="field">
          <label htmlFor={manualVoiceId}>ID głosu ElevenLabs</label>
          <input
            id={manualVoiceId}
            type="text"
            value={voice}
            disabled={disabled}
            autoComplete="off"
            spellCheck={false}
            maxLength={128}
            aria-invalid={rejected ? true : undefined}
            aria-describedby={`${idHelpId} ${idNoteId}`}
            onChange={(e) => {
              stop();
              onChange({ voice: e.target.value.trim(), rate });
            }}
          />
          <p id={idHelpId} className="hint">
            Wklej ID, jeśli głosu nie ma na liście. Puste = głos z listy lub z profilu.
          </p>
          <div id={idNoteId} className="field-notes" aria-live="polite">
            {checking ? <p className="hint">Sprawdzam ID głosu…</p> : null}
            {result?.status === "ok" ? (
              <p className="status">Znaleziono głos: {result.voice.name}</p>
            ) : null}
            {result?.status === "unavailable" ? <p className="hint">{result.message}</p> : null}
            {rejected ? <p className="error">{rejected}</p> : null}
          </div>
        </div>
      </details>

      <div className="field field-wide">
        <label htmlFor={rateId}>Tempo mowy</label>
        <div className="range-row">
          <input
            id={rateId}
            type="range"
            min={RATE_MIN}
            max={RATE_MAX}
            step={0.05}
            value={Number.isFinite(numericRate) ? numericRate : 1}
            aria-valuetext={`${numericRate.toFixed(2)}×${rate === "" ? " (z profilu)" : ""}`}
            disabled={disabled}
            onChange={(e) => onChange({ voice, rate: e.target.value })}
          />
          <span className="range-value">{numericRate.toFixed(2)}×</span>
          {rate === "" ? <span className="badge">z profilu</span> : null}
        </div>
        <div className="range-scale" aria-hidden="true">
          <span>wolniej {RATE_MIN}×</span>
          <span>szybciej {RATE_MAX}×</span>
        </div>
      </div>
      <button
        type="button"
        className="secondary field-wide field-action"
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
