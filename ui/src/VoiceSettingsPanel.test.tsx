import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VoiceSettingsPanel } from "./VoiceSettingsPanel";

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
    await user.type(screen.getByLabelText("ElevenLabs voice ID"), "voice_pl_1");
    await user.type(screen.getByLabelText("Tempo mowy"), "1.1");
    await user.click(screen.getByRole("button", { name: "Zapisz głos" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Ustawienia głosu zapisane.");
    expect(getStored()).toEqual({
      profile_id: "prof_casual",
      elevenlabs_voice_id: "voice_pl_1",
      speech_rate: 1.1,
      voice_mode: "chained_elevenlabs",
    });
  });

  it("D-109: domyślnie chained; wybór Gemini Live jest zapisywany i wczytywany", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi();
    const { unmount } = render(<VoiceSettingsPanel />);

    expect(await screen.findByRole("radio", { name: /Chained ElevenLabs/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /Gemini Live/ })).not.toBeChecked();
    await user.click(screen.getByRole("radio", { name: /Gemini Live/ }));
    await user.click(screen.getByRole("button", { name: "Zapisz głos" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Ustawienia głosu zapisane.");
    expect(getStored().voice_mode).toBe("gemini_live");

    unmount();
    render(<VoiceSettingsPanel />);
    expect(await screen.findByRole("radio", { name: /Gemini Live/ })).toBeChecked();
  });

  it("Przywróć domyślne wraca do trybu chained", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi({ voice_mode: "gemini_live" });
    render(<VoiceSettingsPanel />);
    expect(await screen.findByRole("radio", { name: /Gemini Live/ })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Przywróć domyślne" }));
    await waitFor(() => expect(getStored().voice_mode).toBe("chained_elevenlabs"));
    expect(screen.getByRole("radio", { name: /Chained ElevenLabs/ })).toBeChecked();
  });

  it("Przywróć domyślne czyści nadpisania konta", async () => {
    const user = userEvent.setup();
    const { getStored } = stubVoiceApi({
      profile_id: "prof_casual",
      elevenlabs_voice_id: "old",
      speech_rate: 1.2,
    });
    render(<VoiceSettingsPanel />);

    await screen.findByDisplayValue("old");
    await user.click(screen.getByRole("button", { name: "Przywróć domyślne" }));
    await waitFor(() =>
      expect(getStored()).toEqual({
        profile_id: null,
        elevenlabs_voice_id: null,
        speech_rate: null,
        voice_mode: "chained_elevenlabs",
      }),
    );
    expect(screen.getByLabelText("ElevenLabs voice ID")).toHaveValue("");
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

  it("F5: tempo poza zakresem blokuje zapis z komunikatem", async () => {
    const user = userEvent.setup();
    const { fetchMock } = stubVoiceApi();
    render(<VoiceSettingsPanel />);
    await screen.findByRole("heading", { name: "Głos" });
    await user.type(screen.getByLabelText("Tempo mowy"), "9");
    await user.click(screen.getByRole("button", { name: "Zapisz głos" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Tempo mowy musi być liczbą/);
    expect(
      fetchMock.mock.calls.some(
        ([url, init]) =>
          String(url).endsWith("/v1/me/voice-settings") &&
          String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "PUT",
      ),
    ).toBe(false);
  });
});
