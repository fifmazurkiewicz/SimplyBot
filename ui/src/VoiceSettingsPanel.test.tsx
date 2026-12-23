import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VoiceSettingsPanel } from "./VoiceSettingsPanel";

const NO_LIVE = {
  voice_name: null,
  language_code: null,
  silence_ms: null,
  start_sensitivity: null,
  end_sensitivity: null,
  pace: null,
};

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubVoiceApi(initial?: {
  profile_id?: string | null;
  elevenlabs_voice_id?: string | null;
  speech_rate?: number | null;
  voice_mode?: "chained_elevenlabs" | "gemini_live";
}) {
  let stored = {
    profile_id: initial?.profile_id ?? null,
    elevenlabs_voice_id: initial?.elevenlabs_voice_id ?? null,
    speech_rate: initial?.speech_rate ?? null,
    voice_mode: initial?.voice_mode ?? "chained_elevenlabs",
  };
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/v1/voice/voices")) {
      return Response.json({
        source: "elevenlabs",
        voices: [
          { id: "voice_pl_1", name: "Zofia", language: "pl", preview_url: "https://x/p.mp3" },
          { id: "voice_en_1", name: "Adam", language: "en", preview_url: null },
        ],
      });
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
    if (url.endsWith("/v1/bot-profiles")) {
      return Response.json({
        profiles: [
          {
            id: "prof_formal",
            name: "Bank formalny",
            default: true,
            elevenlabs_voice_id: "voice_en_1",
            speech_rate: 1.2,
          },
          { id: "prof_casual", name: "Bank swobodny", default: false },
        ],
        default_profile_id: "prof_formal",
      });
    }
    if (url.endsWith("/v1/me/voice-settings")) {
      const method = (init?.method ?? "GET").toUpperCase();
      if (method === "DELETE") {
        stored = {
          profile_id: null,
          elevenlabs_voice_id: null,
          speech_rate: null,
          voice_mode: "chained_elevenlabs",
        };
        return new Response(null, { status: 204 });
      }
      if (method === "PUT") {
        stored = JSON.parse(String(init?.body)) as typeof stored;
        return Response.json(stored);
      }
      return Response.json(stored);
    }
    throw new Error(`unexpected fetch: ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, getStored: () => stored };
}

describe("VoiceSettingsPanel F3", () => {
  it("zapisuje profil, voice ID i tempo pod Zadzwoń", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi();
    render(<VoiceSettingsPanel />);

    expect(await screen.findByRole("heading", { name: "Głos" })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Profil bota"), "prof_casual");
    await user.selectOptions(await screen.findByLabelText("Głos"), "voice_pl_1");
    fireEvent.change(screen.getByLabelText(/Tempo mowy/), { target: { value: "1.1" } });
    await user.click(screen.getByRole("button", { name: "Zapisz głos" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Ustawienia głosu zapisane.");
    expect(getStored()).toEqual({
      profile_id: "prof_casual",
      elevenlabs_voice_id: "voice_pl_1",
      speech_rate: 1.1,
      voice_mode: "chained_elevenlabs",
      live: NO_LIVE,
    });
  });

  it("D-109: domyślnie chained; wybór Gemini Live jest zapisywany i wczytywany", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi();
    const { unmount } = render(<VoiceSettingsPanel />);

    expect(await screen.findByRole("radio", { name: /ElevenLabs/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /Gemini Live/ })).not.toBeChecked();
    await user.click(screen.getByRole("radio", { name: /Gemini Live/ }));
    await user.click(screen.getByRole("button", { name: "Zapisz głos" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Ustawienia głosu zapisane.");
    expect(getStored().voice_mode).toBe("gemini_live");

    unmount();
    render(<VoiceSettingsPanel />);
    expect(await screen.findByRole("radio", { name: /Gemini Live/ })).toBeChecked();
  });

  it("D-127: kontrolki zależą od trybu i zapisują wybór Gemini Live per konto", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi();
    render(<VoiceSettingsPanel />);

    expect(await screen.findByLabelText("Głos")).toBeInTheDocument();
    expect(screen.queryByLabelText("Głos Gemini Live")).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: /Gemini Live/ }));
    await user.selectOptions(await screen.findByLabelText("Głos Gemini Live"), "Kore");
    fireEvent.change(screen.getByLabelText(/Jak długo czekać/), { target: { value: "1200" } });
    await user.selectOptions(screen.getByLabelText("Tempo mowy bota"), "slow");
    expect(screen.queryByLabelText("Głos")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zapisz głos" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Ustawienia głosu zapisane.");
    expect(getStored()).toMatchObject({
      voice_mode: "gemini_live",
      live: { ...NO_LIVE, voice_name: "Kore", silence_ms: 1200, pace: "slow" },
    });
  });

  it("D-127: zapis nie niesie modelu, instrukcji ani narzędzi", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi({ voice_mode: "gemini_live" });
    render(<VoiceSettingsPanel />);
    await user.selectOptions(await screen.findByLabelText("Głos Gemini Live"), "Kore");
    await user.click(screen.getByRole("button", { name: "Zapisz głos" }));
    await screen.findByRole("status");
    expect(Object.keys((getStored() as unknown as { live: object }).live).sort()).toEqual(
      Object.keys(NO_LIVE).sort(),
    );
    expect(JSON.stringify(getStored())).not.toMatch(/model|instruction|tools/i);
  });

  it("Przywróć domyślne wraca do trybu chained", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi({ voice_mode: "gemini_live" });
    render(<VoiceSettingsPanel />);
    expect(await screen.findByRole("radio", { name: /Gemini Live/ })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Przywróć domyślne" }));
    await waitFor(() => expect(getStored().voice_mode).toBe("chained_elevenlabs"));
    expect(screen.getByRole("radio", { name: /ElevenLabs/ })).toBeChecked();
  });

  it("Przywróć domyślne czyści nadpisania konta", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi({
      profile_id: "prof_casual",
      elevenlabs_voice_id: "old",
      speech_rate: 1.2,
    });
    render(<VoiceSettingsPanel />);

    await screen.findByRole("option", { name: "Własny głos (old)" });
    await user.click(screen.getByRole("button", { name: "Przywróć domyślne" }));
    await waitFor(() =>
      expect(getStored()).toEqual({
        profile_id: null,
        elevenlabs_voice_id: null,
        speech_rate: null,
        voice_mode: "chained_elevenlabs",
      }),
    );
    expect(screen.getByLabelText("Głos")).toHaveValue("");
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Przywrócono domyślne ustawienia głosu.",
    );
  });

  it("F5: błąd GET pokazuje alert zamiast cichego formularza", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/v1/bot-profiles")) {
          return Response.json({
            profiles: [{ id: "prof_formal", name: "Bank formalny", default: true }],
            default_profile_id: "prof_formal",
          });
        }
        if (url.endsWith("/v1/me/voice-settings")) {
          return new Response("{}", { status: 500 });
        }
        throw new Error(`unexpected fetch: ${url}`);
      }),
    );
    render(<VoiceSettingsPanel />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Nie udało się wczytać ustawień głosu.",
    );
    expect(screen.queryByRole("button", { name: "Zapisz głos" })).not.toBeInTheDocument();
  });

  it("SB-voice-settings-ux: lista głosów, odsłuch próbki i przywracanie z profilu", async () => {
    const user = userEvent.setup();
    const play = vi.fn(async () => undefined);
    const pause = vi.fn();
    const urls: string[] = [];
    vi.stubGlobal(
      "Audio",
      class {
        onended: (() => void) | null = null;
        onerror: (() => void) | null = null;
        constructor(url: string) {
          urls.push(url);
        }
        play = play;
        pause = pause;
      },
    );
    const { getStored } = stubVoiceApi({ elevenlabs_voice_id: "voice_pl_1", speech_rate: 1.5 });
    render(<VoiceSettingsPanel />);

    const select = await screen.findByLabelText("Głos");
    await screen.findByRole("option", { name: "Zofia · pl" });
    expect(select).toHaveValue("voice_pl_1");
    expect(screen.getByLabelText(/Tempo mowy/)).toHaveValue("1.5");
    await user.click(screen.getByRole("button", { name: "Odsłuchaj" }));
    expect(urls).toEqual(["https://x/p.mp3"]);
    expect(play).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Zatrzymaj" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zatrzymaj" }));
    expect(pause).toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Przywróć z profilu" }));
    expect(select).toHaveValue("");
    expect(screen.getByLabelText(/Tempo mowy/)).toHaveValue("1.2");
    expect(screen.getByText("z profilu")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zapisz głos" }));
    await screen.findByRole("status");
    expect(getStored()).toMatchObject({ elevenlabs_voice_id: null, speech_rate: null });
  });

  it("SB-voice-ux: powód wyłączonego odsłuchu i opisy trybów są widoczne; własne ID otwiera się samo", async () => {
    stubVoiceApi({ elevenlabs_voice_id: "voice_en_1" });
    const { unmount } = render(<VoiceSettingsPanel />);
    await screen.findByRole("option", { name: "Adam · en" });
    expect(screen.getByRole("button", { name: "Odsłuchaj" })).toBeDisabled();
    expect(screen.getByText("Dla tego głosu nie ma próbki do odsłuchu.")).toBeInTheDocument();
    expect(
      screen.getByText(/Dźwięk i treść rozmowy trafiają bezpośrednio do Google/),
    ).toBeVisible();
    expect(
      screen.getByText("Własne ID głosu z biblioteki ElevenLabs").closest("details"),
    ).not.toHaveAttribute("open");
    unmount();

    stubVoiceApi({ elevenlabs_voice_id: "voice_custom_9" });
    render(<VoiceSettingsPanel />);
    await screen.findByRole("option", { name: "Zofia · pl" });
    expect(
      screen.getByText("Własne ID głosu z biblioteki ElevenLabs").closest("details"),
    ).toHaveAttribute("open");
  });

  it.each([401, 403, 502])(
    "SB-voices-401: status %s listy głosów nie wylogowuje i zostawia ręczny fallback",
    async (status) => {
      const user = userEvent.setup();
      const onSessionExpired = vi.fn();
      const { fetchMock } = stubVoiceApi();
      const original = fetchMock.getMockImplementation();
      fetchMock.mockImplementation(async (input, init) =>
        String(input).includes("/v1/voice/voices")
          ? new Response("{}", { status })
          : (original as NonNullable<typeof original>)(input, init),
      );
      render(<VoiceSettingsPanel onSessionExpired={onSessionExpired} />);
      expect(await screen.findByText(/Nie udało się wczytać listy głosów/)).toBeInTheDocument();
      expect(onSessionExpired).not.toHaveBeenCalled();
      const manual = screen.getByLabelText("ID głosu ElevenLabs");
      await user.clear(manual);
      await user.type(manual, "manualVoice01");
      expect(manual).toHaveValue("manualVoice01");
      expect(screen.getByRole("button", { name: "Odsłuchaj" })).toBeDisabled();
      // Lista i weryfikacja niedostępne: ostrzegamy, ale nie blokujemy zapisu.
      expect(await screen.findByText(/Sprawdzimy je przy połączeniu/)).toBeInTheDocument();
      await waitFor(() =>
        expect(screen.getByRole("button", { name: "Zapisz głos" })).toBeEnabled(),
      );
    },
  );

  it("SB-voices-401: 401 z bot-core nadal wygasza sesję", async () => {
    const onSessionExpired = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/v1/bot-profiles")) return new Response(null, { status: 401 });
        throw new Error(`unexpected fetch: ${url}`);
      }),
    );

    render(<VoiceSettingsPanel onSessionExpired={onSessionExpired} />);

    await waitFor(() => expect(onSessionExpired).toHaveBeenCalledOnce());
  });
});
