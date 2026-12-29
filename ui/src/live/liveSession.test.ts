import { describe, expect, it, vi } from "vitest";

const genai = vi.hoisted(() => ({ connect: vi.fn(async () => ({})) }));
vi.mock("@google/genai", () => ({
  Modality: { AUDIO: "AUDIO" },
  GoogleGenAI: class {
    live = { connect: genai.connect };
  },
}));

import type { LiveAskResult, LiveSessionInfo } from "../api";
import {
  FAREWELL_GRACE_MS,
  type LiveHandlers,
  LiveSession,
  type LiveSessionDeps,
  type RawLiveSession,
  toBase64,
} from "./liveSession";

const INFO: LiveSessionInfo = {
  conversation_id: "c1",
  token: "auth_tokens/x",
  model: "gemini-4-live",
  expires_at: "2030-01-01T00:00:00Z",
  max_call_s: 60,
  system_instruction: "prompt",
  tool: { name: "ask_simplybot" },
  greeting: "Dzień dobry",
};

function setup(opts: { ask?: LiveSessionDeps["ask"]; drain?: () => Promise<void> } = {}) {
  let handlers!: LiveHandlers;
  const raw = {
    sendRealtimeInput: vi.fn(),
    sendClientContent: vi.fn(),
    sendToolResponse: vi.fn(),
    close: vi.fn(),
  } satisfies RawLiveSession;
  const timers: { fn: () => void; ms: number }[] = [];
  const deps: LiveSessionDeps = {
    connect: async (_info, h) => {
      handlers = h;
      return raw;
    },
    ask:
      opts.ask ??
      (async (): Promise<LiveAskResult> => ({
        answer: "Przelew krajowy kosztuje 0 zł.",
        clarification_needed: false,
        end_conversation: false,
        escalated: false,
        sources: ["Taryfa"],
      })),
    transcript: vi.fn(async () => undefined),
    playAudio: vi.fn(),
    stopPlayback: vi.fn(),
    drainPlayback: opts.drain ?? (async () => undefined),
    end: vi.fn(async () => undefined),
    setTimer: (fn, ms) => {
      timers.push({ fn, ms });
      return timers.length;
    },
    clearTimer: vi.fn(),
  };
  const events = {
    onEnded: vi.fn(),
    onUserText: vi.fn(),
    onBotText: vi.fn(),
    onError: vi.fn(),
  };
  const session = new LiveSession(INFO, deps, events);
  return {
    session,
    raw,
    deps,
    events,
    timers,
    send: (m: object) => handlers.onMessage(m),
  };
}

const flush = () => new Promise((r) => setTimeout(r, 0));

/** Upływ okna nasłuchu po pożegnaniu (D-168). */
async function fireGrace(t: { timers: { fn: () => void; ms: number }[] }) {
  const grace = t.timers.filter((x) => x.ms === FAREWELL_GRACE_MS);
  grace[grace.length - 1]?.fn();
  await flush();
}

