import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { fakeBotCore, sse, type TestMe } from "./test/fakeServer";

const ADMIN: TestMe = {
  id: "a1",
  login: "admin",
  role: "admin",
  must_change_password: false,
};

describe("Użytkownicy (admin)", () => {
  it("lista kont i tworzenie użytkownika", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Użytkownicy" }));
    expect(await screen.findByRole("heading", { name: "Użytkownicy" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Nowe konto" })).toBeInTheDocument();
    expect(await screen.findByText((_, el) => el?.classList.contains("user-login") === true)).toHaveTextContent(
      "admin",
    );

    await user.type(screen.getByLabelText("Login"), "ola");
    await user.type(screen.getByLabelText("Hasło tymczasowe"), "ola-password-12");
    await user.click(screen.getByRole("button", { name: "Utwórz konto" }));

    expect(await screen.findByText(/konto utworzone/i)).toBeInTheDocument();
    await waitFor(() => {
      const createCall = fetchMock.mock.calls.find(
        ([url, init]) =>
          String(url).endsWith("/v1/accounts") &&
          String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST",
      );
      expect(createCall).toBeTruthy();
      const body = JSON.parse(String((createCall![1] as RequestInit).body));
      expect(body).toMatchObject({ login: "ola", role: "user" });
    });
  });

  it("sesja wygasła wraca do logowania", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { me: ADMIN });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/v1/me")) return Response.json(ADMIN);
        if (url.endsWith("/v1/accounts")) {
          return new Response(null, { status: 401 });
        }
        return new Response(null, { status: 404 });
      }),
    );
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Użytkownicy" }));
    expect(await screen.findByRole("button", { name: "Zaloguj się" })).toBeInTheDocument();
  });
});
