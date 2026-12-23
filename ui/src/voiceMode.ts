/** Tryb ścieżki głosowej per rozmowa (UI → gateway → bot-core). */

export const VOICE_MODES = {
  chained_elevenlabs: "chained_elevenlabs",
  gemini_live: "gemini_live",
} as const;

export type VoiceMode = (typeof VOICE_MODES)[keyof typeof VOICE_MODES];

export const VOICE_MODE_LABELS: Record<VoiceMode, string> = {
  chained_elevenlabs: "ElevenLabs",
  gemini_live: "Gemini Live",
};

/** Jednozdaniowy opis trybu — dla człowieka, bez żargonu. */
export const VOICE_MODE_DESCRIPTIONS: Record<VoiceMode, string> = {
  chained_elevenlabs:
    "Bot słucha, odpowiada na podstawie bazy banku i czyta odpowiedź wybranym głosem ElevenLabs. Pełna kontrola nad głosem i tempem.",
  gemini_live:
    "Rozmowa mowa-do-mowy, szybsza i bardziej naturalna; trwa do minuty. Dźwięk i treść rozmowy trafiają bezpośrednio do Google, poza infrastrukturą SimplyBot.",
};

export const DEFAULT_VOICE_MODE: VoiceMode = VOICE_MODES.chained_elevenlabs;

/** Parsuje wartość z Ustawienia → Głos / start WS; nieznane → domyślny chained. */
export function parseVoiceMode(raw: unknown): VoiceMode {
  if (raw === VOICE_MODES.chained_elevenlabs || raw === VOICE_MODES.gemini_live) return raw;
  return DEFAULT_VOICE_MODE;
}
