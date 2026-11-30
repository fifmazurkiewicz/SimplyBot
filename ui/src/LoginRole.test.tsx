import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { fakeBotCore, GREETING, sse, type TestMe } from "./test/fakeServer";

const USER: TestMe = {
  id: "u1",
  login: "tester",
  role: "user",
  must_change_password: false,
};

const ADMIN: TestMe = {
  id: "a1",
  login: "admin",
  role: "admin",
  must_change_password: false,
};

describe("logowanie i role (CORE-14)", () => {
  it("na formularzu logowania fokus jest od razu w polu Login", async () => {
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER });
    render(<App />);

    const login = await screen.findByLabelText("Login");
    await waitFor(() => expect(login).toHaveFocus());
  });

  it("po udanym logowaniu fokus trafia do pola wiadomości (formularz znika)", async () => {
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER });
    render(<App />);
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Login"), "tester");
    await user.type(screen.getByLabelText("Hasło"), "haslo-testowe-12");
    await user.keyboard("{Enter}");

    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(input).not.toHaveAttribute("readonly"));
    await waitFor(() => expect(input).toHaveFocus());
  });

  it("na ekranie logowania tytuł strony to logowanie", async () => {
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER });
    render(<App />);

    await screen.findByLabelText("Login");
    expect(document.title).toBe("SimplyBot — logowanie");
  });

  it("bez sesji pokazuje formularz logowania zamiast czatu", async () => {
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER });
    render(<App />);

    expect(await screen.findByRole("button", { name: "Zaloguj się" })).toBeInTheDocument();
    expect(screen.getByLabelText("Login")).toBeInTheDocument();
    expect(screen.queryByRole("log")).not.toBeInTheDocument();
  });

  it("skip link prowadzi do #main-content", async () => {
    fakeBotCore([() => sse("")], { me: USER });
    render(<App />);

    const skip = await screen.findByRole("link", { name: /przejdź do treści/i });
    expect(skip).toHaveAttribute("href", "#main-content");
    const main = document.getElementById("main-content");
    expect(main).toHaveAttribute("tabIndex", "-1");
    main?.focus();
    expect(main).toHaveFocus();
  });

  it("Escape czyści formularz logowania i alert", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER, loginStatus: 401 });
    render(<App />);

    const login = await screen.findByLabelText("Login");
    const password = screen.getByLabelText("Hasło", { exact: true });
    await user.type(login, "tester");
    await user.type(password, "wrong-password");
    await user.click(screen.getByRole("button", { name: "Zaloguj się" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(login).toHaveValue("");
    expect(password).toHaveValue("");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(login).toHaveFocus();
  });

  it("złe dane logowania pokazują błąd i nie otwierają czatu", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER, loginStatus: 401 });
    render(<App />);

    const login = await screen.findByLabelText("Login");
    await user.type(login, "tester");
    await user.type(screen.getByLabelText("Hasło", { exact: true }), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Zaloguj się" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/nieprawidłowy login lub hasło/i);
    expect(screen.queryByRole("log")).not.toBeInTheDocument();
    expect(login).toHaveAttribute("aria-invalid", "true");
    expect(login).toHaveFocus();
  });

  it("pisanie po błędzie logowania czyści alert", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER, loginStatus: 401 });
    render(<App />);

    await user.type(await screen.findByLabelText("Login"), "tester");
    await user.type(screen.getByLabelText("Hasło", { exact: true }), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Zaloguj się" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Login"), "x");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Login")).not.toHaveAttribute("aria-invalid");
  });

  it("przycisk logowania jest zablokowany bez loginu lub hasła", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER });
    render(<App />);

    const submit = await screen.findByRole("button", { name: "Zaloguj się" });
    expect(submit).toBeDisabled();
    await user.type(screen.getByLabelText("Login"), "tester");
    expect(submit).toBeDisabled();
    await user.type(screen.getByLabelText("Hasło", { exact: true }), "x");
    expect(submit).toBeEnabled();
  });

  it("Pokaż/Ukryj przełącza widoczność hasła", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER });
    render(<App />);

    const password = await screen.findByLabelText("Hasło", { exact: true });
    expect(password).toHaveAttribute("type", "password");
    const toggle = screen.getByRole("button", { name: "Pokaż" });
    await user.click(toggle);
    expect(password).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Ukryj" })).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByRole("button", { name: "Ukryj" }));
    expect(password).toHaveAttribute("type", "password");
    expect(screen.getByRole("button", { name: "Pokaż" })).toHaveAttribute("aria-pressed", "false");
  });

  it("Ustawienia mają aria-current na ekranie ustawień", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { me: USER });
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Ustawienia" }));
    expect(await screen.findByRole("heading", { name: "Zmień hasło" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ustawienia" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("nawigacja ustawia fokus na nagłówku ekranu", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { me: ADMIN });
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Ustawienia" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Ustawienia" })).toHaveFocus());

    await user.click(screen.getByRole("button", { name: "Rozmowy" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Rozmowy" })).toHaveFocus());

    await user.click(screen.getByRole("button", { name: "Użytkownicy" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Użytkownicy" })).toHaveFocus());
  });

  it("udane logowanie otwiera czat z powitaniem", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER });
    render(<App />);

    await user.type(await screen.findByLabelText("Login"), "tester");
    await user.type(screen.getByLabelText("Hasło", { exact: true }), "correct-password12");
    await user.click(screen.getByRole("button", { name: "Zaloguj się" }));

    expect(await screen.findByRole("log")).toHaveTextContent(GREETING);
    expect(screen.getByText(/tester \(użytkownik\)/)).toBeInTheDocument();
    expect(screen.queryByText("Rozmowy")).not.toBeInTheDocument();
    expect(screen.queryByText("Użytkownicy")).not.toBeInTheDocument();
  });

  it("admin widzi Rozmowy i Użytkownicy; user nie", async () => {
    fakeBotCore([() => sse("")], { me: ADMIN });
    render(<App />);

    expect(await screen.findByText(/admin \(admin\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Rozmowy" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Użytkownicy" })).toBeInTheDocument();
  });

  it("wylogowanie wraca do formularza logowania", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { me: USER });
    render(<App />);

    expect(await screen.findByRole("log")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wyloguj" }));

    expect(await screen.findByRole("button", { name: "Zaloguj się" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("log")).not.toBeInTheDocument());
  });

  it("Wyloguj ma aria-busy podczas wylogowywania", async () => {
    const user = userEvent.setup();
    let finishLogout!: () => void;
    const logoutGate = new Promise<void>((resolve) => {
      finishLogout = resolve;
    });
    const fetchMock = fakeBotCore([() => sse("")], { me: USER });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      if (String(input).endsWith("/v1/auth/logout")) {
        await logoutGate;
        return new Response(null, { status: 204 });
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    expect(await screen.findByRole("log")).toBeInTheDocument();
    const logout = screen.getByRole("button", { name: "Wyloguj" });
    expect(logout).not.toHaveAttribute("aria-busy");
    await user.click(logout);
    const busy = await screen.findByRole("button", { name: "Wylogowywanie…" });
    expect(busy).toBeDisabled();
    expect(busy).toHaveAttribute("aria-busy", "true");
    finishLogout();
    expect(await screen.findByRole("button", { name: "Zaloguj się" })).toBeInTheDocument();
  });

  it("błąd wylogowania i tak wraca do logowania", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: USER });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      if (String(input).endsWith("/v1/auth/logout")) {
        return new Response(null, { status: 500 });
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);

    expect(await screen.findByRole("log")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wyloguj" }));
    expect(await screen.findByRole("button", { name: "Zaloguj się" })).toBeInTheDocument();
  });
});