describe("LiveSession (Gemini Live, D-109)", () => {
  it("pytanie klienta idzie przez ask_simplybot do bot-core, a model dostaje jego wynik", async () => {
    const ask = vi.fn(async () => ({
      answer: "O który produkt pytasz?",
      clarification_needed: true,
      end_conversation: false,
      escalated: false,
      sources: [],
    }));
    const t = setup({ ask });
    await t.session.start();
    t.send({
      toolCall: {
        functionCalls: [{ id: "f1", name: "ask_simplybot", args: { query: "ile kosztuje?" } }],
      },
    });
    await flush();
    expect(ask).toHaveBeenCalledWith("c1", "ile kosztuje?");
    expect(t.raw.sendToolResponse).toHaveBeenCalledWith({
      functionResponses: [
        {
          id: "f1",
          name: "ask_simplybot",
          response: expect.objectContaining({ clarification_needed: true }),
        },
      ],
    });
  });

  it("awaria bot-core daje modelowi pustą odpowiedź (nie wiem / konsultant), bez treści błędu", async () => {
    const t = setup({
      ask: async () => {
        throw new Error("secret upstream detail");
      },
    });
    await t.session.start();
    t.send({
      toolCall: {
        functionCalls: [{ id: "f2", name: "ask_simplybot", args: { query: "a" } }],
      },
    });
    await flush();
    const call = t.raw.sendToolResponse.mock.calls[0][0];
    expect(call.functionResponses[0].response).toEqual({
      answer: "",
      error: "unavailable",
    });
    expect(JSON.stringify(call)).not.toContain("secret");
  });

  it("nieznane narzędzia są ignorowane (model nie wykona innych akcji)", async () => {
    const t = setup();
    await t.session.start();
    t.send({
      toolCall: {
        functionCalls: [{ id: "f3", name: "transfer_money", args: {} }],
      },
    });
    await flush();
    expect(t.raw.sendToolResponse).not.toHaveBeenCalled();
  });

  it("zapisuje transkrypty obu stron po zakończeniu tury", async () => {
    const t = setup();
    await t.session.start();
    t.send({
      serverContent: { inputTranscription: { text: "ile kosztuje " } },
    });
    t.send({ serverContent: { inputTranscription: { text: "przelew?" } } });
    t.send({ serverContent: { outputTranscription: { text: "O który " } } });
    t.send({ serverContent: { outputTranscription: { text: "produkt?" } } });
    t.send({ serverContent: { turnComplete: true } });
    expect(t.deps.transcript).toHaveBeenNthCalledWith(1, "c1", "user", "ile kosztuje przelew?");
    expect(t.deps.transcript).toHaveBeenNthCalledWith(2, "c1", "bot", "O który produkt?");
  });

  it("barge-in: przerwanie zatrzymuje odtwarzanie i zapisuje to, co bot zdążył powiedzieć", async () => {
    const t = setup();
    await t.session.start();
    t.send({
      serverContent: { outputTranscription: { text: "Przelew kosztuje" } },
    });
    t.send({ serverContent: { interrupted: true } });
    expect(t.deps.stopPlayback).toHaveBeenCalled();
    expect(t.deps.transcript).toHaveBeenCalledWith("c1", "bot", "Przelew kosztuje");
  });

  it("odtwarza audio modelu", async () => {
    const t = setup();
    await t.session.start();
    t.send({
      serverContent: {
        modelTurn: { parts: [{ inlineData: { data: "AAAA" } }] },
      },
    });
    expect(t.deps.playAudio).toHaveBeenCalledWith("AAAA");
  });

  it("limit rozmowy (max_call_s) kończy sesję i zamyka połączenie", async () => {
    const t = setup();
    await t.session.start();
    expect(t.timers[0].ms).toBe(60_000);
    t.timers[0].fn();
    expect(t.events.onEnded).toHaveBeenCalledWith("limit");
    expect(t.raw.close).toHaveBeenCalled();
    t.session.sendAudio(new ArrayBuffer(4));
    expect(t.raw.sendRealtimeInput).not.toHaveBeenCalled();
  });

  it("end_conversation z narzędzia kończy sesję po pożegnaniu modelu", async () => {
    const t = setup({
      ask: async () => ({
        answer: "Do widzenia.",
        clarification_needed: false,
        end_conversation: true,
        escalated: false,
        sources: [],
      }),
    });
    await t.session.start();
    t.send({
      toolCall: {
        functionCalls: [{ id: "f4", name: "ask_simplybot", args: { query: "pa" } }],
      },
    });
    await flush();
    expect(t.events.onEnded).not.toHaveBeenCalled();
    t.send({ serverContent: { turnComplete: true } });
    await flush();
    await fireGrace(t);
    expect(t.events.onEnded).toHaveBeenCalledWith("tool_end");
  });

  it("wysyła audio mikrofonu jako PCM 16 kHz base64", async () => {
    const t = setup();
    await t.session.start();
    t.session.sendAudio(new Uint8Array([1, 0, 2, 0]).buffer);
    expect(t.raw.sendRealtimeInput).toHaveBeenCalledWith({
      audio: {
        data: toBase64(new Uint8Array([1, 0, 2, 0]).buffer),
        mimeType: "audio/pcm;rate=16000",
      },
    });
  });

  it("awaria zapisu transkryptu nie przerywa rozmowy", async () => {
    const t = setup();
    (t.deps.transcript as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("x"));
    await t.session.start();
    t.send({ serverContent: { inputTranscription: { text: "hej" } } });
    t.send({ serverContent: { turnComplete: true } });
    await flush();
    expect(t.events.onEnded).not.toHaveBeenCalled();
  });
});

