import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { App } from "./App";

it.each([true, false])("requires password change before chat (session=%s)", async (existing) => {
  const user = userEvent.setup();
  const me = { id: "temporary", login: "temporary", role: "admin", must_change_password: true };
  const requests: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      requests.push(url);
      if (url.endsWith("/v1/me"))
        return existing ? Response.json(me) : new Response(null, { status: 401 });
      if (url.endsWith("/v1/auth/login")) return Response.json(me);
      if (url.endsWith("/v1/auth/password"))
        return Response.json({ ...me, must_change_password: false });
      if (url.endsWith("/v1/personas"))
        return Response.json({ personas: [], default_persona_id: "pers_lena" });
      return Response.json({ conversation_id: "c1", greeting: "Dzień dobry" }, { status: 201 });
    }),
  );
  render(<App />);
  if (!existing) {
    await user.type(await screen.findByLabelText("Login"), "temporary");
    await user.type(screen.getByLabelText("Hasło", { exact: true }), "temporary-pass12");
    await user.click(screen.getByRole("button", { name: "Zaloguj się" }));
  }
  expect(await screen.findByRole("heading", { name: "Zmień hasło" })).toBeInTheDocument();
  expect(screen.getByText(/musisz zmienić hasło/i)).toBeInTheDocument();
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
