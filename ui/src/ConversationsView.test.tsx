import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { fakeBotCore, sse } from "./test/fakeServer";

const SUMMARY = {
  id: "c1",
  channel: "voice",
  started_at: "2026-11-30T10:00:00Z",
  ended: true,
  turn_count: 2,
  intents: ["card_block"],
  escalation_reason: "fraud_report",
};
const DETAIL = {
  ...SUMMARY,
  transcript: [
    { role: "user", text: "Zgubiłem kartę", intent: "card_block" },
    { role: "bot", text: "Zablokuję ją.", intent: null },
  ],
  knowledge_calls: [
    { query: "blokada karty", citations: [{ doc_id: "d1", title: "Regulamin", locator: "pkt 2" }] },
  ],
  recording_url: null,
  langfuse_url: "https://langfuse.example/trace/1",
};

function mockAdminApi(listStatus = 200) {
  const base = fakeBotCore([() => sse("")], {
    me: { id: "a", login: "admin", role: "admin", must_change_password: false },
  });
  const impl = base.getMockImplementation();
  base.mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/v1/admin/conversations"))
      return listStatus === 200
        ? Response.json({ conversations: [SUMMARY] })
        : new Response(null, { status: listStatus });
    if (url.endsWith("/v1/admin/conversations/c1")) return Response.json(DETAIL);
    return impl?.(input, init) as Promise<Response>;
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("podgląd rozmów (CORE-12)", () => {
  it("admin widzi listę z kanałem i otwiera transkrypt z intencją i Langfuse", async () => {
    mockAdminApi();
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rozmowy" }));
    const item = await screen.findByRole("button", { name: /głos/ });
    expect(item).toHaveTextContent("eskalacja: fraud_report");
    await user.click(item);
    const transcript = await screen.findByRole("list", { name: "Transkrypt" });
    expect(within(transcript).getByText("Zgubiłem kartę")).toBeInTheDocument();
    expect(within(transcript).getByText("intencja: card_block")).toBeInTheDocument();
    expect(screen.getByText(/blokada karty/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Otwórz w Langfuse" })).toHaveAttribute(
      "href",
      "https://langfuse.example/trace/1",
    );
  });

  it("gdy API nie istnieje (404), pokazuje komunikat zamiast pustej strony", async () => {
    mockAdminApi(404);
    render(<App />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Rozmowy" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("jeszcze niedostępny");
  });

  it("zwykły użytkownik nie ma zakładki Rozmowy", async () => {
    fakeBotCore([() => sse("")]);
    render(<App />);
    await screen.findByRole("button", { name: "Czat" });
    expect(screen.queryByRole("button", { name: "Rozmowy" })).toBeNull();
  });
});
