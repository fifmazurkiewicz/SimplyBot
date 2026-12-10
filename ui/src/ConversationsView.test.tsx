import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { langfuseHref } from "./ConversationsView";
import { fakeBotCore, sse } from "./test/fakeServer";

/** Kształt odpowiedzi żywego API (CORE-12 / feat/f2-core12-api). */
const VOICE_ROW = {
  conversation_id: "c1",
  channel: "voice" as const,
  voice_mode: "gemini_live" as const,
  created_at: "2026-11-30T10:00:00Z",
  escalated: true,
  summary: "Zgubiłem kartę",
};
const TEXT_ROW = {
  conversation_id: "c2",
  channel: "text" as const,
  created_at: "2026-11-30T09:00:00Z",
  escalated: false,
  summary: "Ile mam na koncie?",
};
const DETAIL = {
  conversation_id: "c1",
  channel: "voice",
  voice_mode: "gemini_live",
  created_at: "2026-11-30T10:00:00Z",
  ended: true,
  escalated: true,
  escalation_reason: "fraud_report",
  has_recording: true,
  trace_id: "c1",
  langfuse_url: "https://cloud.langfuse.com/trace/c1",
  turns: [
    { role: "user", text: "Zgubiłem kartę" },
    {
      role: "bot",
      text: "Zablokuję ją.",
      intent: "card_block",
      citations: [{ doc_id: "d1", title: "Regulamin", locator: "pkt 2" }],
      ragger_response: {
        trace_id: "rt-detail",
        query_class: "retrieve",
        abstain: false,
        results: [{ doc_id: "d1", title: "Regulamin", text: "Blokada karty.", score: 0.8 }],
      },
    },
  ],
};

/** Rozmowa z cytatami: dwa identyczne (z pustym locatorem) i jedno z miejscem. */
const DETAIL_DUP_CITATIONS = {
  ...DETAIL,
  conversation_id: "c2",
  channel: "text",
  escalated: false,
  escalation_reason: undefined,
  has_recording: false,
  turns: [
    { role: "user", text: "Ile mam na koncie?" },
    {
      role: "bot",
      text: "Sprawdzam.",
      citations: [
        { doc_id: "d1", title: "Regulamin", locator: "" },
        { doc_id: "d1", title: "Regulamin", locator: "" },
        { doc_id: "d2", title: "Taryfa", locator: "poz. 4" },
      ],
    },
  ],
};

function isAdminList(url: string): boolean {
  const path = new URL(url, "http://local").pathname;
  return path === "/v1/admin/conversations";
}

function mockAdminApi(listStatus = 200) {
  const base = fakeBotCore([() => sse("")], {
    me: { id: "a", login: "admin", role: "admin", must_change_password: false },
  });
  const impl = base.getMockImplementation();
  base.mockImplementation(async (input, init) => {
    const url = String(input);
    if (isAdminList(url)) {
      if (listStatus !== 200) return new Response(null, { status: listStatus });
      const channel = new URL(url, "http://local").searchParams.get("channel");
      const conversations =
        channel === "text" ? [TEXT_ROW] : channel === "voice" ? [VOICE_ROW] : [VOICE_ROW, TEXT_ROW];
      return Response.json({ conversations });
    }
    if (url.includes("/v1/admin/conversations/c1/debug")) {
      return Response.json({
        conversation_id: "c1",
        turns: [
          {
            index: 0,
            user_text: "Zgubiłem kartę",
            bot_text: "Zablokuję ją.",
            intent: "card_block",
            debug: { outcome: { reason: "action" } },
          },
        ],
      });
    }
    if (url.includes("/v1/admin/conversations/c1")) return Response.json(DETAIL);
    if (url.includes("/v1/admin/conversations/c2")) return Response.json(DETAIL_DUP_CITATIONS);
    return impl?.(input, init) as Promise<Response>;
  });
}

afterEach(() => vi.unstubAllGlobals());

/** Lista rozmów — nie mylić z zakładką nawigacji „Rozmowa głosowa”. */
async function conversationList() {
  return within(await screen.findByRole("list", { name: "Lista rozmów" }));
}

