import { useEffect, useId, useState } from "react";
import {
  fetchLiveOptions,
  type LiveOptions,
  type LivePace,
  type LiveSensitivity,
  type LiveSettings,
} from "./api";

const DEFAULT_SILENCE_MS = 800;

const SENSITIVITY_LABELS: Record<LiveSensitivity, string> = { low: "Niska", high: "Wysoka" };
const PACE_LABELS: Record<LivePace, string> = {
  slow: "Wolno",
  normal: "Normalnie",
  fast: "Szybko",
};
const LANGUAGE_LABELS: Record<string, string> = { "pl-PL": "Polski", "en-US": "Angielski (US)" };

interface Props {
  value: LiveSettings;
  disabled?: boolean;
  onChange: (next: LiveSettings) => void;
}

/** D-127: głos, język, „jak długo czekać”, czułość wykrywania mowy i tempo Gemini Live. */
export function LiveControls({ value, disabled, onChange }: Props) {
  const voiceId = useId();
  const langId = useId();
  const silenceId = useId();
  const startId = useId();
  const endId = useId();
  const paceId = useId();
  const voiceHelpId = useId();
  const langHelpId = useId();
  const silenceHelpId = useId();
  const paceHelpId = useId();
  const [options, setOptions] = useState<LiveOptions | null>(null);
  const [loadError, setLoadError] = useState(false);

  useEffect(() => {
    const ac = new AbortController();
    fetchLiveOptions(ac.signal)
      .then((data) => {
        if (!ac.signal.aborted) setOptions(data);
      })
      .catch(() => {
        if (!ac.signal.aborted) setLoadError(true);
      });
    return () => ac.abort();
  }, []);

  function patch(next: Partial<LiveSettings>) {
    onChange({ ...value, ...next });
  }

  if (loadError) {
    return (
      <p className="error" role="alert">
        Nie udało się wczytać opcji Gemini Live.
      </p>
    );
  }
  if (!options) return <p className="hint">Wczytywanie opcji Gemini Live…</p>;

  const languageSupported = options.capabilities.language_code !== false;
  const silence = value.silence_ms ?? DEFAULT_SILENCE_MS;

  return (
    <div className="live-controls">
      <div className="field-grid">
        <div className="field">
          <label htmlFor={voiceId}>Głos Gemini Live</label>
          <select
            id={voiceId}
            value={value.voice_name ?? ""}
            disabled={disabled}
            aria-describedby={voiceHelpId}
            onChange={(e) => patch({ voice_name: e.target.value || null })}
          >
            <option value="">Domyślny modelu</option>
            {options.voices.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
          <p id={voiceHelpId} className="hint">
            API nie udostępnia próbek audio — głosy możesz odsłuchać w{" "}
            <a href={options.audition_url} target="_blank" rel="noreferrer noopener">
              Google AI Studio
            </a>
            .
          </p>
        </div>

        <div className="field">
          <label htmlFor={langId}>Język rozmowy</label>
          <select
            id={langId}
            value={value.language_code ?? ""}
            disabled={disabled || !languageSupported}
            aria-describedby={languageSupported ? undefined : langHelpId}
            onChange={(e) => patch({ language_code: e.target.value || null })}
          >
            <option value="">Domyślny (polski)</option>
            {options.languages.map((code) => (
              <option key={code} value={code}>
                {LANGUAGE_LABELS[code] ?? code}
              </option>
            ))}
          </select>
          {languageSupported ? null : (
            <p id={langHelpId} className="hint">
              Ten model Live nie obsługuje wyboru języka.
            </p>
          )}
        </div>

        <div className="field">
          <label htmlFor={paceId}>Tempo mowy bota</label>
          <select
            id={paceId}
            value={value.pace ?? ""}
            disabled={disabled}
            aria-describedby={paceHelpId}
            onChange={(e) => patch({ pace: (e.target.value || null) as LivePace })}
          >
            <option value="">Domyślne</option>
            {(Object.keys(PACE_LABELS) as LivePace[]).map((key) => (
              <option key={key} value={key}>
                {PACE_LABELS[key]}
              </option>
            ))}
          </select>
          <p id={paceHelpId} className="hint">
            Tempo jest dopiskiem do instrukcji — model zwykle go przestrzega.
          </p>
        </div>
      </div>

      <details className="advanced">
        <summary>Zaawansowane: wykrywanie mowy</summary>
        <div className="field-grid">
          <div className="field field-wide">
            <label htmlFor={silenceId}>Jak długo czekać po zakończeniu wypowiedzi</label>
            <div className="range-row">
              <input
                id={silenceId}
                type="range"
                min={options.silence_ms_min}
                max={options.silence_ms_max}
                step={100}
                value={silence}
                aria-valuetext={`${silence} ms${value.silence_ms === null ? " (domyślnie)" : ""}`}
                aria-describedby={silenceHelpId}
                disabled={disabled}
                onChange={(e) => patch({ silence_ms: Number(e.target.value) })}
              />
              <span className="range-value">{silence} ms</span>
              {value.silence_ms === null ? <span className="badge">domyślnie</span> : null}
            </div>
            <p id={silenceHelpId} className="hint">
              Krótko = bot odpowiada szybciej, ale może wejść w słowo; długo = bot cierpliwiej czeka
              na koniec zdania.
            </p>
            {value.silence_ms === null ? null : (
              <button
                type="button"
                className="link-button field-action"
                disabled={disabled}
                onClick={() => patch({ silence_ms: null })}
              >
                Przywróć domyślny czas czekania
              </button>
            )}
          </div>
          <div className="field">
            <label htmlFor={startId}>Czułość wykrywania początku mowy</label>
            <select
              id={startId}
              value={value.start_sensitivity ?? ""}
              disabled={disabled}
              onChange={(e) =>
                patch({ start_sensitivity: (e.target.value || null) as LiveSensitivity })
              }
            >
              <option value="">Domyślna</option>
              {(Object.keys(SENSITIVITY_LABELS) as LiveSensitivity[]).map((key) => (
                <option key={key} value={key}>
                  {SENSITIVITY_LABELS[key]}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor={endId}>Czułość wykrywania końca mowy</label>
            <select
              id={endId}
              value={value.end_sensitivity ?? ""}
              disabled={disabled}
              onChange={(e) =>
                patch({ end_sensitivity: (e.target.value || null) as LiveSensitivity })
              }
            >
              <option value="">Domyślna</option>
              {(Object.keys(SENSITIVITY_LABELS) as LiveSensitivity[]).map((key) => (
                <option key={key} value={key}>
                  {SENSITIVITY_LABELS[key]}
                </option>
              ))}
            </select>
          </div>
        </div>
      </details>
    </div>
  );
}
