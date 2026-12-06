import { describe, expect, it } from "vitest";
import {
  isValidPcm16Frame,
  PCM_BITS_PER_SAMPLE,
  PCM_CHANNELS,
  PCM_SAMPLE_RATE,
} from "./pcmCapture";
import { UPLINK_PCM } from "./voiceGateway";

describe("kontrakt PCM UI → gateway (D-95)", () => {
  it("UI i dokumentacja zgadzają się na 16 kHz mono 16-bit", () => {
    expect(PCM_SAMPLE_RATE).toBe(16_000);
    expect(PCM_CHANNELS).toBe(1);
    expect(PCM_BITS_PER_SAMPLE).toBe(16);
    expect(UPLINK_PCM).toEqual({
      sampleRateHz: 16_000,
      channels: 1,
      bitsPerSample: 16,
      encoding: "pcm_s16le",
    });
  });

  it("ramka musi mieć pełne próbki s16 (parzysta liczba bajtów)", () => {
    expect(isValidPcm16Frame(new ArrayBuffer(320))).toBe(true); // 10 ms @ 16 kHz
    expect(isValidPcm16Frame(new ArrayBuffer(0))).toBe(false);
    expect(isValidPcm16Frame(new ArrayBuffer(3))).toBe(false);
  });
});
