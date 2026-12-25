/**
 * Odtwarzanie TTS PCM 24 kHz mono s16le z gateway.
 * Sekwencyjna kolejka (bez wyścigu `await resume`), prefill ~180 ms, krótki fade-in;
 * `stop()` natychmiast (barge-in).
 */

import { isValidPcm16Frame } from "./pcmCapture";

export const TTS_PCM_SAMPLE_RATE = 24_000;
/** Prefill przed pierwszym odtworzeniem wypowiedzi (~180 ms). */
const PREFILL_MS = 180;
/** Fade-in na starcie wypowiedzi (ms). */
const FADE_MS = 5;

function int16LeToFloat32(pcm: ArrayBuffer): Float32Array {
  const samples = new Int16Array(pcm);
  const out = new Float32Array(samples.length);
  for (let i = 0; i < samples.length; i++) {
    const s = samples[i];
    out[i] = s === undefined ? 0 : s / 0x8000;
  }
  return out;
}

/** Liniowy resampling, gdy przeglądarka zignoruje żądane 24 kHz. */
export function resampleLinear(
  input: Float32Array,
  fromRate: number,
  toRate: number,
): Float32Array {
  if (fromRate === toRate || input.length === 0) return input;
  const ratio = fromRate / toRate;
  const outLen = Math.max(1, Math.floor(input.length / ratio));
  const out = new Float32Array(outLen);
  for (let i = 0; i < outLen; i++) {
    const pos = i * ratio;
    const i0 = Math.floor(pos);
    const i1 = Math.min(i0 + 1, input.length - 1);
    const frac = pos - i0;
    const a = input[i0] ?? 0;
    const b = input[i1] ?? 0;
    out[i] = a * (1 - frac) + b * frac;
  }
  return out;
}

export function fadeIn(channel: Float32Array, samples: number): void {
  const n = Math.min(samples, channel.length);
  for (let i = 0; i < n; i++) {
    const v = channel[i];
    if (v === undefined) continue;
    channel[i] = v * (i / n);
  }
}

function mergeFloat32(parts: Float32Array[]): Float32Array {
  const n = parts.reduce((s, p) => s + p.length, 0);
  const out = new Float32Array(n);
  let o = 0;
  for (const p of parts) {
    out.set(p, o);
    o += p.length;
  }
  return out;
}

export class TtsPcmPlayer {
  private ctx: AudioContext | null = null;
  private nextAt = 0;
  private sources = new Set<AudioBufferSourceNode>();
  private chain: Promise<void> = Promise.resolve();
  private primed = false;
  private pending: Float32Array[] = [];
  private pendingSamples = 0;
  private generation = 0;

  /**
   * Otwiera i wznawia AudioContext w obsłudze kliknięcia. Bez tego polityka autoplay
   * (Safari) trzyma kontekst zawieszony i powitanie nie gra po „Zadzwoń”.
   */
  unlock(): void {
    this.ensureContext().catch(() => {
      /* brak Web Audio — tekst i tak w logu */
    });
  }

  /** Nowa wypowiedź (sentence/filler): domknij poprzedni prefill, zbieraj od nowa. */
  beginUtterance(): void {
    const gen = this.generation;
    this.chain = this.chain
      .then(async () => {
        if (gen !== this.generation) return;
        if (!this.primed && this.pendingSamples > 0) {
          const ctx = await this.ensureContext();
          this.releasePrefill(ctx);
        }
        this.primed = false;
        this.pending = [];
        this.pendingSamples = 0;
      })
      .catch(() => {
        /* stub / Autoplay */
      });
  }

  /** Dopisz ramkę PCM; kolejka jest sekwencyjna (bez równoległych resume). */
  enqueue(pcm: ArrayBuffer): void {
    if (!isValidPcm16Frame(pcm)) return;
    const gen = this.generation;
    this.chain = this.chain
      .then(() => {
        if (gen !== this.generation) return;
        return this.enqueueSync(pcm);
      })
      .catch(() => {
        /* stub / Autoplay — tekst i tak w logu */
      });
  }

