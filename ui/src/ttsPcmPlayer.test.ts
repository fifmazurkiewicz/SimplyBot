import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fadeIn, resampleLinear, TTS_PCM_SAMPLE_RATE, TtsPcmPlayer } from "./ttsPcmPlayer";

function pcmSine(samples: number, amplitude = 16_000): ArrayBuffer {
  const buf = new ArrayBuffer(samples * 2);
  const view = new Int16Array(buf);
  for (let i = 0; i < samples; i++) {
    view[i] = Math.round(amplitude * Math.sin((2 * Math.PI * i) / 48));
  }
  return buf;
}

describe("resampleLinear", () => {
  it("zwraca ten sam bufor przy równych rate", () => {
    const input = new Float32Array([0, 0.5, 1]);
    expect(resampleLinear(input, 24_000, 24_000)).toBe(input);
  });

  it("skaluje długość przy upsample 24k→48k", () => {
    const input = new Float32Array([0, 1, 0, -1]);
    const out = resampleLinear(input, 24_000, 48_000);
    expect(out.length).toBe(8);
    expect(out[0]).toBeCloseTo(0, 5);
    expect(out[2]).toBeCloseTo(1, 5);
  });
});

describe("fadeIn", () => {
  it("wycisza początek kanału", () => {
    const ch = new Float32Array([1, 1, 1, 1]);
    fadeIn(ch, 4);
    expect(ch[0]).toBe(0);
    expect(ch[3]).toBeCloseTo(0.75, 5);
  });
});

describe("TtsPcmPlayer", () => {
  const started: Array<{ when: number; duration: number }> = [];
  let fakeTime = 0;
  let forcedSampleRate = TTS_PCM_SAMPLE_RATE;

  beforeEach(() => {
    started.length = 0;
    fakeTime = 0;
    forcedSampleRate = TTS_PCM_SAMPLE_RATE;

    class FakeBuffer {
      private channel: Float32Array;
      constructor(
        public channels: number,
        public length: number,
        public sampleRate: number,
      ) {
        this.channel = new Float32Array(length);
      }
      get duration() {
        return this.length / this.sampleRate;
      }
      getChannelData() {
        return this.channel;
      }
    }

    class FakeSource {
      buffer: FakeBuffer | null = null;
      onended: (() => void) | null = null;
      connect() {}
      start(when = 0) {
        started.push({ when, duration: this.buffer?.duration ?? 0 });
      }
      stop() {}
    }

    class FakeCtx {
      state: AudioContextState = "running";
      sampleRate: number;
      constructor(_opts?: { sampleRate?: number }) {
        this.sampleRate = forcedSampleRate;
      }
      get currentTime() {
        return fakeTime;
      }
      createBuffer(ch: number, len: number, rate: number) {
        return new FakeBuffer(ch, len, rate) as unknown as AudioBuffer;
      }
      createBufferSource() {
        return new FakeSource() as unknown as AudioBufferSourceNode;
      }
      async resume() {
        this.state = "running";
      }
      async close() {
        this.state = "closed";
      }
    }

    vi.stubGlobal("AudioContext", FakeCtx);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  async function drain(): Promise<void> {
    for (let i = 0; i < 40; i++) {
      await Promise.resolve();
      await new Promise((r) => setTimeout(r, 0));
    }
  }

  it("kolejkuje sekwencyjnie z prefillem i rosnącym nextAt", async () => {
    const player = new TtsPcmPlayer();
    // 180 ms @ 24 kHz = 4320 próbek; trzy ramki po 2000 → release po 3.
    const frame = pcmSine(2000);
    player.beginUtterance();
    player.enqueue(frame);
    player.enqueue(frame);
    player.enqueue(frame);
    await drain();
    expect(started.length).toBeGreaterThanOrEqual(1);
    expect(started[0]!.when).toBeGreaterThanOrEqual(0.01);
    player.enqueue(frame);
    await drain();
    expect(started.length).toBeGreaterThanOrEqual(2);
    expect(started[1]!.when).toBeGreaterThanOrEqual(started[0]!.when);
    player.close();
  });

  it("stop czyści kolejkę (barge-in)", async () => {
    const player = new TtsPcmPlayer();
    player.beginUtterance();
    player.enqueue(pcmSine(5000));
    await drain();
    player.stop();
    expect(player.isActive).toBe(false);
    player.close();
  });

  it("odrzuca nieparzyste ramki PCM", async () => {
    const player = new TtsPcmPlayer();
    player.enqueue(new ArrayBuffer(3));
    await drain();
    expect(started.length).toBe(0);
    player.close();
  });

  it("resampluje gdy ctx.sampleRate ≠ 24 kHz", async () => {
    forcedSampleRate = 48_000;
    const player = new TtsPcmPlayer();
    player.beginUtterance();
    player.enqueue(pcmSine(5000));
    await drain();
    expect(started.length).toBe(1);
    expect(started[0]!.duration).toBeCloseTo(5000 / 24_000, 2);
    player.close();
  });
});