describe("connectGemini (D-127)", () => {
  const info = {
    conversation_id: "c",
    token: "auth_tokens/t",
    model: "gemini-4-live",
    expires_at: "x",
    max_call_s: 60,
    system_instruction: "instrukcja",
    tool: { name: "ask_simplybot" },
    greeting: "",
  } as LiveSessionInfo;
  const handlers = { onMessage: vi.fn(), onError: vi.fn(), onClose: vi.fn() };

  it("łączy się z ustawieniami zwróconymi przez serwer (te same co w tokenie)", async () => {
    const { connectGemini } = await import("./liveSession");
    await connectGemini(
      {
        ...info,
        speech_config: { languageCode: "pl-PL" },
        realtime_input_config: {
          automaticActivityDetection: { silenceDurationMs: 900 },
        },
      },
      handlers,
    );
    const call = genai.connect.mock.calls.at(-1) as unknown as [
      { model: string; config: Record<string, unknown> },
    ];
    expect(call[0].config.speechConfig).toEqual({ languageCode: "pl-PL" });
    expect(call[0].config.realtimeInputConfig).toEqual({
      automaticActivityDetection: { silenceDurationMs: 900 },
    });
    expect(call[0].config.systemInstruction).toBe("instrukcja");
  });

  it("bez ustawień nie dodaje opcjonalnych pól konfiguracji", async () => {
    const { connectGemini } = await import("./liveSession");
    await connectGemini(info, handlers);
    const call = genai.connect.mock.calls.at(-1) as unknown as [
      { config: Record<string, unknown> },
    ];
    for (const key of ["speechConfig", "realtimeInputConfig", "proactivity", "temperature"]) {
      expect(call[0].config).not.toHaveProperty(key);
    }
  });

  it("po pożegnaniu model woła end_call: rozłączenie dopiero po dograniu audio i zapisie ended", async () => {
    let release!: () => void;
    const drain = () => new Promise<void>((r) => (release = r));
    const t = setup({ drain });
    await t.session.start();
    t.send({
      serverContent: { outputTranscription: { text: "Do widzenia!" } },
    });
    t.send({ toolCall: { functionCalls: [{ id: "e1", name: "end_call" }] } });
    expect(t.raw.sendToolResponse).toHaveBeenCalledWith({
      functionResponses: [{ id: "e1", name: "end_call", response: { ok: true } }],
    });
    t.send({ serverContent: { turnComplete: true } });
    await flush();
    // Audio jeszcze gra: sesja trwa, nic nie jest ucięte.
    expect(t.events.onEnded).not.toHaveBeenCalled();
    expect(t.deps.stopPlayback).not.toHaveBeenCalled();
    release();
    await flush();
    await fireGrace(t);
    expect(t.deps.transcript).toHaveBeenCalledWith("c1", "bot", "Do widzenia!");
    expect(t.deps.end).toHaveBeenCalledWith("c1");
    expect(t.events.onEnded).toHaveBeenCalledWith("tool_end");
  });

  it("samo „dziękuję” bez end_call nie rozłącza rozmowy", async () => {
    const t = setup();
    await t.session.start();
    t.send({
      serverContent: {
        inputTranscription: { text: "dziękuję, a ile kosztuje?" },
      },
    });
    t.send({
      serverContent: { outputTranscription: { text: "Zaraz sprawdzę." } },
    });
    t.send({ serverContent: { turnComplete: true } });
    await flush();
    expect(t.events.onEnded).not.toHaveBeenCalled();
    expect(t.deps.end).not.toHaveBeenCalled();
  });

  it("pożegnanie przez ask_simplybot (end_conversation) też rozłącza po turze", async () => {
    const t = setup({
      ask: async () => ({
        answer: "Do widzenia.",
        clarification_needed: false,
        end_conversation: true,
        escalated: false,
        sources: [],
      }),
    });
    await t.session.start();
    t.send({
      toolCall: {
        functionCalls: [{ id: "f", name: "ask_simplybot", args: { query: "to wszystko" } }],
      },
    });
    await flush();
    t.send({ serverContent: { turnComplete: true } });
    await flush();
    await fireGrace(t);
    expect(t.events.onEnded).toHaveBeenCalledWith("tool_end");
  });

  it("gdy bot sam się pożegnał, a model nie wywołał end_call, rozmowa kończy się po dograniu", async () => {
    const t = setup();
    await t.session.start();
    t.send({ serverContent: { outputTranscription: { text: "Nie ma za co. Do widzenia!" } } });
    t.send({ serverContent: { turnComplete: true } });
    await flush();
    await fireGrace(t);
    expect(t.deps.end).toHaveBeenCalledWith("c1");
    expect(t.events.onEnded).toHaveBeenCalledWith("tool_end");
  });

  describe("okno nasłuchu po pożegnaniu (D-168)", () => {
    async function farewell(drain?: () => Promise<void>) {
      const t = setup({ drain });
      await t.session.start();
      t.send({ serverContent: { outputTranscription: { text: "Do widzenia!" } } });
      t.send({ toolCall: { functionCalls: [{ id: "e1", name: "end_call" }] } });
      t.send({ serverContent: { turnComplete: true } });
      await flush();
      return t;
    }

    it("cisza przez 3 s po pożegnaniu: rozłączenie jak dotąd", async () => {
      const t = await farewell();
      expect(t.timers.some((x) => x.ms === 3000)).toBe(true);
      expect(t.events.onEnded).not.toHaveBeenCalled();
      await fireGrace(t);
      expect(t.deps.end).toHaveBeenCalledWith("c1");
      expect(t.events.onEnded).toHaveBeenCalledWith("tool_end");
    });

    it("mikrofon jest otwarty w oknie nasłuchu", async () => {
      const t = await farewell();
      t.session.sendAudio(new Uint8Array([1, 0]).buffer);
      expect(t.raw.sendRealtimeInput).toHaveBeenCalledTimes(1);
    });

    it("mowa klienta w oknie anuluje rozłączenie i rozmowa toczy się dalej", async () => {
      const t = await farewell();
      t.send({ serverContent: { inputTranscription: { text: "a jeszcze jedno pytanie" } } });
      await flush();
      await fireGrace(t);
      expect(t.events.onEnded).not.toHaveBeenCalled();
      expect(t.deps.end).not.toHaveBeenCalled();
      // dalsza rozmowa działa: pytanie przechodzi przez ask_simplybot
      t.send({
        toolCall: { functionCalls: [{ id: "g", name: "ask_simplybot", args: { query: "x" } }] },
      });
      await flush();
      expect(t.raw.sendToolResponse).toHaveBeenCalledTimes(2);
      t.send({ serverContent: { outputTranscription: { text: "Oto odpowiedź." } } });
      t.send({ serverContent: { turnComplete: true } });
      await flush();
      expect(t.events.onEnded).not.toHaveBeenCalled();
    });

    it("pusta transkrypcja (szum) nie anuluje rozłączenia", async () => {
      const t = await farewell();
      t.send({ serverContent: { inputTranscription: { text: "  " } } });
      await fireGrace(t);
      expect(t.events.onEnded).toHaveBeenCalledWith("tool_end");
    });

    it("okno liczone od końca audio bota, nie od end_call", async () => {
      let release!: () => void;
      const t = await farewell(() => new Promise<void>((r) => (release = r)));
      expect(t.timers.some((x) => x.ms === 3000)).toBe(false);
      release();
      await flush();
      expect(t.timers.some((x) => x.ms === 3000)).toBe(true);
    });
  });
});
