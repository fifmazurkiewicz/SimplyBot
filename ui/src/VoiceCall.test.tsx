import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { startPcmCapture } from "./pcmCapture";
import { VoiceCall } from "./VoiceCall";

const ttsMock = vi.hoisted(() => {
  const state = { active: false };
  const stop = vi.fn(() => {
    state.active = false;
  });
  return {
    state,
    stop,
    enqueue: vi.fn(() => {
      state.active = true;
    }),
    beginUtterance: vi.fn(),
    flushPending: vi.fn(),
    unlock: vi.fn(),
    close: vi.fn(),
    drained: vi.fn<() => Promise<void>>(async () => undefined),
  };
});

vi.mock("./ttsPcmPlayer", () => ({
  TtsPcmPlayer: class {
    enqueue = ttsMock.enqueue;
    beginUtterance = ttsMock.beginUtterance;
    flushPending = ttsMock.flushPending;
    stop = ttsMock.stop;
    close = ttsMock.close;
    drained = ttsMock.drained;
    unlock = ttsMock.unlock;
    get isActive() {
      return ttsMock.state.active;
    }
  },
}));

vi.mock("./pcmCapture", async () => {
  const actual = await vi.importActual<typeof import("./pcmCapture")>("./pcmCapture");
  return {
    ...actual,
    startPcmCapture: vi.fn(async (_stream: MediaStream, onFrame: (pcm: ArrayBuffer) => void) => {
      // Po otwarciu FakeWebSocket (voidMicrotask w konstruktorze).
      await Promise.resolve();
      const frame = new ArrayBuffer(320);
      new Int16Array(frame).fill(1000);
      onFrame(frame);
      return () => undefined;
    }),
  };
});

class FakeWebSocket {
  static OPEN = 1;
  static CONNECTING = 0;
  static CLOSING = 2;
  static CLOSED = 3;
  static instances: FakeWebSocket[] = [];

  readyState = FakeWebSocket.CONNECTING;
  binaryType = "blob";
  sent: Array<string | ArrayBuffer> = [];
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;

  constructor(public url: string) {
    FakeWebSocket.instances.push(this);
    queueMicrotask(() => {
      this.readyState = FakeWebSocket.OPEN;
      this.onopen?.(new Event("open"));
    });
  }

  send(data: string | ArrayBuffer) {
    this.sent.push(data);
  }

  close(code = 1000) {
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.(new CloseEvent("close", { code, wasClean: code === 1000 }));
  }

  addEventListener() {}
  removeEventListener() {}

  emitMessage(data: string | ArrayBuffer) {
    this.onmessage?.(new MessageEvent("message", { data }));
  }
}

