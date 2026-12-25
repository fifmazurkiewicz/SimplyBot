/** Odtwarzanie PCM 24 kHz mono s16le z Gemini Live z kolejką i natychmiastowym stopem (barge-in). */

const OUTPUT_RATE = 24_000;

export function pcm16ToFloat32(base64: string): Float32Array {
  const binary = atob(base64);
  const view = new DataView(
    new ArrayBuffer(binary.length - (binary.length % 2)),
  );
  for (let i = 0; i < view.byteLength; i++)
    view.setUint8(i, binary.charCodeAt(i));
  const out = new Float32Array(view.byteLength / 2);
  for (let i = 0; i < out.length; i++)
    out[i] = view.getInt16(i * 2, true) / 0x8000;
  return out;
}

export class LivePcmPlayer {
  private ctx: AudioContext | null = null;
  private nextAt = 0;
  private sources = new Set<AudioBufferSourceNode>();

  enqueue(base64: string): void {
    const samples = pcm16ToFloat32(base64);
    if (samples.length === 0) return;
    this.ctx ??= new AudioContext({ sampleRate: OUTPUT_RATE });
    const ctx = this.ctx;
    const buffer = ctx.createBuffer(1, samples.length, OUTPUT_RATE);
    buffer.copyToChannel(new Float32Array(samples), 0);
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(ctx.destination);
    const startAt = Math.max(ctx.currentTime, this.nextAt);
    source.start(startAt);
    this.nextAt = startAt + buffer.duration;
    this.sources.add(source);
    source.onended = () => this.sources.delete(source);
  }

  /** Resolve po dograniu zakolejkowanej mowy (rozłączenie po pożegnaniu; limit awaryjny). */
  drained(maxWaitMs = 15_000): Promise<void> {
    return new Promise<void>((resolve) => {
      const started = Date.now();
      const tick = () => {
        const ctx = this.ctx;
        const left = ctx ? (this.nextAt - ctx.currentTime) * 1000 : 0;
        if (left <= 0 || Date.now() - started > maxWaitMs) return resolve();
        setTimeout(tick, Math.min(left + 50, 250));
      };
      tick();
    });
  }

  stop(): void {
    for (const source of this.sources) {
      try {
        source.stop();
      } catch {
        /* już zatrzymane */
      }
    }
    this.sources.clear();
    this.nextAt = 0;
  }

  close(): void {
    this.stop();
    void this.ctx?.close();
    this.ctx = null;
  }
}
