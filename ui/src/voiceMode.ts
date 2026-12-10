/** Tryb ścieżki głosowej per rozmowa (UI → gateway → bot-core). */

export const VOICE_MODES = {
  chained_elevenlabs: "chained_elevenlabs",
  gemini_live: "gemini_live",
} as const;

export type VoiceMode = (typeof VOICE_MODES)[keyof typeof VOICE_MODES];

export const VOICE_MODE_LABELS: Record<VoiceMode, string> = {
  chained_elevenlabs: "Chained ElevenLabs",
  gemini_live: "Gemini Live",
};

export const DEFAULT_VOICE_MODE: VoiceMode = VOICE_MODES.chained_elevenlabs;

/** Parsuje wartość z Ustawienia → Głos / start WS; nieznane → domyślny chained. */
export function parseVoiceMode(raw: unknown): VoiceMode {
  if (raw === VOICE_MODES.chained_elevenlabs || raw === VOICE_MODES.gemini_live) return raw;
  return DEFAULT_VOICE_MODE;
}
