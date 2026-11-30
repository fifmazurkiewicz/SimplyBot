import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { fakeBotCore, sse } from "./test/fakeServer";

/** Kształt odpowiedzi żywego API (CORE-12 / feat/f2-core12-api). */
const LIST = {
  conversations: [
    {
      conversation_id: "c1",
      channel: "voice",
      created_at: "2026-11-30T10:00:00Z",
      escalated: true,
      summary: "Zgubiłem kartę",
    },
  ],
};
const DETAIL = {
  conversation_id: "c1",
  channel: "voice",
  created_at: "2026-11-30T10:00:00Z",
  ended: true,
  escalated: true,
  escalation_reason: "fraud_report",
  trace_id: "c1",
  langfuse_url: "https://cloud.langfuse.com/trace/c1",
  turns: [
    { role: "user", text: "Zgubiłem kartę" },
    {
      role: "bot",
      text: "Zablokuję ją.",
      intent: "card_block",
      citations: [{ doc_id: "d1", title: "Regulamin", locator: "pkt 2" }],
    },
  ],
};

function mockAdminApi(listStatus = 200) {
  const base = fakeBotCore([() => sse("")], {
    me: { id: "a", login: "admin", role: "admin", must_change_password: false },
  });
  const impl = base.getMockImplementation();
  base.mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/v1/admin/conversations"))
      return listStatus === 200 ? Response.json(LIST) : new Response(null, { status: listStatus });
    if (url.endsWith("/v1/admin/conversations/c1")) return Response.json(DETAIL);
    return impl?.(input, init) as Promise<Response>;
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("podgląd rozmów (CORE-12)", () => {
  it("admin widzi listę z kanałem i otwiera transkrypt z intencją oraz cytatami", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    const item = await screen.findByRole("button", { name: /głos/ });
    expect(item).toHaveTextContent("Zgubiłem kartę");
    expect(item).toHaveTextContent("eskalacja");
    await user.click(item);
    const transcript = await screen.findByRole("list", { name: "Transkrypt" });
    expect(within(transcript).getByText("Zgubiłem kartę")).toBeInTheDocument();
    expect(within(transcript).getByText("intencja: card_block")).toBeInTheDocument();
    expect(within(transcript).getByText(/Regulamin, pkt 2/)).toBeInTheDocument();
    expect(screen.getByText("Eskalacja: fraud_report")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Otwórz w Langfuse" })).toHaveAttribute(
      "href",
      "https://cloud.langfuse.com/trace/c1",
    );
  });

  it("gdy rozmowa nie istnieje (404), pokazuje komunikat", async () => {
    mockAdminApi();
    const base = vi.mocked(fetch);
    const impl = base.getMockImplementation();
    base.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/v1/admin/conversations/c1")) return new Response(null, { status: 404 });
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    await user.click(await screen.findByRole("button", { name: /głos/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nie znaleziono rozmowy");
  });

  it("zwykły użytkownik nie ma zakładki Rozmowy", async () => {
    fakeBotCore([() => sse("")]);
    render(<App />);
    await screen.findByRole("button", { name: "Czat" });
    expect(screen.queryByRole("button", { name: "Rozmowy" })).toBeNull();
  });
});
