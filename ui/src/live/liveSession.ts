/**
 * Rdzeń sesji Gemini Live (D-109), bez Reacta: łączy się tokenem efemerycznym z bot-core,
 * przekazuje narzędzie `ask_simplybot` do bot-core i zapisuje transkrypty obu stron.
 * Model nie odpowiada z własnej wiedzy — wiedza i dopytanie (D-106) idą tylko przez narzędzie.
 */
import type { LiveAskResult, LiveSessionInfo } from "../api";

export const TOOL_NAME = "ask_simplybot";
export const END_TOOL_NAME = "end_call";
/** Gdy model nie domknie tury po end_call, rozłącz mimo to (ms). */
const END_TURN_FALLBACK_MS = 10_000;
/** D-168: po dograniu pożegnania mikrofon zostaje otwarty tyle ms; mowa klienta anuluje rozłączenie. */
export const FAREWELL_GRACE_MS = 3_000;
export const LIVE_INPUT_MIME = "audio/pcm;rate=16000";

interface LiveMessage {
  serverContent?: {
    inputTranscription?: { text?: string };
    outputTranscription?: { text?: string };
    modelTurn?: { parts?: { inlineData?: { data?: string } }[] };
    interrupted?: boolean;
    turnComplete?: boolean;
  };
  toolCall?: {
    functionCalls?: {
      id?: string;
      name?: string;
      args?: Record<string, unknown>;
    }[];
  };
}

/** Wąski interfejs sesji z @google/genai — łatwy do podmiany w testach. */
export interface RawLiveSession {
  sendRealtimeInput(params: { audio: { data: string; mimeType: string } }): void;
  sendClientContent(params: {
    turns: { role: string; parts: { text: string }[] }[];
    turnComplete: boolean;
  }): void;
  sendToolResponse(params: {
    functionResponses: {
      id: string;
      name: string;
      response: Record<string, unknown>;
    }[];
  }): void;
  close(): void;
}

export interface LiveHandlers {
  onMessage(message: LiveMessage): void;
  onError(message: string): void;
  onClose(): void;
}

export type LiveConnector = (
  info: LiveSessionInfo,
  handlers: LiveHandlers,
) => Promise<RawLiveSession>;

export interface LiveSessionDeps {
  connect: LiveConnector;
  ask(conversationId: string, query: string): Promise<LiveAskResult>;
  transcript(conversationId: string, role: "user" | "bot", text: string): Promise<void>;
  playAudio(base64Pcm: string): void;
  stopPlayback(): void;
  /** Resolve po dograniu zakolejkowanej mowy; bez tego rozłączenie po pożegnaniu ucina audio. */
  drainPlayback?(): Promise<void>;
  /** Zapis rozmowy jako zakończonej (best-effort). */
  end?(conversationId: string): Promise<void>;
  now?: () => number;
  /** Okno nasłuchu po pożegnaniu (ms), domyślnie FAREWELL_GRACE_MS. */
  graceMs?: number;
  setTimer?: (fn: () => void, ms: number) => unknown;
  clearTimer?: (id: unknown) => void;
}

export interface LiveSessionEvents {
  onUserText?(text: string): void;
  onBotText?(text: string): void;
  /** Gotowa kwestia (po zakończeniu tury lub przerwaniu) — do logu rozmowy w UI. */
  onLine?(role: "user" | "bot", text: string): void;
  onEnded?(reason: "limit" | "closed" | "tool_end"): void;
  onError?(message: string): void;
}

/** Krótka kwestia bota z „do widzenia” (D-141); długa odpowiedź merytoryczna nie liczy się. */
export function isFarewell(text: string): boolean {
  const lower = text.toLowerCase();
  return lower.includes("do widzenia") && lower.split(/\s+/).filter(Boolean).length <= 8;
}

