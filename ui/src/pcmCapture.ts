/** Przechwytywanie mikrofonu → PCM 16 kHz mono s16le (D-95). */

export const PCM_SAMPLE_RATE = 16_000;
export const PCM_CHANNELS = 1;
export const PCM_BITS_PER_SAMPLE = 16;

const WORKLET_NAME = "pcm-capture-processor";

/** Worklet: float32 mono → int16 LE przy 16 kHz (liniowy resampling). */
const WORKLET_SOURCE = `
class PcmCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._ratio = sampleRate / ${PCM_SAMPLE_RATE};
    this._pos = 0;
  }
  process(inputs) {
    const input = inputs[0] && inputs[0][0];
    if (!input || input.length === 0) return true;
    const out = [];
    let pos = this._pos;
    const ratio = this._ratio;
    while (pos < input.length - 1) {
      const i = Math.floor(pos);
      const frac = pos - i;
      const sample = input[i] * (1 - frac) + input[i + 1] * frac;
      const s = sample < -1 ? -1 : sample > 1 ? 1 : sample;
      out.push(Math.max(-32768, Math.min(32767, Math.round(s * 0x7fff))));
      pos += ratio;
    }
    this._pos = pos - input.length;
    if (out.length) {
      const buf = new ArrayBuffer(out.length * 2);
      const view = new DataView(buf);
      for (let i = 0; i < out.length; i++) view.setInt16(i * 2, out[i], true);
      this.port.postMessage(buf, [buf]);
    }
    return true;
  }
}
registerProcessor("${WORKLET_NAME}", PcmCaptureProcessor);
`;

export type StopPcmCapture = () => void;

/**
 * Startuje AudioWorklet na strumieniu mikrofonu i woła `onFrame` z ramkami PCM.
 * Zwraca funkcję stop (disconnect + zamknięcie kontekstu).
 */
export async function startPcmCapture(
  stream: MediaStream,
  onFrame: (pcm: ArrayBuffer) => void,
): Promise<StopPcmCapture> {
  const ctx = new AudioContext();
  const blob = new Blob([WORKLET_SOURCE], { type: "application/javascript" });
  const url = URL.createObjectURL(blob);
  try {
    await ctx.audioWorklet.addModule(url);
  } finally {
    URL.revokeObjectURL(url);
  }
  const source = ctx.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(ctx, WORKLET_NAME, {
    numberOfInputs: 1,
    numberOfOutputs: 0,
    channelCount: PCM_CHANNELS,
  });
  node.port.onmessage = (event: MessageEvent<ArrayBuffer>) => {
    if (event.data?.byteLength) onFrame(event.data);
  };
  source.connect(node);
  if (ctx.state === "suspended") await ctx.resume();

  return () => {
    try {
      node.port.onmessage = null;
      source.disconnect();
      node.disconnect();
    } catch {
      // już rozłączone
    }
    void ctx.close();
  };
}

/** Sprawdza kontrakt ramki: parzysta długość (pełne próbki s16). */
export function isValidPcm16Frame(frame: ArrayBuffer): boolean {
  return frame.byteLength > 0 && frame.byteLength % 2 === 0;
}
