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
  it("bez sesji pokazuje formularz logowania zamiast czatu", async () => {
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER });
    render(<App />);

    expect(await screen.findByRole("button", { name: "Zaloguj się" })).toBeInTheDocument();
    expect(screen.getByLabelText("Login")).toBeInTheDocument();
    expect(screen.queryByRole("log")).not.toBeInTheDocument();
  });

  it("złe dane logowania pokazują błąd i nie otwierają czatu", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { initiallyAuthed: false, me: USER, loginStatus: 401 });
    render(<App />);

    await user.type(await screen.findByLabelText("Login"), "tester");
    await user.type(screen.getByLabelText("Hasło", { exact: true }), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Zaloguj się" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/nieprawidłowy login lub hasło/i);
    expect(screen.queryByRole("log")).not.toBeInTheDocument();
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
});