  private async enqueueSync(pcm: ArrayBuffer): Promise<void> {
    const ctx = await this.ensureContext();
    let samples = int16LeToFloat32(pcm);
    if (Math.abs(ctx.sampleRate - TTS_PCM_SAMPLE_RATE) > 1) {
      samples = resampleLinear(samples, TTS_PCM_SAMPLE_RATE, ctx.sampleRate);
    }

    if (!this.primed) {
      this.pending.push(samples);
      this.pendingSamples += samples.length;
      const need = Math.round((PREFILL_MS / 1000) * ctx.sampleRate);
      if (this.pendingSamples < need) return;
      this.releasePrefill(ctx);
      return;
    }

    this.schedule(ctx, samples, false);
  }

  private releasePrefill(ctx: AudioContext): void {
    if (this.pendingSamples === 0) return;
    const merged = mergeFloat32(this.pending);
    this.pending = [];
    this.pendingSamples = 0;
    this.primed = true;
    fadeIn(merged, Math.round((FADE_MS / 1000) * ctx.sampleRate));
    this.schedule(ctx, merged, true);
  }

  /** Domknij prefill (koniec zdania / final), jeśli jeszcze nie osiągnięto 180 ms. */
  flushPending(): void {
    const gen = this.generation;
    this.chain = this.chain
      .then(async () => {
        if (gen !== this.generation || this.primed || this.pendingSamples === 0) return;
        const ctx = await this.ensureContext();
        this.releasePrefill(ctx);
      })
      .catch(() => {});
  }

  private async ensureContext(): Promise<AudioContext> {
    let ctx = this.ctx;
    if (!ctx || ctx.state === "closed") {
      ctx = new AudioContext({ sampleRate: TTS_PCM_SAMPLE_RATE });
      this.ctx = ctx;
      this.nextAt = 0;
    }
    if (ctx.state === "suspended") await ctx.resume();
    return ctx;
  }

  private schedule(ctx: AudioContext, samples: Float32Array, lead: boolean): void {
    if (samples.length === 0) return;
    const audio = ctx.createBuffer(1, samples.length, ctx.sampleRate);
    audio.getChannelData(0).set(samples);
    const source = ctx.createBufferSource();
    source.buffer = audio;
    source.connect(ctx.destination);
    const startAt = Math.max(ctx.currentTime + (lead ? 0.01 : 0), this.nextAt);
    source.start(startAt);
    this.nextAt = startAt + audio.duration;
    this.sources.add(source);
    source.onended = () => this.sources.delete(source);
  }

  /** Resolve po dograniu całej zakolejkowanej mowy (rozłączenie po pożegnaniu; limit awaryjny). */
  drained(maxWaitMs = 15_000): Promise<void> {
    const gen = this.generation;
    return this.chain.then(
      () =>
        new Promise<void>((resolve) => {
          const started = Date.now();
          const tick = () => {
            const ctx = this.ctx;
            if (gen !== this.generation || !ctx || ctx.state === "closed") return resolve();
            const left = (this.nextAt - ctx.currentTime) * 1000;
            if (left <= 0 || Date.now() - started > maxWaitMs) return resolve();
            setTimeout(tick, Math.min(left + 50, 250));
          };
          tick();
        }),
    );
  }

  /** Barge-in / rozłączenie: natychmiast ucisz. */
  stop(): void {
    this.generation += 1;
    this.primed = false;
    this.pending = [];
    this.pendingSamples = 0;
    for (const source of this.sources) {
      try {
        source.stop();
      } catch {
        /* already stopped */
      }
    }
    this.sources.clear();
    this.nextAt = 0;
  }

  close(): void {
    this.stop();
    const ctx = this.ctx;
    this.ctx = null;
    if (ctx) void ctx.close();
  }

  /** Czy coś jest zaplanowane / odtwarzane (UI: barge vs VAD), także prefill. */
  get isActive(): boolean {
    if (this.pendingSamples > 0) return true;
    const ctx = this.ctx;
    if (!ctx || ctx.state === "closed") return false;
    return this.sources.size > 0 || this.nextAt > ctx.currentTime;
  }
}
