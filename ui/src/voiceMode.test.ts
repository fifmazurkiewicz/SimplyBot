import { describe, expect, it } from "vitest";
import { DEFAULT_VOICE_MODE, parseVoiceMode, VOICE_MODE_LABELS, VOICE_MODES } from "./voiceMode";

describe("voiceMode", () => {
  it("parsuje znane tryby i odrzuca nieznane", () => {
    expect(parseVoiceMode("chained_elevenlabs")).toBe(VOICE_MODES.chained_elevenlabs);
    expect(parseVoiceMode("gemini_live")).toBe(VOICE_MODES.gemini_live);
    expect(parseVoiceMode(null)).toBe(DEFAULT_VOICE_MODE);
    expect(parseVoiceMode("nope")).toBe(DEFAULT_VOICE_MODE);
  });

  it("ma etykiety UI dla obu trybów", () => {
    expect(VOICE_MODE_LABELS.chained_elevenlabs).toMatch(/ElevenLabs/);
    expect(VOICE_MODE_LABELS.gemini_live).toMatch(/Gemini/);
  });
});