export function toBase64(pcm: ArrayBuffer): string {
  const bytes = new Uint8Array(pcm);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

export class LiveSession {
  private raw: RawLiveSession | null = null;
  private userBuf = "";
  private botBuf = "";
  private ended = false;
  private timer: unknown;
  private endAfterTurn = false;
  private closing = false;
  private grace = false;
  private graceTimer: unknown;
  private fallbackTimer: unknown;
  private pendingWrites = new Set<Promise<unknown>>();

  constructor(
    private readonly info: LiveSessionInfo,
    private readonly deps: LiveSessionDeps,
    private readonly events: LiveSessionEvents = {},
  ) {}

  get conversationId(): string {
    return this.info.conversation_id;
  }

  async start(): Promise<void> {
    this.raw = await this.deps.connect(this.info, {
      onMessage: (m) => this.handle(m),
      onError: (m) => this.events.onError?.(m),
      onClose: () => this.finish("closed"),
    });
    const setTimer = this.deps.setTimer ?? ((fn, ms) => setTimeout(fn, ms));
    // Limit rozmowy (VOICE_GATEWAY_MAX_CALL_S) liczony od startu sesji.
    this.timer = setTimer(() => this.finish("limit"), this.info.max_call_s * 1000);
  }

  sendAudio(pcm: ArrayBuffer): void {
    if (this.ended || (this.closing && !this.grace) || !this.raw) return;
    this.raw.sendRealtimeInput({
      audio: { data: toBase64(pcm), mimeType: LIVE_INPUT_MIME },
    });
  }

  /** Tekst zamiast mowy (smoke, dostępność). */
  sendText(text: string): void {
    if (this.ended || !this.raw) return;
    this.raw.sendClientContent({
      turns: [{ role: "user", parts: [{ text }] }],
      turnComplete: true,
    });
  }

  stop(): void {
    this.finish("closed");
  }

  private handle(message: LiveMessage): void {
    if (this.ended) return;
    const content = message.serverContent;
    if (content?.interrupted) {
      this.deps.stopPlayback();
      this.flushBot();
    }
    for (const part of content?.modelTurn?.parts ?? []) {
      if (part.inlineData?.data) this.deps.playAudio(part.inlineData.data);
    }
    if (this.grace && content?.inputTranscription?.text?.trim()) this.cancelClose();
    if (content?.inputTranscription?.text) {
      this.userBuf += content.inputTranscription.text;
      this.events.onUserText?.(this.userBuf);
    }
    if (content?.outputTranscription?.text) {
      this.flushUser();
      this.botBuf += content.outputTranscription.text;
      this.events.onBotText?.(this.botBuf);
    }
    if (content?.turnComplete) {
      // Bot sam się pożegnał, a model nie wywołał end_call: kończymy po dograniu.
      if (isFarewell(this.botBuf)) this.endAfterTurn = true;
      this.flushUser();
      this.flushBot();
      if (this.endAfterTurn) void this.closeAfterFarewell();
    }
    for (const call of message.toolCall?.functionCalls ?? []) {
      if (call.name === TOOL_NAME && call.id) void this.runTool(call.id, call.args ?? {});
      else if (call.name === END_TOOL_NAME && call.id) this.runEndCall(call.id);
    }
  }

  /** Model pożegnał klienta i woła end_call: dokończ turę (pożegnanie), potem rozłącz. */
  private runEndCall(id: string): void {
    this.endAfterTurn = true;
    this.raw?.sendToolResponse({
      functionResponses: [{ id, name: END_TOOL_NAME, response: { ok: true } }],
    });
    const setTimer = this.deps.setTimer ?? ((fn, ms) => setTimeout(fn, ms));
    this.fallbackTimer = setTimer(() => void this.closeAfterFarewell(), END_TURN_FALLBACK_MS);
  }

  /** Dograj pożegnanie do końca, zapisz transkrypt i ended=true, dopiero potem zamknij. */
  private async closeAfterFarewell(): Promise<void> {
    if (this.ended || this.closing) return;
    this.closing = true;
    this.flushUser();
    this.flushBot();
    await this.deps.drainPlayback?.().catch(() => undefined);
    if (this.ended || !this.closing) return;
    // D-168: licz okno od końca audio bota, mikrofon dalej otwarty.
    const setTimer = this.deps.setTimer ?? ((fn, ms) => setTimeout(fn, ms));
    this.grace = true;
    await new Promise<void>((resolve) => {
      this.graceTimer = setTimer(resolve, this.deps.graceMs ?? FAREWELL_GRACE_MS);
      this.releaseGrace = resolve;
    });
    this.releaseGrace = undefined;
    if (this.ended || !this.closing) return; // klient się odezwał: rozmowa trwa
    this.grace = false;
    await Promise.allSettled([...this.pendingWrites]);
    await this.deps.end?.(this.info.conversation_id).catch(() => undefined);
    this.finish("tool_end");
  }

  private releaseGrace?: () => void;

  /** Klient odezwał się w oknie po pożegnaniu: rozmowa toczy się dalej (stan nie jest zamknięty). */
  private cancelClose(): void {
    this.grace = false;
    this.closing = false;
    this.endAfterTurn = false;
    (this.deps.clearTimer ?? ((id) => clearTimeout(id as ReturnType<typeof setTimeout>)))(
      this.graceTimer,
    );
    (this.deps.clearTimer ?? ((id) => clearTimeout(id as ReturnType<typeof setTimeout>)))(
      this.fallbackTimer,
    );
    this.releaseGrace?.();
  }

  private async runTool(id: string, args: Record<string, unknown>): Promise<void> {
    const query = typeof args.query === "string" ? args.query.trim() : "";
    let response: Record<string, unknown>;
    if (!query) {
      response = { answer: "", error: "empty_query" };
    } else {
      this.flushUser();
      try {
        const result = await this.deps.ask(this.info.conversation_id, query);
        response = { ...result };
        if (result.end_conversation) this.endAfterTurn = true;
      } catch {
        // Bez treści błędu: model ma powiedzieć „nie wiem, przekażę konsultantowi”.
        response = { answer: "", error: "unavailable" };
      }
    }
    if (this.ended || !this.raw) return;
    this.raw.sendToolResponse({
      functionResponses: [{ id, name: TOOL_NAME, response }],
    });
  }

  private flushUser(): void {
    this.save("user", this.userBuf);
    this.userBuf = "";
  }

  private flushBot(): void {
    this.save("bot", this.botBuf);
    this.botBuf = "";
  }

  private save(role: "user" | "bot", text: string): void {
    const trimmed = text.trim();
    if (!trimmed) return;
    this.events.onLine?.(role, trimmed);
    // Transkrypt jest best-effort: awaria zapisu nie przerywa rozmowy.
    const write = this.deps
      .transcript(this.info.conversation_id, role, trimmed)
      .catch(() => undefined);
    this.pendingWrites.add(write);
    void write.finally(() => this.pendingWrites.delete(write));
  }

  private finish(reason: "limit" | "closed" | "tool_end"): void {
    if (this.ended) return;
    this.flushUser();
    this.flushBot();
    this.ended = true;
    (this.deps.clearTimer ?? ((id) => clearTimeout(id as ReturnType<typeof setTimeout>)))(
      this.timer,
    );
    this.deps.stopPlayback();
    this.raw?.close();
    this.raw = null;
    this.events.onEnded?.(reason);
  }
}

/** Połączenie przez @google/genai; konfiguracja sesji jest zablokowana w tokenie po stronie serwera. */
export const connectGemini: LiveConnector = async (info, handlers) => {
  const { GoogleGenAI, Modality } = await import("@google/genai");
  const ai = new GoogleGenAI({
    apiKey: info.token,
    httpOptions: { apiVersion: "v1alpha" },
  });
  const session = await ai.live.connect({
    model: info.model,
    config: {
      responseModalities: [Modality.AUDIO],
      ...(info.speech_config ? { speechConfig: info.speech_config as never } : {}),
      ...(info.realtime_input_config
        ? { realtimeInputConfig: info.realtime_input_config as never }
        : {}),
      ...(info.enable_affective_dialog ? { enableAffectiveDialog: true } : {}),
      ...(info.proactivity ? { proactivity: info.proactivity as never } : {}),
      ...(info.temperature != null ? { temperature: info.temperature } : {}),
      systemInstruction: info.system_instruction,
      inputAudioTranscription: {},
      outputAudioTranscription: {},
      tools: [{ functionDeclarations: (info.tools ?? [info.tool]) as never[] }],
    },
    callbacks: {
      onmessage: (m) => handlers.onMessage(m as LiveMessage),
      onerror: (e) => handlers.onError(e.message || "live_error"),
      onclose: () => handlers.onClose(),
    },
  });
  return session as unknown as RawLiveSession;
};
