import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";
import {
  event,
  fakeBotCore,
  final,
  fixture,
  GREETING,
  openStream,
  sse,
  type TestMe,
} from "./test/fakeServer";
import { clickUserMenuItem } from "./test/userMenu";

const ADMIN_ME: TestMe = {
  id: "a1",
  login: "admin",
  role: "admin",
  must_change_password: false,
};

const QUESTION = "Ile kosztuje wypłata z bankomatu za granicą?";

async function log() {
  return within(await screen.findByRole("log"));
}

async function ask(text: string) {
  const user = userEvent.setup();
  const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
  await waitFor(() => expect(input).toBeEnabled());
  await user.type(input, text);
  await user.keyboard("{Enter}");
  return { user, input };
}

describe("czat SimplyBot", () => {
  it("U-1: po otwarciu pokazuje powitanie bota", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);

    render(<App />);

    expect(await (await log()).findByText(GREETING)).toBeInTheDocument();
  });

  it("U-2: odpowiada zdaniami z dokumentu i pokazuje źródło", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();

    await ask(QUESTION);

    expect((await log()).getByText(QUESTION)).toBeInTheDocument();
    expect(
      await (await log()).findByText(/kosztuje 3 procent wypłacanej kwoty/),
    ).toBeInTheDocument();
    const toggle = await (await log()).findByRole("button", { name: /Źródła \(1\)/ });
    expect((await log()).queryByRole("list", { name: "Źródła" })).toBeNull();
    await user.click(toggle);
    const sources = (await log()).getByRole("list", { name: "Źródła" });
    expect(sources.querySelector("cite")).toHaveTextContent(
      "Taryfa opłat i prowizji — Konto Proste (fikcyjna)",
    );
    expect(sources.querySelector(".sources-locator")).toHaveTextContent("Karty debetowe, poz. 4");
    // Zwykły user nie widzi linku do Debug (surowy JSON tylko w zakładce Debug).
    expect((await log()).queryByRole("button", { name: /zobacz w Debug/i })).toBeNull();
  });

  it("admin widzi link «zobacz w Debug» zamiast surowego JSON Raggera w Czacie", async () => {
    fakeBotCore(
      [
        () =>
          sse(
            event("sentence", { text: "Opłata wynosi trzy złote." }) +
              final({
                citations: [{ doc_id: "d1", title: "Taryfa", locator: "§1" }],
                ragger_response: {
                  trace_id: "rt-1",
                  query_class: "retrieve",
                  abstain: false,
                  results: [{ doc_id: "d1", title: "Taryfa", text: "3 PLN", score: 0.9 }],
                },
                knowledge_answer: { sentences: ["Opłata wynosi trzy złote."], sources: [0] },
              }),
          ),
      ],
      { me: { id: "a1", login: "admin", role: "admin", must_change_password: false } },
    );
    render(<App />);
    const user = userEvent.setup();
    await ask("Ile kosztuje BLIK?");
    expect(
      await (await log()).findByRole("button", { name: "zobacz w Debug" }),
    ).toBeInTheDocument();
    expect((await log()).queryByLabelText("JSON odpowiedzi Raggera")).toBeNull();
    expect((await log()).queryByRole("button", { name: /JSON Raggera/ })).toBeNull();
    await user.click((await log()).getByRole("button", { name: "zobacz w Debug" }));
    expect(await screen.findByRole("heading", { name: "Debug" })).toBeInTheDocument();
  });

  it("admin widzi «zobacz w Debug» także przy odpowiedzi bez Raggera (powtórka), nie przy powitaniu", async () => {
    fakeBotCore(
      [
        () =>
          sse(
            event("sentence", { text: "Jasne, powtarzam." }) +
              final({ ragger_response: null, route: "repeat" }),
          ),
      ],
      { me: ADMIN_ME },
    );
    render(<App />);
    await ask("powtórz?");
    expect(await (await log()).findByText("Jasne, powtarzam.")).toBeInTheDocument();
    expect(await (await log()).findAllByRole("button", { name: "zobacz w Debug" })).toHaveLength(1);
  });

  it("F14: wiele cytatów z final pokazuje się jako odnośniki pod turą", async () => {
    fakeBotCore([
      () =>
        sse(
          event("sentence", { text: "Są dwie reguły." }) +
            final({
              citations: [
                { doc_id: "a", title: "Dok A", locator: "§1" },
                { doc_id: "b", title: "Dok B", locator: "§2" },
              ],
            }),
        ),
    ]);
    render(<App />);
    const user = userEvent.setup();
    await ask("Ile to kosztuje?");
    const toggle = await (await log()).findByRole("button", { name: /Źródła \(2\)/ });
    await user.click(toggle);
    const sources = (await log()).getByRole("list", { name: "Źródła" });
    expect(within(sources).getByText("Dok A")).toBeInTheDocument();
    expect(within(sources).getByText("Dok B")).toBeInTheDocument();
    expect(sources).toHaveTextContent("§1");
    expect(sources).toHaveTextContent("§2");
  });

  it("F15: tylko jeden panel Źródeł otwarty naraz; nowa tura zwija", async () => {
    fakeBotCore([
      () =>
        sse(
          event("sentence", { text: "Pierwsza." }) +
            final({ citations: [{ doc_id: "a", title: "Dok A", locator: "§1" }] }),
        ),
      () =>
        sse(
          event("sentence", { text: "Druga." }) +
            final({ citations: [{ doc_id: "b", title: "Dok B", locator: "§2" }] }),
        ),
      () =>
        sse(
          event("sentence", { text: "Trzecia." }) +
            final({ citations: [{ doc_id: "c", title: "Dok C", locator: "§3" }] }),
        ),
    ]);
    render(<App />);
    const user = userEvent.setup();
    await ask("Pierwsze?");
    await ask("Drugie?");
    const toggles = await (await log()).findAllByRole("button", { name: /^Źródła \(1\)$/ });
    expect(toggles).toHaveLength(2);
    const [first, second] = toggles;
    await user.click(first as HTMLElement);
    expect(first).toHaveAttribute("aria-expanded", "true");
    expect((await log()).getByRole("list", { name: "Źródła" })).toHaveTextContent("Dok A");
    await user.click(second as HTMLElement);
    expect(first).toHaveAttribute("aria-expanded", "false");
    expect(second).toHaveAttribute("aria-expanded", "true");
    expect((await log()).getByRole("list", { name: "Źródła" })).toHaveTextContent("Dok B");
    await ask("Trzecie?");
    expect((await log()).queryByRole("list", { name: "Źródła" })).toBeNull();
    expect((await log()).getAllByRole("button", { name: /^Źródła \(1\)$/ })).toHaveLength(3);
  });

  it("F15: przycisk Źródła rozwija i zwija panel cytatów", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    await ask(QUESTION);
    const toggle = await (await log()).findByRole("button", { name: /Źródła \(\d+\)/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveAccessibleName(/Ukryj źródła \(\d+\)/);
    const sources = (await log()).getByRole("list", { name: "Źródła" });
    expect(sources).toHaveFocus();
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveAccessibleName(/Źródła \(\d+\)/);
    expect((await log()).queryByRole("list", { name: "Źródła" })).toBeNull();
  });

  it("U-3: fraza wypełniająca widać w trakcie i znika po odpowiedzi", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    fakeBotCore([
      () => {
        const encoder = new TextEncoder();
        return sse(
          new ReadableStream({
            async start(controller) {
              controller.enqueue(
                encoder.encode(event("filler", { text: "Chwileczkę, sprawdzam." })),
              );
              await gate;
              controller.enqueue(
                encoder.encode(event("sentence", { text: "Gotowe." }) + final({ route: "meta" })),
              );
              controller.close();
            },
          }),
        );
      },
    ]);
    render(<App />);

    await ask("Ile kosztuje karta?");

    expect(await screen.findByRole("status")).toHaveTextContent("Chwileczkę, sprawdzam.");
    release();
    expect(await (await log()).findByText("Gotowe.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  });

  it("podczas wysyłania bez fillera pokazuje status Piszę odpowiedź", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    fakeBotCore([
      () => {
        const encoder = new TextEncoder();
        return sse(
          new ReadableStream({
            async start(controller) {
              await gate;
              controller.enqueue(encoder.encode(event("sentence", { text: "OK." }) + final()));
              controller.close();
            },
          }),
        );
      },
    ]);
    render(<App />);
    await ask("Ile kosztuje karta?");
    expect(await screen.findByRole("status")).toHaveTextContent(/piszę odpowiedź/i);
    const input = screen.getByRole("textbox", { name: "Twoja wiadomość" });
    expect(screen.getByRole("button", { name: "Wysyłanie…" })).toBeDisabled();
    const restart = screen.getByRole("button", { name: "Nowa rozmowa" });
    expect(restart).toHaveAttribute("aria-disabled", "true");
    expect(restart).toHaveAttribute("aria-busy", "true");
    expect(input).toHaveAttribute("aria-busy", "true");
    expect(input).toHaveAttribute("placeholder", "Piszę odpowiedź…");
    expect(input.getAttribute("aria-describedby") ?? "").toContain("chat-status");
    expect(document.querySelector("form.composer")).toHaveAttribute("aria-busy", "true");
    expect(screen.queryByText(/\/2000$/)).not.toBeInTheDocument();
    release();
    expect(await (await log()).findByText("OK.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wyślij" })).toBeInTheDocument();
    expect(restart).not.toHaveAttribute("aria-disabled");
    expect(input).toHaveAttribute("placeholder", "Np. ile kosztuje wypłata z bankomatu?");
    expect(screen.getByText("0/2000")).toBeInTheDocument();
    expect(document.querySelector("form.composer")).not.toHaveAttribute("aria-busy");
  });

  it("podczas łączenia pokazuje Łączę… i busy na composerze / logu", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    fakeBotCore([], {
      start: async () => {
        await gate;
        return Response.json({ conversation_id: "c1", greeting: GREETING }, { status: 201 });
      },
    });
    render(<App />);
    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    expect(await screen.findByRole("status")).toHaveTextContent(/łączę z simplybotem/i);
    const send = screen.getByRole("button", { name: "Łączę…" });
    const restart = screen.getByRole("button", { name: "Nowa rozmowa" });
    expect(send).toBeDisabled();
    expect(send).toHaveAttribute("aria-busy", "true");
    expect(input).toBeDisabled();
    expect(input).toHaveAttribute("aria-busy", "true");
    expect(input).toHaveAttribute("placeholder", "Łączę z SimplyBotem…");
    expect(screen.getByRole("log")).toHaveAttribute("aria-busy", "true");
    expect(restart).toHaveAttribute("aria-disabled", "true");
    expect(screen.queryByText(/\/2000$/)).not.toBeInTheDocument();
    release();
    expect(await (await log()).findByText(GREETING)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wyślij" })).toBeInTheDocument();
    expect(input).toBeEnabled();
    expect(restart).not.toHaveAttribute("aria-disabled");
    expect(screen.getByText("0/2000")).toBeInTheDocument();
  });

  it("po końcu rozmowy ukrywa licznik znaków", async () => {
    fakeBotCore([() => sse(fixture("turn-goodbye"))]);
    render(<App />);
    await ask("Dziękuję, do widzenia");
    expect(await (await log()).findByText(/Dziękuję za rozmowę\./)).toBeInTheDocument();
    expect(screen.queryByText(/\/2000$/)).not.toBeInTheDocument();
  });

  it("po wysłaniu przyciskiem fokus wraca do pola wiadomości, gdy tura się skończy", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(input).toBeEnabled());

    await user.type(input, QUESTION);
    await user.click(screen.getByRole("button", { name: "Wyślij" }));

    await (await log()).findByText(/kosztuje 3 procent wypłacanej kwoty/);
    await waitFor(() => expect(input).toBeEnabled());
    expect(input).toHaveFocus();
  });

  it("powrót z Ustawień ustawia fokus w polu wiadomości (przycisk Wróć znika)", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(input).toBeEnabled());

    await clickUserMenuItem(user, "Ustawienia");
    await user.click(await screen.findByRole("button", { name: "Wróć do czatu" }));

    await waitFor(() => expect(input).toHaveFocus());
  });

  it("zmiana ekranu (Ustawienia) i powrót nie gubi rozmowy ani nie zakłada nowej", async () => {
    const fetchMock = fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const { user } = await ask(QUESTION);
    await (await log()).findByText(/kosztuje 3 procent wypłacanej kwoty/);

    await clickUserMenuItem(user, "Ustawienia");
    await user.click(await screen.findByRole("button", { name: "Wróć do czatu" }));

    expect((await log()).getByText(QUESTION)).toBeInTheDocument();
    const created = fetchMock.mock.calls.filter(
      (c) =>
        String(c[0]).endsWith("/v1/conversations") &&
        (c[1] as RequestInit | undefined)?.method === "POST",
    );
    expect(created).toHaveLength(1);
  });

  it("podczas ładowania sesji tytuł nie udaje ekranu logowania", async () => {
    const fetchMock = fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    const original = fetchMock.getMockImplementation();
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    fetchMock.mockImplementation(async (input, init) => {
      if (String(input).endsWith("/v1/me")) await gate;
      return original?.(input, init) as Promise<Response>;
    });
    document.title = "SimplyBot";

    render(<App />);
    expect(await screen.findByRole("status")).toHaveTextContent("Ładuję");
    expect(document.title).toBe("SimplyBot");

    release();
    await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(document.title).toBe("SimplyBot — czat"));
  });

  it("tytuł strony opisuje bieżący ekran (logowanie, czat, Ustawienia)", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(document.title).toBe("SimplyBot — czat"));

    await clickUserMenuItem(user, "Ustawienia");
    await waitFor(() => expect(document.title).toBe("SimplyBot — ustawienia"));
  });

  it("po powrocie z Ustawień transkrypt jest przewinięty do najnowszej wiadomości", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const logEl = await screen.findByRole("log");
    // jsdom nie liczy layoutu: symulujemy wysokość treści, a przewinięcie zapamiętujemy.
    Object.defineProperty(logEl, "scrollHeight", { configurable: true, value: 500 });
    let top = 0;
    Object.defineProperty(logEl, "scrollTop", {
      configurable: true,
      get: () => top,
      set: (v: number) => {
        top = v;
      },
    });
    const user = userEvent.setup();

    await clickUserMenuItem(user, "Ustawienia");
    top = 0; // ukryty element traci pozycję przewinięcia
    await user.click(await screen.findByRole("button", { name: "Wróć do czatu" }));

    await waitFor(() => expect(top).toBe(500));
  });

  it("tura kończy się w ukrytym czacie: po powrocie jest odpowiedź i można pisać dalej", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    fakeBotCore([
      () => {
        const encoder = new TextEncoder();
        return sse(
          new ReadableStream({
            async start(controller) {
              await gate;
              controller.enqueue(encoder.encode(event("sentence", { text: "Gotowe." }) + final()));
              controller.close();
            },
          }),
        );
      },
    ]);
    render(<App />);
    const { user, input } = await ask("Ile kosztuje karta?");

    await clickUserMenuItem(user, "Ustawienia");
    release(); // odpowiedź dociera, gdy czat jest ukryty
    await user.click(await screen.findByRole("button", { name: "Wróć do czatu" }));

    expect(await (await log()).findByText("Gotowe.")).toBeInTheDocument();
    await waitFor(() => expect(input).toBeEnabled());
    expect(screen.getByRole("button", { name: "Wyślij" })).toBeDisabled(); // pusty szkic
    await user.type(input, "Kolejne pytanie");
    expect(screen.getByRole("button", { name: "Wyślij" })).toBeEnabled();
  });

  it("szkic zachowany po wygaśnięciu sesji wraca raz, a nie przy każdej nowej rozmowie", async () => {
    fakeBotCore([() => new Response(null, { status: 401 })]);
    render(<App />);
    const { user } = await ask("Pilne pytanie");

    await user.type(await screen.findByLabelText("Login"), "tester");
    await user.type(screen.getByLabelText("Hasło"), "haslo-testowe-12");
    await user.click(screen.getByRole("button", { name: "Zaloguj się" }));

    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(input).toBeEnabled());
    expect(input).toHaveValue("Pilne pytanie"); // zachowany szkic wraca po zalogowaniu

    await user.click(screen.getByRole("button", { name: "Nowa rozmowa" }));
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Twoja wiadomość" })).toHaveValue(""),
    );
  });

  it("identyczne źródła z kilku trafień są pokazane raz (licznik i lista)", async () => {
    const cite = { doc_id: "d1", title: "Regulamin", locator: "" };
    fakeBotCore([
      () =>
        sse(
          event("sentence", { text: "Odpowiedź." }) +
            final({
              citations: [cite, { ...cite }, { doc_id: "d2", title: "Taryfa", locator: "poz. 4" }],
            }),
        ),
    ]);
    render(<App />);
    const { user } = await ask("Pytanie o regulamin");

    await (await log()).findByText("Odpowiedź.");
    await user.click(await screen.findByRole("button", { name: "Źródła (2)" }));
    const items = within(screen.getByRole("list", { name: "Źródła" })).getAllByRole("listitem");
    expect(items).toHaveLength(2);
  });

  it("U-4: podczas wysyłania pole i przycisk są zablokowane, a puste pole nie wysyła", async () => {
    const fetchMock = fakeBotCore([(init) => sse(openStream(init?.signal))]);
    render(<App />);
    const user = userEvent.setup();
    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(input).toBeEnabled());

    await user.type(input, "   ");
    await user.keyboard("{Enter}");
    expect(
      fetchMock.mock.calls.filter(
        (c) => String(c[0]).includes("/v1/conversations") && !String(c[0]).includes("/turns"),
      ).length,
    ).toBe(1);

    await user.clear(input);
    await user.type(input, "Halo{Enter}");

    expect(input).toBeDisabled();
    expect(input).toHaveAttribute("placeholder", "Piszę odpowiedź…");
    expect(screen.getByRole("button", { name: "Wysyłanie…" })).toBeDisabled();
    expect(input).toHaveAttribute("maxlength", "2000");
    expect(screen.queryByText(/\/2000$/)).not.toBeInTheDocument();
  });

  it("pokazuje licznik znaków szkicu (max 2000)", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(input).toBeEnabled());
    expect(screen.getByText("0/2000")).toBeInTheDocument();
    await user.type(input, "Halo");
    expect(screen.getByText("4/2000")).toBeInTheDocument();
  });

  it("Escape i Wyczyść czyszczą szkic; licznik ostrzega blisko limitu", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(input).toBeEnabled());
    expect(screen.queryByRole("button", { name: "Wyczyść szkic" })).toBeNull();
    await user.type(input, "do skasowania");
    expect(input).toHaveValue("do skasowania");
    await user.keyboard("{Escape}");
    expect(input).toHaveValue("");
    expect(screen.getByText("0/2000")).toBeInTheDocument();

    await user.type(input, "jeszcze raz");
    await user.click(screen.getByRole("button", { name: "Wyczyść szkic" }));
    expect(input).toHaveValue("");
    expect(input).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Wyczyść szkic" })).toBeNull();

    const nearLimit = "x".repeat(1800);
    await user.click(input);
    await user.paste(nearLimit);
    const count = screen.getByText("1800/2000");
    expect(count).toHaveClass("composer-count-warn");
  });

  it("U-5: błąd serwera pokazuje komunikat i pozwala wysłać ponownie", async () => {
    fakeBotCore([
      () => new Response("boom", { status: 500 }),
      () => sse(fixture("turn-knowledge")),
    ]);
    render(<App />);

    const { input, user } = await ask(QUESTION);

    expect(await screen.findByRole("alert")).toHaveTextContent(/nie udało się/i);
    expect(input).toHaveValue(QUESTION);
    expect(input).toBeEnabled();
    await user.keyboard("{Enter}");
    expect(await (await log()).findByText(/kosztuje 3 procent/)).toBeInTheDocument();
  });

  it("U-6: strumień bez zdarzenia final kończy się komunikatem, a przerwane zdania są oznaczone", async () => {
    fakeBotCore([() => sse(event("sentence", { text: "Pierwsze zdanie." }))]);
    render(<App />);

    const { input } = await ask("Ile kosztuje karta?");

    expect(await screen.findByRole("alert")).toHaveTextContent(/przerwana/i);
    const badge = (await log()).getByRole("status", { name: "odpowiedź przerwana" });
    expect(badge).toHaveClass("badge-interrupted");
    expect(badge).toHaveTextContent("przerwane");
    expect((await log()).getByText(/Pierwsze zdanie\./).closest("li")).toHaveClass(
      "message-interrupted",
    );
    expect(input).toHaveValue("Ile kosztuje karta?");
  });

  it("błąd tury można zamknąć bez nowej rozmowy", async () => {
    fakeBotCore([() => new Response("boom", { status: 500 })]);
    render(<App />);
    const { user, input } = await ask("Ile kosztuje karta?");
    expect(await screen.findByRole("alert")).toHaveTextContent(/nie udało się/i);
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input.getAttribute("aria-describedby") ?? "").toContain("chat-turn-error");
    await user.click(screen.getByRole("button", { name: "Zamknij" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(input).not.toHaveAttribute("aria-invalid");
    expect(input).toHaveFocus();
  });

  it("pisanie w composerze zamyka alert błędu tury", async () => {
    fakeBotCore([() => new Response("boom", { status: 500 })]);
    render(<App />);
    const { user, input } = await ask("Ile kosztuje karta?");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(input).toHaveAttribute("aria-invalid", "true");
    await user.type(input, "a");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(input).not.toHaveAttribute("aria-invalid");
  });

  it("F15: Escape zwija otwarte Źródła", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    await ask(QUESTION);
    const toggle = await (await log()).findByRole("button", { name: /^Źródła \(\d+\)$/ });
    await user.click(toggle);
    expect((await log()).getByRole("list", { name: "Źródła" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect((await log()).queryByRole("list", { name: "Źródła" })).toBeNull();
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveAccessibleName(/^Źródła \(\d+\)$/);
    expect(toggle).toHaveFocus();
  });

  it("Escape w composerze czyści szkic bez zwijania otwartych Źródeł", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    await ask(QUESTION);
    const toggle = await (await log()).findByRole("button", { name: /^Źródła \(\d+\)$/ });
    await user.click(toggle);
    expect((await log()).getByRole("list", { name: "Źródła" })).toBeInTheDocument();
    const input = screen.getByRole("textbox", { name: "Twoja wiadomość" });
    await user.click(input);
    await user.type(input, "kolejne pytanie");
    await user.keyboard("{Escape}");
    expect(input).toHaveValue("");
    expect((await log()).getByRole("list", { name: "Źródła" })).toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-expanded", "true");
  });

  it("licznik blisko limitu ma aria-live polite", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    const user = userEvent.setup();
    const input = await screen.findByRole("textbox", { name: "Twoja wiadomość" });
    await waitFor(() => expect(input).toBeEnabled());
    expect(screen.getByText("0/2000")).toHaveAttribute("aria-live", "off");
    await user.click(input);
    await user.paste("x".repeat(1800));
    expect(screen.getByText("1800/2000")).toHaveAttribute("aria-live", "polite");
  });

  it("U-6b: tura bez odpowiedzi kończy się po limicie czasu", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fakeBotCore([(init) => sse(openStream(init?.signal, ": ping\n\n"))]);
    render(<App turnTimeoutMs={1000} />);

    await ask("Ile kosztuje karta?");
    await vi.advanceTimersByTimeAsync(1500);

    expect(await screen.findByRole("alert")).toHaveTextContent(/zbyt długo/i);
    vi.useRealTimers();
  });

  it("U-7: po pożegnaniu pole jest zablokowane, a „Nowa rozmowa” zaczyna od nowa", async () => {
    const fetchMock = fakeBotCore([() => sse(fixture("turn-goodbye"))]);
    render(<App />);

    const { input, user } = await ask("Dziękuję, do widzenia");

    expect(await (await log()).findByText(/Dziękuję za rozmowę\./)).toBeInTheDocument();
    const restart = screen.getByRole("button", { name: "Nowa rozmowa" });
    await waitFor(() => expect(restart).toHaveFocus());
    expect(input).toBeDisabled();
    expect(screen.getByRole("button", { name: "Rozpocznij nową rozmowę" })).toBeInTheDocument();

    await user.click(restart);

    await waitFor(async () =>
      expect((await log()).queryByText(/Dziękuję za rozmowę/)).not.toBeInTheDocument(),
    );
    expect(await (await log()).findByText(GREETING)).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/conversations")),
    ).toHaveLength(2);
  });

  it("po końcu rozmowy CTA w composerze startuje nową", async () => {
    const fetchMock = fakeBotCore([() => sse(fixture("turn-goodbye"))]);
    render(<App />);
    const { user } = await ask("Dziękuję, do widzenia");
    expect(await (await log()).findByText(/Dziękuję za rozmowę\./)).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Rozpocznij nową rozmowę" }));
    expect(await (await log()).findByText(GREETING)).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/conversations")),
    ).toHaveLength(2);
  });

  it("U-8: treść z HTML-em jest pokazywana jako tekst i nic się nie wykonuje", async () => {
    const payload = '<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>';
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    fakeBotCore([
      () => {
        const encoder = new TextEncoder();
        return sse(
          new ReadableStream({
            async start(controller) {
              controller.enqueue(encoder.encode(event("filler", { text: payload })));
              await gate;
              controller.enqueue(
                encoder.encode(
                  event("sentence", { text: payload }) +
                    final({ citations: [{ doc_id: "d", title: payload, locator: payload }] }),
                ),
              );
              controller.close();
            },
          }),
        );
      },
    ]);
    render(<App />);

    await ask(payload);

    expect(await screen.findByRole("status")).toHaveTextContent(payload);
    expect(document.querySelector("img, script")).toBeNull();
    release();
    await waitFor(async () =>
      // user + bot (źródła zwinięte — cytaty jeszcze nie w DOM)
      expect((await log()).getAllByText(payload, { exact: false }).length).toBeGreaterThanOrEqual(
        2,
      ),
    );
    expect(document.querySelector("img, script")).toBeNull();
    const user = userEvent.setup();
    await user.click(await (await log()).findByRole("button", { name: /Źródła \(\d+\)/ }));
    const sources = (await log()).getByRole("list", { name: "Źródła" });
    expect(sources).toHaveTextContent(payload);
    expect(document.querySelector("img, script")).toBeNull();
  });

  it("U-10: kontrolki mają dostępne nazwy, a log rozmowy jest ogłaszany", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);

    expect(await screen.findByRole("textbox", { name: "Twoja wiadomość" })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Twoja wiadomość" })).toBeEnabled(),
    );
    expect(await screen.findByRole("button", { name: "Wyślij" })).toBeInTheDocument();
    expect(await screen.findByRole("log")).toHaveAttribute("aria-live", "polite");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("SimplyBot");
  });

  it("U-11: gdy bot-core nie działa, pokazuje komunikat i pozwala spróbować ponownie", async () => {
    let attempt = 0;
    fakeBotCore([() => sse(fixture("turn-knowledge"))], () => {
      attempt += 1;
      if (attempt === 1) throw new TypeError("Failed to fetch");
      return Response.json({ conversation_id: "c2", greeting: GREETING }, { status: 201 });
    });
    render(<App />);
    const user = userEvent.setup();

    expect(await screen.findByRole("alert")).toHaveTextContent(/nie mogę połączyć/i);
    const retry = screen.getByRole("button", { name: "Spróbuj ponownie" });
    await waitFor(() => expect(retry).toHaveFocus());
    await user.click(retry);

    expect(await (await log()).findByText(GREETING)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Twoja wiadomość" })).toHaveFocus(),
    );
  });

  it.each([404, 409])(
    "U-12: wygasła rozmowa (%i) proponuje nową rozmowę zamiast ponawiania",
    async (status) => {
      fakeBotCore([() => new Response('{"detail":"x"}', { status })]);
      render(<App />);

      const { input } = await ask("Halo?");

      expect(await screen.findByRole("alert")).toHaveTextContent(/rozmowa wygasła/i);
      expect(input).toBeDisabled();
      await waitFor(() =>
        expect(screen.getByRole("button", { name: "Nowa rozmowa" })).toHaveFocus(),
      );
    },
  );

  it("U-2b: bez dowodów — pusty stan źródeł bez fałszywej pewności", async () => {
    fakeBotCore([() => sse(fixture("turn-no-evidence"))]);
    render(<App />);

    await ask("Jaki będzie kurs bitcoina?");

    expect(await (await log()).findByText(/Nie mam tej informacji/)).toBeInTheDocument();
    expect((await log()).queryByRole("button", { name: /Źródła/ })).not.toBeInTheDocument();
    expect((await log()).queryByRole("list", { name: "Źródła" })).not.toBeInTheDocument();
    expect(await (await log()).findByRole("status")).toHaveTextContent(
      /Brak źródeł w dokumentach — ta odpowiedź nie ma cytatu/,
    );
  });

  it("F5: clarification_needed — dopytanie, nie „brak źródeł”", async () => {
    fakeBotCore([
      () =>
        sse(
          event("sentence", { text: "Które konto masz na myśli?" }) +
            final({
              route: "knowledge",
              clarification_needed: true,
              citations: [],
              knowledge_answer: { needs_clarification: true, sentences: [], sources: [] },
            }),
        ),
    ]);
    render(<App />);
    await ask("Ile za kartę?");
    expect(await (await log()).findByText("Które konto masz na myśli?")).toBeInTheDocument();
    expect(await (await log()).findByRole("status")).toHaveTextContent(/Dopytanie/);
    expect((await log()).queryByText(/Brak źródeł w dokumentach/)).not.toBeInTheDocument();
    expect((await log()).queryByRole("button", { name: /Źródła/ })).not.toBeInTheDocument();
  });

  it("F2: pusty title w cytacie nie tworzy fałszywego źródła „Dokument”", async () => {
    fakeBotCore([
      () =>
        sse(
          event("sentence", { text: "Niepewna treść." }) +
            final({
              route: "knowledge",
              citations: [{ doc_id: "x", title: "   ", locator: "§1" }],
            }),
        ),
    ]);
    render(<App />);
    await ask("Ile?");
    expect(await (await log()).findByText("Niepewna treść.")).toBeInTheDocument();
    expect((await log()).queryByRole("button", { name: /Źródła/ })).not.toBeInTheDocument();
    expect((await log()).queryByText("Dokument")).not.toBeInTheDocument();
    expect(await (await log()).findByRole("status")).toHaveTextContent(/Brak źródeł w dokumentach/);
  });

  it("F2: 403 na turze pokazuje polski komunikat bez retry", async () => {
    fakeBotCore([() => new Response('{"detail":"forbidden"}', { status: 403 })]);
    render(<App />);
    await ask("Tajne?");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Brak uprawnień do tej operacji/);
  });

  it("U-13: „Nowa rozmowa” jest zablokowana w trakcie odpowiedzi (bez przerwania tury)", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    let turnFetches = 0;
    fakeBotCore([
      () => {
        turnFetches += 1;
        const encoder = new TextEncoder();
        return sse(
          new ReadableStream({
            async start(controller) {
              await gate;
              controller.enqueue(encoder.encode(event("sentence", { text: "OK." }) + final()));
              controller.close();
            },
          }),
        );
      },
    ]);
    render(<App />);
    const { user } = await ask("Ile kosztuje karta?");
    expect(await screen.findByRole("status")).toHaveTextContent(/piszę odpowiedź/i);
    const restart = screen.getByRole("button", { name: "Nowa rozmowa" });
    expect(restart).toHaveAttribute("aria-disabled", "true");
    expect(restart).toHaveAttribute("title", "Poczekaj na koniec tury");
    await user.click(restart);
    expect(turnFetches).toBe(1);
    expect(await (await log()).findByText(/Ile kosztuje karta/)).toBeInTheDocument();
    release();
    expect(await (await log()).findByText("OK.")).toBeInTheDocument();
    expect(restart).not.toHaveAttribute("aria-disabled");
  });

  it("admin w Ustawieniach widzi i zapisuje prompty text/voice", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse(fixture("turn-knowledge"))], { me: ADMIN_ME });
    render(<App />);
    await clickUserMenuItem(user, "Ustawienia");
    expect(await screen.findByRole("heading", { name: "Prompty odpowiedzi" })).toBeInTheDocument();
    const textArea = screen.getByLabelText(/Czat \(text\)/);
    const voiceArea = screen.getByLabelText(/Głos \(voice\)/);
    expect(textArea).toHaveValue("DEFAULT TEXT PROMPT");
    expect(voiceArea).toHaveValue("DEFAULT VOICE PROMPT");
    await user.clear(textArea);
    await user.type(textArea, "Nowy prompt czatu");
    await user.click(screen.getByRole("button", { name: "Zapisz prompty" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Prompty zapisane.");
    expect(textArea).toHaveValue("Nowy prompt czatu");
  });

  it("F4: admin podgląda i zapisuje reguły odpowiedzi w profilu bota", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse(fixture("turn-knowledge"))], { me: ADMIN_ME });
    render(<App />);
    await clickUserMenuItem(user, "Ustawienia");
    const heading = await screen.findByRole("heading", { name: "Profile bota (głos)" });
    const panel = heading.closest("section");
    expect(panel).toBeTruthy();
    if (!panel) throw new Error("expected bot profiles section");
    const rules = within(panel).getByLabelText("Reguły odpowiedzi (prompt głosowy)");
    expect(rules).toHaveValue("");
    await user.type(rules, "Nie zgaduj; dopytaj przy niepewności.");
    await user.click(within(panel).getByRole("button", { name: "Zapisz profile" }));
    expect(await within(panel).findByRole("status")).toHaveTextContent("Profile zapisane.");
    expect(rules).toHaveValue("Nie zgaduj; dopytaj przy niepewności.");
  });

  it("zakładka Rozmowa głosowa ma Zadzwoń; Czat jest tylko tekstowy", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    await screen.findByRole("log");
    expect(screen.queryByRole("button", { name: "Zadzwoń" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Rozmowa głosowa" }));
    expect(await screen.findByRole("heading", { name: "Rozmowa głosowa" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Zadzwoń" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Czat" }));
    expect(screen.queryByRole("button", { name: "Zadzwoń" })).toBeNull();
  });

  it("F3: Ustawienia zapisują głos/tempo/profil pod Zadzwoń", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse(fixture("turn-knowledge"))]);
    render(<App />);
    await clickUserMenuItem(user, "Ustawienia");
    const heading = await screen.findByRole("heading", { name: "Głos" });
    const panel = heading.closest("section");
    expect(panel).toBeTruthy();
    if (!panel) throw new Error("expected voice settings section");
    await user.selectOptions(within(panel).getByLabelText("Profil bota"), "prof_casual");
    await user.selectOptions(await within(panel).findByLabelText("Głos"), "voice_pl_1");
    fireEvent.change(within(panel).getByLabelText(/Tempo mowy/), { target: { value: "1.05" } });
    await user.click(within(panel).getByRole("button", { name: "Zapisz głos" }));
    expect(await within(panel).findByRole("status")).toHaveTextContent(
      "Ustawienia głosu zapisane.",
    );
  });

  it("chip produktu z createConversation (stan sesji)", async () => {
    fakeBotCore([() => sse(fixture("turn-knowledge"))], {
      start: () =>
        Response.json(
          {
            conversation_id: "c-prod",
            greeting: GREETING,
            product_id: "pko_konto_za_zero",
          },
          { status: 201 },
        ),
    });
    render(<App />);
    expect(await screen.findByText("PKO Konto za Zero")).toBeInTheDocument();
    expect(screen.getByText(/Produkt sesji/)).toBeInTheDocument();
  });

  it("chip produktu z final SSE po turze", async () => {
    fakeBotCore([
      () =>
        sse(
          event("sentence", { text: "Dla konta dla młodych: 0 zł." }) +
            final({ product_id: "pko_konto_dla_mlodych" }),
        ),
    ]);
    render(<App />);
    expect(screen.queryByText("PKO Konto dla Młodych")).toBeNull();
    await ask("Ile kosztuje konto dla młodych?");
    expect(await screen.findByText("PKO Konto dla Młodych")).toBeInTheDocument();
  });
});