describe("podgląd rozmów (CORE-12)", () => {
  it("admin widzi listę z kanałem i otwiera transkrypt z intencją oraz cytatami", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    const item = await (await conversationList()).findByRole("button", { name: /głos/ });
    expect(item).toHaveTextContent("Zgubiłem kartę");
    expect(within(item).getByText("eskalacja")).toHaveClass("badge-escalated");
    // D-109: tryb rozmowy głosowej jest widoczny na liście i w szczegółach.
    expect(within(item).getByText("Gemini Live")).toBeInTheDocument();
    await user.click(item);
    const detail = await screen.findByRole("region", { name: "Szczegóły rozmowy" });
    expect(within(detail).getByText("Gemini Live")).toHaveClass("badge");
    expect(within(detail).getByText("zakończona")).toHaveClass("badge-ended");
    const transcript = await screen.findByRole("list", { name: "Transkrypt" });
    expect(within(transcript).getByText("Zgubiłem kartę")).toBeInTheDocument();
    expect(within(transcript).getByText("intencja: card_block")).toBeInTheDocument();
    expect(within(transcript).getByText(/Regulamin, pkt 2/)).toBeInTheDocument();
    expect(within(transcript).getByText("JSON Raggera")).toBeInTheDocument();
    await user.click(within(transcript).getByText("JSON Raggera"));
    expect(within(transcript).getByLabelText("JSON odpowiedzi Raggera")).toHaveTextContent(
      "rt-detail",
    );
    expect(within(detail).getByText("eskalacja")).toHaveClass("badge-escalated");
    expect(screen.getByText("fraud_report", { selector: "code" })).toBeInTheDocument();
    expect(screen.getByText(/powód eskalacji/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Otwórz w Langfuse (nowa karta)" })).toHaveAttribute(
      "href",
      "https://cloud.langfuse.com/trace/c1",
    );
    expect(screen.getByText("c1", { selector: "code" })).toBeInTheDocument();
    const player = detail.querySelector("audio");
    expect(player).not.toBeNull();
    expect(player).toHaveAttribute("src", "/v1/admin/conversations/c1/recording");
  });

  it("z detalu Rozmowy otwiera turę w zakładce Debug", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /głos/ }));
    const detail = await screen.findByRole("region", { name: "Szczegóły rozmowy" });
    await user.click(within(detail).getByRole("button", { name: "Otwórz w Debug" }));
    expect(await screen.findByRole("heading", { name: "Debug" })).toBeInTheDocument();
    expect(await screen.findByText(/Tura 1/)).toBeInTheDocument();
  });

  it("źródła w transkrypcie: bez duplikatów i bez końcowego przecinka przy pustym locatorze", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /tekst/ }));
    const transcript = await screen.findByRole("list", { name: "Transkrypt" });
    expect(within(transcript).getByText("źródła: Regulamin; Taryfa, poz. 4")).toBeInTheDocument();
  });

  it("Kopiuj ślad zapisuje trace_id do schowka", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /głos/ }));
    await user.click(await screen.findByRole("button", { name: "Kopiuj ślad" }));
    expect(await navigator.clipboard.readText()).toBe("c1");
    expect(await screen.findByRole("button", { name: "Skopiowano" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Skopiowano identyfikator śladu");
  });

  it("Escape zamyka detal rozmowy i wraca fokus na listę", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    const item = await (await conversationList()).findByRole("button", { name: /głos/ });
    await user.click(item);
    const heading = await screen.findByRole("heading", { name: /Rozmowa \(głos\)/ });
    expect(heading).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("region", { name: "Szczegóły rozmowy" })).toBeNull();
    expect(item).toHaveFocus();
  });

  it("Zamknij zamyka detal i wraca fokus na listę", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    const item = await (await conversationList()).findByRole("button", { name: /głos/ });
    await user.click(item);
    expect(await screen.findByRole("heading", { name: /Rozmowa \(głos\)/ })).toHaveFocus();
    await user.click(await screen.findByRole("button", { name: "Zamknij" }));
    expect(screen.queryByRole("region", { name: "Szczegóły rozmowy" })).toBeNull();
    expect(item).toHaveFocus();
  });

  it("pusty transkrypt pokazuje komunikat statusu", async () => {
    const emptyDetail = {
      conversation_id: "c2",
      channel: "text",
      created_at: "2026-11-30T09:00:00Z",
      ended: false,
      escalated: false,
      turns: [],
    };
    mockAdminApi();
    const base = vi.mocked(fetch);
    const impl = base.getMockImplementation();
    base.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/v1/admin/conversations/c2")) return Response.json(emptyDetail);
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(screen.getByRole("radio", { name: "Tekst" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /tekst/ }));
    expect(await screen.findByText("Brak wiadomości w tej rozmowie.")).toHaveAttribute(
      "role",
      "status",
    );
    expect(screen.queryByRole("list", { name: "Transkrypt" })).toBeNull();
  });

  it("tura tekstowa z wiedzą: cytaty + ślad + Langfuse z trace_id (bez langfuse_url)", async () => {
    const textDetail = {
      conversation_id: "c2",
      channel: "text",
      created_at: "2026-11-30T09:00:00Z",
      ended: false,
      escalated: false,
      trace_id: "fee-trace-abc",
      turns: [
        { role: "user", text: "Jakie są opłaty za rachunek oszczędnościowy?" },
        {
          role: "bot",
          text: "Prowadzenie rachunku wynosi zero złotych.",
          intent: "fees_question",
          citations: [{ doc_id: "fd1", title: "oplaty", locator: "oplaty, s. 1" }],
        },
      ],
    };
    mockAdminApi();
    const base = vi.mocked(fetch);
    const impl = base.getMockImplementation();
    base.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/v1/admin/conversations/c2")) return Response.json(textDetail);
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(screen.getByRole("radio", { name: "Tekst" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /tekst/ }));
    const transcript = await screen.findByRole("list", { name: "Transkrypt" });
    expect(within(transcript).getByText("intencja: fees_question")).toBeInTheDocument();
    expect(within(transcript).getByText(/oplaty, oplaty, s\. 1/)).toBeInTheDocument();
    expect(screen.getByText("fee-trace-abc", { selector: "code" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Otwórz w Langfuse/ })).toHaveAttribute(
      "href",
      "https://cloud.langfuse.com/trace/fee-trace-abc",
    );
  });

  it("filtr kanału tekst/głos odpytuje API z ?channel=", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    const list = await conversationList();
    expect(await list.findByRole("button", { name: /głos/ })).toBeInTheDocument();
    expect(list.getByRole("button", { name: /tekst/ })).toBeInTheDocument();

    await user.click(screen.getByRole("radio", { name: "Tekst" }));
    expect(
      await (await conversationList()).findByRole("button", { name: /tekst/ }),
    ).toHaveTextContent("Ile mam na koncie?");
    expect((await conversationList()).queryByRole("button", { name: /głos/ })).toBeNull();
    expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).includes("channel=text"))).toBe(
      true,
    );

    await user.click(screen.getByRole("radio", { name: "Głos" }));
    expect(
      await (await conversationList()).findByRole("button", { name: /głos/ }),
    ).toHaveTextContent("Zgubiłem kartę");
    expect((await conversationList()).queryByRole("button", { name: /tekst/ })).toBeNull();
  });

  it("po filtrze głosu detal pokazuje link Langfuse gdy API zwraca langfuse_url", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(screen.getByRole("radio", { name: "Głos" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /głos/ }));
    expect(await screen.findByRole("link", { name: /Otwórz w Langfuse/ })).toHaveAttribute(
      "href",
      "https://cloud.langfuse.com/trace/c1",
    );
  });

  it("bez langfuse_url buduje link Cloud z trace_id", async () => {
    mockAdminApi();
    const base = vi.mocked(fetch);
    const impl = base.getMockImplementation();
    base.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/v1/admin/conversations/c1")) {
        const { langfuse_url: _drop, ...rest } = DETAIL;
        return Response.json(rest);
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /głos/ }));
    expect(await screen.findByRole("link", { name: /Otwórz w Langfuse/ })).toHaveAttribute(
      "href",
      "https://cloud.langfuse.com/trace/c1",
    );
  });

  it("bez trace_id i langfuse_url nie ma linku Langfuse", async () => {
    mockAdminApi();
    const base = vi.mocked(fetch);
    const impl = base.getMockImplementation();
    base.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/v1/admin/conversations/c1")) {
        const { langfuse_url: _u, trace_id: _t, ...rest } = DETAIL;
        return Response.json(rest);
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /głos/ }));
    await screen.findByRole("list", { name: "Transkrypt" });
    expect(screen.queryByRole("link", { name: /Otwórz w Langfuse/ })).toBeNull();
  });

  it("gdy rozmowa nie istnieje (404), pokazuje komunikat", async () => {
    mockAdminApi();
    const base = vi.mocked(fetch);
    const impl = base.getMockImplementation();
    base.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/v1/admin/conversations/c1")) return new Response(null, { status: 404 });
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(await (await conversationList()).findByRole("button", { name: /głos/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nie znaleziono rozmowy");
  });

  it("zwykły użytkownik nie ma zakładki Rozmowy", async () => {
    fakeBotCore([() => sse("")]);
    render(<App />);
    await screen.findByRole("button", { name: "Czat" });
    expect(screen.queryByRole("button", { name: "Rozmowy" })).toBeNull();
  });
});

describe("langfuseHref (trackability)", () => {
  it("preferuje langfuse_url nad trace_id", () => {
    expect(
      langfuseHref({
        langfuse_url: "https://cloud.langfuse.com/trace/from-api",
        trace_id: "other",
      }),
    ).toBe("https://cloud.langfuse.com/trace/from-api");
  });

  it("koduje trace_id w URL Cloud", () => {
    expect(langfuseHref({ langfuse_url: null, trace_id: "a/b c" })).toBe(
      "https://cloud.langfuse.com/trace/a%2Fb%20c",
    );
  });

  it("puste id nie daje linku", () => {
    expect(langfuseHref({ langfuse_url: null, trace_id: "  " })).toBeNull();
    expect(langfuseHref({ langfuse_url: null, trace_id: null })).toBeNull();
  });
});