describe("VoiceCall VA-01 / D-95 / D-96", () => {
  const originalWs = globalThis.WebSocket;
  const originalMedia = navigator.mediaDevices;

  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo) => {
        const url = String(input);
        if (url.endsWith("/v1/bot-profiles")) {
          return Response.json({
            profiles: [
              { id: "prof_formal", name: "Bank formalny", default: true },
              { id: "prof_casual", name: "Bank swobodny", default: false },
            ],
            default_profile_id: "prof_formal",
          });
        }
        if (url.endsWith("/v1/me/voice-settings")) {
          return Response.json({
            profile_id: null,
            elevenlabs_voice_id: null,
            speech_rate: null,
          });
        }
        throw new Error(`unexpected fetch: ${url}`);
      }),
    );
    FakeWebSocket.instances = [];
    vi.stubGlobal("WebSocket", FakeWebSocket);
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: vi.fn(async () => ({
          getTracks: () => [{ stop: vi.fn() }],
        })),
      },
    });
    // biome-ignore lint/suspicious/noDocumentCookie: test sesji cookie
    document.cookie = "sb_csrf=test-csrf; path=/";
  });

  afterEach(() => {
    vi.stubGlobal("WebSocket", originalWs);
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: originalMedia,
    });
    // biome-ignore lint/suspicious/noDocumentCookie: cleanup test cookie
    document.cookie = "sb_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("po Zadzwoń prosi o mikrofon, otwiera WS i wysyła start z CSRF", async () => {
    const user = userEvent.setup();
    render(<VoiceCall />);

    await user.click(await screen.findByRole("button", { name: "Zadzwoń" }));

    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    expect(FakeWebSocket.instances[0]?.url).toContain("/v1/voice/ws");
    expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalled();

    await waitFor(() => {
      const start = FakeWebSocket.instances[0]?.sent.find(
        (m) => typeof m === "string" && m.includes('"type":"start"'),
      );
      expect(start).toBe(
        '{"type":"start","csrf_token":"test-csrf","voice_mode":"chained_elevenlabs","profile_id":"prof_formal"}',
      );
    });
  });

  it("SB-voice-settings-ux: głos zapisuje się jako domyślny dla konta, link do ustawień", async () => {
    let saved: Record<string, unknown> | null = null;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/v1/voice/voices")) {
          return Response.json({
            source: "elevenlabs",
            voices: [{ id: "v_pl", name: "Zofia", language: "pl", preview_url: null }],
          });
        }
        if (url.endsWith("/v1/bot-profiles")) {
          return Response.json({
            profiles: [
              {
                id: "prof_formal",
                name: "Bank formalny",
                default: true,
                elevenlabs_voice_id: "v_prof",
                speech_rate: 1,
              },
            ],
            default_profile_id: "prof_formal",
          });
        }
        if (url.endsWith("/v1/me/voice-settings")) {
          if (init?.method === "PUT") {
            saved = JSON.parse(String(init.body));
            return Response.json(saved);
          }
          return Response.json({
            profile_id: null,
            elevenlabs_voice_id: null,
            speech_rate: null,
            voice_mode: "chained_elevenlabs",
          });
        }
        throw new Error(`unexpected fetch: ${url}`);
      }),
    );
    const onOpenSettings = vi.fn();
    const user = userEvent.setup();
    render(<VoiceCall onOpenSettings={onOpenSettings} />);

    const save = await screen.findByRole("button", {
      name: "Zapisz jako domyślne dla konta",
    });
    expect(save).toBeDisabled();
    expect(save).toHaveAccessibleDescription(/Brak zmian/);
    await screen.findByRole("option", { name: "Zofia · pl" });
    await user.selectOptions(screen.getByLabelText("Głos"), "v_pl");
    expect(screen.getByText(/Niezapisane zmiany/)).toBeInTheDocument();
    await user.click(save);
    expect(await screen.findByText("Zapisano jako domyślne dla konta.")).toBeInTheDocument();
    expect(saved).toMatchObject({
      elevenlabs_voice_id: "v_pl",
      speech_rate: null,
    });

    await user.click(screen.getByRole("button", { name: "Otwórz ustawienia konta" }));
    expect(onOpenSettings).toHaveBeenCalled();
  });

  it("F3: start używa profilu zapisanego w /v1/me/voice-settings", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo) => {
        const url = String(input);
        if (url.endsWith("/v1/bot-profiles")) {
          return Response.json({
            profiles: [
              { id: "prof_formal", name: "Bank formalny", default: true },
              { id: "prof_casual", name: "Bank swobodny", default: false },
            ],
            default_profile_id: "prof_formal",
          });
        }
        if (url.endsWith("/v1/me/voice-settings")) {
          return Response.json({
            profile_id: "prof_casual",
            elevenlabs_voice_id: null,
            speech_rate: 1.15,
          });
        }
        throw new Error(`unexpected fetch: ${url}`);
      }),
    );
    const user = userEvent.setup();
    render(<VoiceCall />);
    expect(await screen.findByLabelText("Profil bota")).toHaveValue("prof_casual");
    expect(screen.getByLabelText("Tryb głosu")).toHaveValue("chained_elevenlabs");
    expect(screen.getByRole("option", { name: /Gemini Live \(wkrótce\)/ })).toBeDisabled();
    expect(screen.getByText(/Ustawieniach → Głos/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zadzwoń" }));
    await waitFor(() => {
      const start = FakeWebSocket.instances[0]?.sent.find(
        (m) => typeof m === "string" && m.includes('"type":"start"'),
      );
      expect(start).toBe(
        '{"type":"start","csrf_token":"test-csrf","voice_mode":"chained_elevenlabs","profile_id":"prof_casual"}',
      );
    });
  });

  it("po ready pokazuje licznik i aktywny tryb; strumieniuje PCM bez end_of_speech", async () => {
    const user = userEvent.setup();
    render(<VoiceCall />);
    await user.click(screen.getByRole("button", { name: "Zadzwoń" }));
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    const ws = FakeWebSocket.instances[0];
    expect(ws).toBeDefined();
    if (!ws) throw new Error("expected websocket");

    ws.emitMessage('{"type":"ready","conversation_id":"conv_voice_1","max_call_s":60}');

    expect(await screen.findByText(/Rozmowa głosowa conv_voice_1/)).toBeInTheDocument();
    expect(screen.getByText("Tryb: ElevenLabs")).toBeInTheDocument();
    expect(screen.getByRole("timer", { name: /Pozostały czas rozmowy/ })).toBeInTheDocument();
    expect(screen.queryByLabelText(/Wypowiedź/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Koniec wypowiedzi" })).not.toBeInTheDocument();

    // Cisza po powitaniu też idzie do bramki (VAD domyka nią wypowiedź).
    ttsMock.state.active = false;
    act(() => ws.emitMessage(new ArrayBuffer(4)));
    const capture = vi.mocked(startPcmCapture).mock.lastCall?.[1];
    if (!capture) throw new Error("expected capture");
    capture(new ArrayBuffer(320));
    ttsMock.state.active = false;
    capture(new ArrayBuffer(320));
    const pcm = ws.sent.filter((m) => typeof m !== "string") as ArrayBuffer[];
    expect(pcm).toHaveLength(1);
    expect(pcm[0]?.byteLength).toBe(320);
    expect(ws.sent.some((m) => m === '{"type":"end_of_speech"}')).toBe(false);
  });

  /** Rozmowa po `ready`, z uchwytem na ramki mikrofonu. */
  async function liveCall() {
    ttsMock.state.active = false;
    ttsMock.stop.mockClear();
    vi.mocked(startPcmCapture).mockClear();
    render(<VoiceCall />);
    await userEvent.click(await screen.findByRole("button", { name: "Zadzwoń" }));
    await waitFor(() => expect(startPcmCapture).toHaveBeenCalled());
    const ws = FakeWebSocket.instances[0];
    const capture = vi.mocked(startPcmCapture).mock.lastCall?.[1];
    if (!ws || !capture) throw new Error("expected call");
    await waitFor(() => expect(ws.readyState).toBe(FakeWebSocket.OPEN));
    act(() => ws.emitMessage('{"type":"ready","conversation_id":"conv_1","max_call_s":60}'));
    const micSent = () => ws.sent.filter((m) => typeof m !== "string");
    return { ws, capture, micSent };
  }

  /** Ramka 100 ms PCM16 16 kHz o stałej amplitudzie. */
  const frame = (amplitude: number) => new Int16Array(1600).fill(amplitude).buffer;

  it("powitanie gra od kliknięcia, a trzask lub echo mikrofonu go nie ucina", async () => {
    ttsMock.unlock.mockClear();
    const { ws, capture, micSent } = await liveCall();
    expect(ttsMock.unlock).toHaveBeenCalledOnce();
    const before = micSent().length;

    act(() => ws.emitMessage(new ArrayBuffer(4)));
    for (let i = 0; i < 5; i++) capture(frame(3000));

    expect(ttsMock.stop).not.toHaveBeenCalled();
    expect(micSent()).toHaveLength(before);

    ttsMock.state.active = false; // powitanie wybrzmiało
    const reply = frame(2000);
    capture(reply);
    expect(micSent().at(-1)).toBe(reply);
  });

  it("gdy bot mówi, pojedynczy trzask go nie przerywa i nie trafia do STT", async () => {
    const { ws, capture, micSent } = await liveCall();
    act(() => ws.emitMessage(new ArrayBuffer(4)));
    capture(frame(0));
    ttsMock.state.active = false;
    capture(frame(0)); // koniec powitania, słuchamy
    act(() => ws.emitMessage(new ArrayBuffer(4)));
    const before = micSent().length;

    capture(frame(3000));
    for (let i = 0; i < 4; i++) capture(frame(0));
    capture(frame(3000));

    expect(ttsMock.stop).not.toHaveBeenCalled();
    expect(micSent()).toHaveLength(before);
  });

  it("po final dłuższa mowa przerywa odtwarzanie i dochodzi od początku", async () => {
    const { ws, capture, micSent } = await liveCall();
    act(() => ws.emitMessage(new ArrayBuffer(4)));
    capture(frame(0));
    ttsMock.state.active = false;
    capture(frame(0));
    act(() => ws.emitMessage(new ArrayBuffer(4)));
    act(() =>
      ws.emitMessage(
        '{"type":"final","intent":"fees","route":"knowledge","end_conversation":false,"escalation_reason":null}',
      ),
    );
    const before = micSent().length;
    const onset = frame(2000);
    const rest = frame(2001);

    capture(onset);
    expect(ttsMock.stop).not.toHaveBeenCalled();
    capture(rest);

    expect(ttsMock.stop).toHaveBeenCalledOnce();
    const sent = micSent().slice(before);
    expect(sent).toContain(onset);
    expect(sent.at(-1)).toBe(rest);
  });

  it("pusta wypowiedź to informacja w statusie, nie czerwony błąd", async () => {
    const { ws } = await liveCall();

    act(() => ws.emitMessage('{"type":"error","code":"empty_utterance"}'));

    expect(screen.getByRole("status")).toHaveTextContent("Nie usłyszałem wypowiedzi");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("final z end_conversation rozłącza dopiero po dograniu pożegnania, bez ucinania audio", async () => {
    let release!: () => void;
    ttsMock.drained.mockImplementationOnce(() => new Promise<void>((r) => (release = r)));
    ttsMock.stop.mockClear();
    render(<VoiceCall />);
    await userEvent.click(screen.getByRole("button", { name: "Zadzwoń" }));
    const ws = FakeWebSocket.instances.at(-1);
    if (!ws) throw new Error("expected websocket");
    ws.emitMessage(new ArrayBuffer(4));
    ws.emitMessage(
      '{"type":"final","intent":"goodbye","route":"meta","end_conversation":true,"escalation_reason":null}',
    );
    expect(ttsMock.stop).not.toHaveBeenCalled();
    expect(screen.queryByText("Rozmowa zakończona.")).not.toBeInTheDocument();
    release();
    expect(await screen.findByText("Rozmowa zakończona.")).toBeInTheDocument();
    expect(ttsMock.stop).toHaveBeenCalled();
  });

  it("final bez end_conversation (np. „dziękuję, a ile kosztuje…”) nie rozłącza", async () => {
    ttsMock.drained.mockClear();
    render(<VoiceCall />);
    await userEvent.click(screen.getByRole("button", { name: "Zadzwoń" }));
    const ws = FakeWebSocket.instances.at(-1);
    if (!ws) throw new Error("expected websocket");
    ws.emitMessage(
      '{"type":"final","intent":"fees_question","route":"knowledge","end_conversation":false,"escalation_reason":null}',
    );
    expect(ttsMock.drained).not.toHaveBeenCalled();
    expect(screen.queryByText("Rozmowa zakończona.")).not.toBeInTheDocument();
  });

  it("zamknięcie 1011 po błędzie bramki zachowuje jego przyczynę", async () => {
    const user = userEvent.setup();
    render(<VoiceCall />);
    await user.click(screen.getByRole("button", { name: "Zadzwoń" }));
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    const ws = FakeWebSocket.instances[0];
    if (!ws) throw new Error("expected websocket");
    ws.emitMessage('{"type":"ready","conversation_id":"conv_err"}');
    ws.emitMessage('{"type":"error","code":"speech_unavailable"}');

    ws.close(1011);

    expect(
      await screen.findByText(/Usługa mowy \(STT\/TTS\) jest niedostępna/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/bot-core/i)).not.toBeInTheDocument();
  });

  it("jawny kod STT/TTS pokazuje konkretny komunikat zamiast ogólnego", async () => {
    const user = userEvent.setup();
    render(<VoiceCall />);
    await user.click(screen.getByRole("button", { name: "Zadzwoń" }));
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    const ws = FakeWebSocket.instances[0];
    if (!ws) throw new Error("expected websocket");
    ws.emitMessage('{"type":"ready","conversation_id":"conv_reason"}');
    ws.emitMessage('{"type":"error","code":"pcm_odd_bytes"}');
    expect(
      await screen.findByText(/Nieprawidłowy format audio — oczekiwano PCM 16-bit/),
    ).toBeInTheDocument();
  });

  it("VA-06: fraza wypełniająca z gateway trafia do logu i statusu", async () => {
    const user = userEvent.setup();
    render(<VoiceCall />);
    await user.click(screen.getByRole("button", { name: "Zadzwoń" }));
    const ws = FakeWebSocket.instances[0];
    expect(ws).toBeDefined();
    if (!ws) throw new Error("expected websocket");

    ws.emitMessage('{"type":"ready","conversation_id":"conv_filler"}');
    await screen.findByText(/conv_filler/);

    ws.emitMessage('{"type":"transcript","text":"Ile kosztuje karta?","confidence":0.9}');
    ws.emitMessage('{"type":"filler","text":"Chwileczkę, sprawdzam."}');

    expect(await screen.findByRole("status")).toHaveTextContent("Chwileczkę, sprawdzam.");
    const log = screen.getByRole("list", { name: /Transkrypt głosu/i });
    expect(log).toHaveTextContent("Chwileczkę, sprawdzam.");
  });

  it("przy braku urządzenia prosi o podłączenie mikrofonu", async () => {
    vi.mocked(navigator.mediaDevices.getUserMedia).mockRejectedValueOnce(
      new DOMException("missing", "NotFoundError"),
    );
    render(<VoiceCall />);
    await userEvent.click(screen.getByRole("button", { name: "Zadzwoń" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Podłącz mikrofon/);
    expect(FakeWebSocket.instances).toHaveLength(0);
  });

  it("przy braku zgody na mikrofon pokazuje błąd dostępny", async () => {
    vi.mocked(navigator.mediaDevices.getUserMedia).mockRejectedValueOnce(
      new DOMException("denied", "NotAllowedError"),
    );
    const user = userEvent.setup();
    render(<VoiceCall />);
    await user.click(screen.getByRole("button", { name: "Zadzwoń" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Brak zgody na mikrofon/);
    expect(FakeWebSocket.instances).toHaveLength(0);
  });
});

describe("VoiceCall: ręczne ID głosu ElevenLabs", () => {
  const GOOD = "G".repeat(20);
  const MISSING = "M".repeat(20);
  let puts: Array<Record<string, unknown>> = [];
  let checked: string[] = [];
  let sent: string[] = [];

  beforeEach(() => {
    puts = [];
    checked = [];
    sent = [];
    // biome-ignore lint/suspicious/noDocumentCookie: CSRF testowy
    document.cookie = "sb_csrf=test-csrf; path=/";
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/v1/voice/voices")) {
          return Response.json({ source: "elevenlabs", voices: [] });
        }
        if (url.includes("/v1/voice/voices/")) {
          const id = url.split("/").pop() as string;
          checked.push(id);
          return id === GOOD
            ? Response.json({
                id,
                name: "Nova",
                language: "pl",
                preview_url: null,
              })
            : Response.json({ detail: { code: "voice_not_found" } }, { status: 404 });
        }
        if (url.endsWith("/v1/bot-profiles")) {
          return Response.json({
            profiles: [{ id: "prof_formal", name: "Bank formalny", default: true }],
            default_profile_id: "prof_formal",
          });
        }
        if (url.endsWith("/v1/me/voice-settings")) {
          if (init?.method === "PUT") puts.push(JSON.parse(String(init.body)));
          return Response.json(
            puts.at(-1) ?? {
              profile_id: null,
              elevenlabs_voice_id: null,
              speech_rate: null,
            },
          );
        }
        return new Response("{}", { status: 404 });
      }),
    );
    vi.stubGlobal(
      "WebSocket",
      class {
        static OPEN = 1;
        static CONNECTING = 0;
        readyState = 1;
        onopen: (() => void) | null = null;
        constructor() {
          queueMicrotask(() => this.onopen?.());
        }
        send(data: unknown) {
          if (typeof data === "string") sent.push(data);
        }
        close() {}
      },
    );
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [] })) },
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  async function typeId(value: string) {
    const user = userEvent.setup();
    render(<VoiceCall />);
    const field = await screen.findByLabelText("ID głosu ElevenLabs");
    await user.type(field, value);
    return { user, field };
  }

  const save = () => screen.getByRole("button", { name: "Zapisz jako domyślne dla konta" });
  const call = () => screen.getByRole("button", { name: "Zadzwoń" });

  it("istniejące ID: nazwa głosu, użycie w tej rozmowie bez zapisu na koncie", async () => {
    const { user } = await typeId(GOOD);
    expect(await screen.findByText("Znaleziono głos: Nova")).toBeInTheDocument();
    await waitFor(() => expect(call()).toBeEnabled());
    await user.click(call());
    await waitFor(() => expect(sent.length).toBeGreaterThan(0));
    expect(JSON.parse(sent[0])).toMatchObject({ elevenlabs_voice_id: GOOD });
    expect(JSON.parse(sent[0])).not.toHaveProperty("speech_rate");
    expect(puts).toEqual([]);
  });

  it("istniejące ID: zapis jako domyślne dla konta", async () => {
    const { user } = await typeId(GOOD);
    await screen.findByText("Znaleziono głos: Nova");
    await waitFor(() => expect(save()).toBeEnabled());
    await user.click(save());
    await waitFor(() => expect(puts).toHaveLength(1));
    expect(puts[0]).toMatchObject({ elevenlabs_voice_id: GOOD });
  });

  it("nieistniejące ID: czytelny błąd, brak zapisu i rozmowy; Przywróć domyślne odblokowuje", async () => {
    const { user, field } = await typeId(MISSING);
    expect(await screen.findByText(/Nie ma głosu o tym ID/)).toBeInTheDocument();
    expect(field).toBeInvalid();
    // Komunikat pod polem pojawia się chwilę przed aktualizacją przycisków.
    await waitFor(() => expect(call()).toHaveAccessibleDescription(/Nie ma głosu o tym ID/));
    expect(call()).toBeDisabled();
    expect(save()).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Przywróć domyślne" }));
    expect(field).toHaveValue("");
    await waitFor(() => expect(call()).toBeEnabled());
  });

  it.each(["abc", "has_underscore_123", "../../v1/user-000"])(
    "zły format %s: błąd bez pytania serwera",
    async (value) => {
      await typeId(value);
      expect(await screen.findByText(/10–40 liter i cyfr/)).toBeInTheDocument();
      expect(save()).toBeDisabled();
      expect(checked).toEqual([]);
    },
  );
});