describe("D-165: tekst odpowiedzi token po tokenie", () => {
  function controlledTurn() {
    const encoder = new TextEncoder();
    let stream!: ReadableStreamDefaultController<Uint8Array>;
    fakeBotCore([
      () =>
        sse(
          new ReadableStream({
            start(controller) {
              stream = controller;
            },
          }),
        ),
    ]);
    return {
      push: (chunk: string) => stream.enqueue(encoder.encode(chunk)),
      close: () => stream.close(),
    };
  }

  const botText = () =>
    [...document.querySelectorAll(".message.bot .message-text")].at(-1)?.textContent;

  it("dokleja przyrosty, a gotowe zdanie zastępuje je bez powtórzeń", async () => {
    const turn = controlledTurn();
    render(<App />);
    await ask("Ile kosztuje wypłata?");

    turn.push(event("delta", { text: "Wypłata" }));
    await waitFor(() => expect(botText()).toBe("Wypłata"));
    turn.push(event("delta", { text: " kosztuje" }));
    await waitFor(() => expect(botText()).toBe("Wypłata kosztuje"));
    turn.push(event("sentence", { text: "Wypłata kosztuje 10 zł." }));
    await waitFor(() => expect(botText()).toBe("Wypłata kosztuje 10 zł."));
    turn.push(event("delta", { text: "Limit" }));
    await waitFor(() => expect(botText()).toBe("Wypłata kosztuje 10 zł. Limit"));
    turn.push(event("sentence", { text: "Limit jest dzienny." }) + final());
    await waitFor(() => expect(botText()).toBe("Wypłata kosztuje 10 zł. Limit jest dzienny."));
  });

  it("retract usuwa niepotwierdzone zdanie, a potwierdzone zostają", async () => {
    const turn = controlledTurn();
    render(<App />);
    await ask("Ile kosztuje wypłata?");

    turn.push(event("sentence", { text: "Pierwsze zdanie." }));
    turn.push(event("delta", { text: "Zmyślona opłata" }));
    await waitFor(() => expect(botText()).toBe("Pierwsze zdanie. Zmyślona opłata"));
    turn.push(event("retract", {}));
    await waitFor(() => expect(botText()).toBe("Pierwsze zdanie."));
    turn.push(final());
  });

  it("przy zerwanym strumieniu niepotwierdzony tekst znika", async () => {
    const turn = controlledTurn();
    render(<App />);
    await ask("Ile kosztuje wypłata?");

    turn.push(event("delta", { text: "Niesprawdzone" }));
    await waitFor(() => expect(botText()).toBe("Niesprawdzone"));
    turn.close();
    await waitFor(() => expect(botText()).toBe(""));
    expect(await (await log()).findByRole("status")).toHaveTextContent("przerwane");
  });
});
