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
    expect(
      await screen.findByText((_, el) => el?.classList.contains("user-login") === true),
    ).toHaveTextContent("admin");

    await user.type(screen.getByLabelText("Login"), "ola");
    await user.type(screen.getByLabelText("Hasło tymczasowe"), "ola-password-12");
    await user.click(screen.getByRole("button", { name: "Utwórz konto" }));

    expect(await screen.findByText(/konto utworzone/i)).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Lista kont" })).toBeInTheDocument();
    expect(screen.getByLabelText("Login")).toHaveFocus();
    await waitFor(() => {
      const createCall = fetchMock.mock.calls.find(
        ([url, init]) =>
          String(url).endsWith("/v1/accounts") &&
          String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST",
      );
      expect(createCall).toBeTruthy();
      const body = JSON.parse(String((createCall?.[1] as RequestInit | undefined)?.body));
      expect(body).toMatchObject({ login: "ola", role: "user" });
    });
  });

  it("Utwórz konto ma aria-busy podczas tworzenia", async () => {
    const user = userEvent.setup();
    let finishCreate!: () => void;
    const createGate = new Promise<void>((resolve) => {
      finishCreate = resolve;
    });
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (
        url.endsWith("/v1/accounts") &&
        String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST"
      ) {
        await createGate;
        return Response.json(
          { id: "new1", login: "ola", role: "user", must_change_password: true },
          { status: 201 },
        );
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Użytkownicy" }));
    await user.type(screen.getByLabelText("Login"), "ola");
    await user.type(screen.getByLabelText("Hasło tymczasowe"), "ola-password-12");
    const submit = screen.getByRole("button", { name: "Utwórz konto" });
    expect(submit).not.toHaveAttribute("aria-busy");
    await user.click(submit);
    const busy = await screen.findByRole("button", { name: "Tworzenie…" });
    expect(busy).toBeDisabled();
    expect(busy).toHaveAttribute("aria-busy", "true");
    expect(screen.getByLabelText("Login")).toBeDisabled();
    expect(screen.getByLabelText("Hasło tymczasowe")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Pokaż" })).toBeDisabled();
    finishCreate();
    expect(await screen.findByText(/konto utworzone/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Utwórz konto" })).not.toHaveAttribute("aria-busy");
    expect(screen.getByLabelText("Login")).not.toBeDisabled();
  });

  it("pisanie w formularzu czyści alert błędu tworzenia", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (
        url.endsWith("/v1/accounts") &&
        String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST"
      ) {
        return Response.json(
          { detail: { error: { code: "login_taken", message: "zajęty" } } },
          { status: 422 },
        );
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Użytkownicy" }));
    await user.type(screen.getByLabelText("Login"), "ola");
    await user.type(screen.getByLabelText("Hasło tymczasowe"), "ola-password-12");
    await user.click(screen.getByRole("button", { name: "Utwórz konto" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/login jest już zajęty/i);
    await user.type(screen.getByLabelText("Login"), "x");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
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

  it("Pokaż/Ukryj przełącza widoczność hasła tymczasowego", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { me: ADMIN });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Użytkownicy" }));

    const password = await screen.findByLabelText("Hasło tymczasowe");
    expect(password).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: "Pokaż" }));
    expect(password).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Ukryj" })).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByRole("button", { name: "Ukryj" }));
    expect(password).toHaveAttribute("type", "password");
  });

  it("słabe hasło z API pokazuje komunikat polityki ≥12", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (
        url.endsWith("/v1/accounts") &&
        String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST"
      ) {
        return Response.json(
          {
            detail: {
              error: { code: "weak_password", message: "hasło musi mieć co najmniej 12 znaków" },
            },
          },
          { status: 422 },
        );
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Użytkownicy" }));
    expect(await screen.findByText(/minimum 12 znaków/i)).toBeInTheDocument();
    const login = screen.getByLabelText("Login");
    const password = screen.getByLabelText("Hasło tymczasowe");
    await user.type(login, "ola");
    await user.type(password, "ola-password-12");
    await user.click(screen.getByRole("button", { name: "Utwórz konto" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/hasło nie spełnia wymagań/i);
    expect(login).toHaveAttribute("aria-invalid", "true");
    expect(password).toHaveAttribute("aria-invalid", "true");
    expect(login.getAttribute("aria-describedby") ?? "").toContain("new-account-error");
    expect(password.getAttribute("aria-describedby") ?? "").toContain("new-account-error");
    expect(login).toHaveFocus();
    await user.type(login, "x");
    expect(login).not.toHaveAttribute("aria-invalid");
    expect(password).not.toHaveAttribute("aria-invalid");
  });
});
