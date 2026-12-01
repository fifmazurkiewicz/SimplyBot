import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { App } from "./App";

const TEMP_ME = {
  id: "temporary",
  login: "temporary",
  role: "admin" as const,
  must_change_password: true,
};

function stubAuth(handlers: {
  password?: (init?: RequestInit) => Response | Promise<Response>;
  existingSession?: boolean;
}) {
  const requests: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      requests.push(url);
      if (url.endsWith("/v1/me"))
        return handlers.existingSession === false
          ? new Response(null, { status: 401 })
          : Response.json(TEMP_ME);
      if (url.endsWith("/v1/auth/login")) return Response.json(TEMP_ME);
      if (url.endsWith("/v1/auth/password")) {
        if (handlers.password) return handlers.password(init);
        return Response.json({ ...TEMP_ME, must_change_password: false });
      }
      if (url.endsWith("/v1/admin/settings/prompts")) {
        return Response.json({
          text: "DEFAULT TEXT PROMPT",
          voice: "DEFAULT VOICE PROMPT",
          text_is_custom: false,
          voice_is_custom: false,
          defaults: { text: "DEFAULT TEXT PROMPT", voice: "DEFAULT VOICE PROMPT" },
        });
      }
      if (url.endsWith("/v1/admin/settings/bot-profiles")) {
        return Response.json({
          profiles: [
            {
              id: "prof_formal",
              name: "Bank formalny",
              elevenlabs_voice_id: "",
              speech_rate: 0.95,
              voice_prompt: null,
              default: true,
            },
          ],
        });
      }
      if (url.endsWith("/v1/personas"))
        return Response.json({ personas: [], default_persona_id: "pers_lena" });
      if (url.endsWith("/v1/bot-profiles")) {
        return Response.json({
          profiles: [{ id: "prof_formal", name: "Bank formalny", default: true }],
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
      return Response.json({ conversation_id: "c1", greeting: "Dzień dobry" }, { status: 201 });
    }),
  );
  return requests;
}

it.each([true, false])("requires password change before chat (session=%s)", async (existing) => {
  const user = userEvent.setup();
  const requests = stubAuth({ existingSession: existing });
  render(<App />);
  if (!existing) {
    await user.type(await screen.findByLabelText("Login"), "temporary");
    await user.type(screen.getByLabelText("Hasło", { exact: true }), "temporary-pass12");
    await user.click(screen.getByRole("button", { name: "Zaloguj się" }));
  }
  expect(await screen.findByRole("heading", { name: "Zmień hasło" })).toBeInTheDocument();
  expect(screen.getByText(/musisz zmienić hasło/i)).toBeInTheDocument();
  expect(screen.getByText(/minimum 12 znaków/i)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Wróć do czatu" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: /^Czat$/ })).toBeDisabled();
  expect(requests.some((url) => url.endsWith("/v1/conversations"))).toBe(false);
  await user.type(screen.getByLabelText("Obecne hasło"), "temporary-pass12");
  await user.type(screen.getByLabelText("Nowe hasło"), "fresh-password12");
  await user.click(screen.getByRole("button", { name: "Zapisz hasło" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Hasło zmienione."));
  await user.click(screen.getByRole("button", { name: "Wróć do czatu" }));
  expect(await screen.findByRole("log")).toBeInTheDocument();
});

it("słabe nowe hasło pokazuje komunikat polityki ≥12", async () => {
  const user = userEvent.setup();
  stubAuth({
    password: () =>
      Response.json(
        { detail: { error: { code: "weak_password", message: "za krótkie" } } },
        { status: 422 },
      ),
  });
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Zmień hasło" })).toBeInTheDocument();
  await user.type(screen.getByLabelText("Obecne hasło"), "temporary-pass12");
  await user.type(screen.getByLabelText("Nowe hasło"), "fresh-password12");
  await user.click(screen.getByRole("button", { name: "Zapisz hasło" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/hasło nie spełnia wymagań/i);
});

it("złe obecne hasło pokazuje czytelny komunikat", async () => {
  const user = userEvent.setup();
  stubAuth({
    password: () =>
      Response.json({ detail: { error: { code: "invalid_credentials" } } }, { status: 401 }),
  });
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Zmień hasło" })).toBeInTheDocument();
  const current = screen.getByLabelText("Obecne hasło");
  await user.type(current, "wrong-password12");
  await user.type(screen.getByLabelText("Nowe hasło"), "fresh-password12");
  await user.click(screen.getByRole("button", { name: "Zapisz hasło" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/obecne hasło jest nieprawidłowe/i);
  expect(current).toHaveAttribute("aria-invalid", "true");
  expect(current).toHaveFocus();
});

it("Zapisz hasło ma aria-busy i blokuje pola podczas zapisu", async () => {
  const user = userEvent.setup();
  let finish!: () => void;
  const gate = new Promise<void>((resolve) => {
    finish = resolve;
  });
  stubAuth({
    password: async () => {
      await gate;
      return Response.json({ ...TEMP_ME, must_change_password: false });
    },
  });
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Zmień hasło" })).toBeInTheDocument();
  await user.type(screen.getByLabelText("Obecne hasło"), "temporary-pass12");
  await user.type(screen.getByLabelText("Nowe hasło"), "fresh-password12");
  await user.click(screen.getByRole("button", { name: "Zapisz hasło" }));
  const busy = await screen.findByRole("button", { name: "Zapisywanie…" });
  expect(busy).toBeDisabled();
  expect(busy).toHaveAttribute("aria-busy", "true");
  expect(screen.getByLabelText("Obecne hasło")).toBeDisabled();
  expect(screen.getByLabelText("Nowe hasło")).toBeDisabled();
  finish();
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Hasło zmienione."));
  expect(screen.getByLabelText("Obecne hasło")).not.toBeDisabled();
});

it("pisanie w Ustawieniach czyści alert błędu zmiany hasła", async () => {
  const user = userEvent.setup();
  stubAuth({
    password: () =>
      Response.json({ detail: { error: { code: "invalid_credentials" } } }, { status: 401 }),
  });
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Zmień hasło" })).toBeInTheDocument();
  await user.type(screen.getByLabelText("Obecne hasło"), "wrong-password12");
  await user.type(screen.getByLabelText("Nowe hasło"), "fresh-password12");
  await user.click(screen.getByRole("button", { name: "Zapisz hasło" }));
  expect(await screen.findByRole("alert")).toBeInTheDocument();
  await user.type(screen.getByLabelText("Obecne hasło"), "x");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("Pokaż/Ukryj działa osobno dla obecnego i nowego hasła", async () => {
  const user = userEvent.setup();
  stubAuth({});
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Zmień hasło" })).toBeInTheDocument();
  const current = screen.getByLabelText("Obecne hasło");
  const next = screen.getByLabelText("Nowe hasło");
  expect(current).toHaveAttribute("type", "password");
  expect(next).toHaveAttribute("type", "password");
  const [showCurrent, showNew] = screen.getAllByRole("button", { name: "Pokaż" });
  await user.click(showCurrent);
  expect(current).toHaveAttribute("type", "text");
  expect(next).toHaveAttribute("type", "password");
  await user.click(showNew);
  expect(next).toHaveAttribute("type", "text");
  await user.click(screen.getAllByRole("button", { name: "Ukryj" })[0]);
  expect(current).toHaveAttribute("type", "password");
});
