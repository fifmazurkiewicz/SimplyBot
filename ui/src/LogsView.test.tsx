import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { event, fakeBotCore, sse, type TestMe } from "./test/fakeServer";

const ADMIN: TestMe = { id: "a1", login: "admin", role: "admin", must_change_password: false };

const ENTRY = {
  key: "k1",
  ts: "2026-12-22T10:00:00.000+00:00",
  level: "INFO",
  logger: "bot_core.turns",
  msg: "turn finished",
  request_id: "req-12345678",
  conversation_id: "conv-12345678",
  turn_id: "0",
  route: "/v1/conversations/conv-12345678/turns",
  status: null,
  duration_ms: null,
  details: { intent: "fees_question" },
};

/** Fake bot-core, w którym strumienie logów odpowiadają z `bodies`. */
function withLogs(bodies: Record<string, string>) {
  const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
  const inner = fetchMock.getMockImplementation();
  const urls: string[] = [];
  fetchMock.mockImplementation(async (input, init) => {
    const url = String(input);
    const match = /\/v1\/admin\/logs\/([a-z-]+)\/stream/.exec(url);
    if (!match) return (inner as NonNullable<typeof inner>)(input, init);
    urls.push(url);
    return sse(bodies[match[1]] ?? event("status", { status: "ok", detail: null }));
  });
  return urls;
}

const OK = event("status", { status: "ok", detail: null }) + event("logs", { items: [ENTRY] });

describe("Logi (admin)", () => {
  it("kliknięty identyfikator żądania filtruje także zakładkę Ragger", async () => {
    const user = userEvent.setup();
    const urls = withLogs({ "bot-core": OK });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Logi" }));

    await user.click(await screen.findByRole("button", { name: /turn finished/ }));
    expect(screen.getByText(/"intent": "fees_question"/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "żądanie req-1234" }));
    await user.click(screen.getByRole("tab", { name: "Ragger" }));

    expect(screen.getByLabelText("Żądanie")).toHaveValue("req-12345678");
    await waitFor(() =>
      expect(urls.some((u) => u.includes("/ragger/stream?request_id=req-12345678"))).toBe(true),
    );
  });

  it("brak scope logs w kluczu Raggera jest opisany, a wiersz tury prowadzi do Debug", async () => {
    const user = userEvent.setup();
    const detail = "brak uprawnienia logs w kluczu Raggera";
    withLogs({ "bot-core": OK, ragger: event("status", { status: "forbidden", detail }) });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Logi" }));

    await user.click(screen.getByRole("tab", { name: "Ragger" }));
    expect(await within(screen.getByRole("tabpanel")).findByRole("alert")).toHaveTextContent(
      detail,
    );

    await user.click(screen.getByRole("tab", { name: "Bot-core" }));
    await user.click(await screen.findByRole("button", { name: "Tura 1 w Debug" }));
    expect(await screen.findByRole("heading", { name: "Debug" })).toBeInTheDocument();
  });

  it("zwykły użytkownik nie widzi pozycji Logi", async () => {
    fakeBotCore([() => sse("")], { me: { ...ADMIN, role: "user" } });
    render(<App />);
    await screen.findByRole("button", { name: "Czat" });
    expect(screen.queryByRole("button", { name: "Logi" })).not.toBeInTheDocument();
  });
});
