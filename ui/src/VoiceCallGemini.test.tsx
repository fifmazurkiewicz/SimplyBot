import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LiveHandlers, LiveSessionDeps } from "./live/liveSession";
import { VoiceCall } from "./VoiceCall";

vi.mock("./pcmCapture", async () => {
  const actual = await vi.importActual<typeof import("./pcmCapture")>("./pcmCapture");
  return { ...actual, startPcmCapture: vi.fn(async () => () => undefined) };
});

const raw = {
  sendRealtimeInput: vi.fn(),
  sendClientContent: vi.fn(),
  sendToolResponse: vi.fn(),
  close: vi.fn(),
};
let handlers: LiveHandlers | null = null;
let deps: LiveSessionDeps | null = null;

vi.mock("./live/liveSession", async () => {
  const actual = await vi.importActual<typeof import("./live/liveSession")>("./live/liveSession");
  return {
    ...actual,
    connectGemini: vi.fn(async (_info: unknown, h: LiveHandlers) => {
      handlers = h;
      return raw;
    }),
    LiveSession: class extends actual.LiveSession {
      constructor(info: never, d: LiveSessionDeps, events: never) {
        super(info, d, events);
        deps = d;
      }
    },
  };
});
vi.mock("./live/livePcmPlayer", () => ({
  LivePcmPlayer: class {
    enqueue = vi.fn();
    stop = vi.fn();
    close = vi.fn();
  },
}));

const SESSION = {
  conversation_id: "live1",
  token: "auth_tokens/x",
  model: "gemini-4-live",
  expires_at: "2030-01-01T00:00:00Z",
  max_call_s: 60,
  system_instruction: "p",
  tool: { name: "ask_simplybot" },
  greeting: "Dzień dobry",
};

describe("VoiceCall — tryb Gemini Live (D-109)", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  beforeEach(() => {
    handlers = null;
    deps = null;
    fetchMock = vi.fn(async (input: RequestInfo, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/v1/bot-profiles")) {
        return Response.json({
          profiles: [{ id: "prof_casual", name: "Bank swobodny", default: true }],
          default_profile_id: "prof_casual",
        });
      }
      if (url.endsWith("/v1/me/voice-settings")) {
        return Response.json({ profile_id: null, voice_mode: "gemini_live" });
      }
      if (url.endsWith("/v1/live/sessions")) {
        return Response.json(SESSION, { status: 201 });
      }
      if (url.endsWith("/v1/live/options")) {
        return Response.json({
          voices: ["Zephyr", "Kore"],
          languages: ["pl-PL", "en-US"],
          silence_ms_min: 200,
          silence_ms_max: 2000,
          capabilities: { language_code: true },
          audition_url: "https://aistudio.google.com/live",
        });
      }
      if (url.includes("/v1/live/live1/transcript")) return new Response(null, { status: 204 });
      throw new Error(`unexpected fetch: ${url} ${init?.method}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: vi.fn() }] })) },
    });
    // biome-ignore lint/suspicious/noDocumentCookie: test sesji cookie
    document.cookie = "sb_csrf=test-csrf; path=/";
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    // biome-ignore lint/suspicious/noDocumentCookie: cleanup test cookie
    document.cookie = "sb_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("domyślny tryb z ustawień i Zadzwoń otwierają sesję Live (bez WebSocketu bramki)", async () => {
    const user = userEvent.setup();
    render(<VoiceCall geminiLiveAvailable />);
    expect(await screen.findByLabelText("Tryb głosu (ta rozmowa)")).toHaveValue("gemini_live");

    await user.click(screen.getByRole("button", { name: "Zadzwoń" }));

    await waitFor(() => expect(screen.getByText(/Tryb: Gemini Live/)).toBeInTheDocument());
    const sessionCall = fetchMock.mock.calls.find((c) =>
      String(c[0]).endsWith("/v1/live/sessions"),
    );
    expect(JSON.parse(String(sessionCall?.[1]?.body))).toEqual({ profile_id: "prof_casual" });
    expect(screen.getByRole("timer")).toBeInTheDocument();
  });

  it("D-127: ustawienia tej rozmowy Live trafiają do sesji tylko jako wartości z białej listy", async () => {
    const user = userEvent.setup();
    render(<VoiceCall geminiLiveAvailable />);
    await user.click(await screen.findByText("Ustawienia tej rozmowy"));
    expect(screen.queryByLabelText("Tempo mowy")).not.toBeInTheDocument();
    await user.selectOptions(await screen.findByLabelText("Głos Gemini Live"), "Kore");
    await user.selectOptions(screen.getByLabelText("Tempo mowy bota"), "fast");
    await user.click(screen.getByRole("button", { name: "Zadzwoń" }));

    await waitFor(() => expect(screen.getByText(/Tryb: Gemini Live/)).toBeInTheDocument());
    const call = fetchMock.mock.calls.find((c) => String(c[0]).endsWith("/v1/live/sessions"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      profile_id: "prof_casual",
      live: { voice_name: "Kore", pace: "fast" },
    });
  });

  it("kwestie z rozmowy trafiają do logu, a limit kończy rozmowę", async () => {
    const user = userEvent.setup();
    render(<VoiceCall geminiLiveAvailable />);
    await user.click(await screen.findByRole("button", { name: "Zadzwoń" }));
    await waitFor(() => expect(handlers).not.toBeNull());

    handlers?.onMessage({ serverContent: { outputTranscription: { text: "Którego produktu?" } } });
    handlers?.onMessage({ serverContent: { turnComplete: true } });
    expect(await screen.findByText("Którego produktu?")).toBeInTheDocument();
    expect(deps).not.toBeNull();

    handlers?.onClose();
    await waitFor(() => expect(raw.close).toHaveBeenCalled());
    expect(await screen.findByRole("button", { name: "Zadzwoń" })).toBeInTheDocument();
  });

  it("brak GEMINI_API_KEY na serwerze (503) pokazuje czytelny błąd", async () => {
    fetchMock.mockImplementation(async (input: RequestInfo) => {
      const url = String(input);
      if (url.endsWith("/v1/bot-profiles")) {
        return Response.json({
          profiles: [{ id: "prof_casual", name: "Bank swobodny", default: true }],
          default_profile_id: "prof_casual",
        });
      }
      if (url.endsWith("/v1/me/voice-settings"))
        return Response.json({ voice_mode: "gemini_live" });
      return new Response("{}", { status: 503 });
    });
    const user = userEvent.setup();
    render(<VoiceCall geminiLiveAvailable />);
    await user.click(await screen.findByRole("button", { name: "Zadzwoń" }));
    expect(await screen.findByText(/brak GEMINI_API_KEY/)).toBeInTheDocument();
  });
});
