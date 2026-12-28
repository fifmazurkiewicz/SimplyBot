import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { DebugView } from "./DebugView";
import { fakeBotCore, sse } from "./test/fakeServer";

const DEBUG_BODY = {
  conversation_id: "c-debug",
  channel: "text" as const,
  created_at: "2026-12-06T10:00:00Z",
  product_id: null,
  profile_id: null,
  turns: [
    {
      index: 0,
      user_text: "Ile kosztuje wypłata?",
      bot_text: "Za granicą 10 zł.",
      intent: "fees_question",
      debug: {
        prompts: [{ kind: "classifier", version: "abc", text: "PROMPT" }],
        classifier: {
          input: { message: "Ile kosztuje wypłata?" },
          output: { intent: "fees_question", confidence: 0.9 },
        },
        ragger: {
          request: { endpoint: "/v1/search", query: "wypłata", headers: { Authorization: "***" } },
          response: {
            status: "ok",
            hits: [{ doc_id: "d1", score: 0.8 }],
            stages: {
              timings_ms: { bm25_knn: 41, gemini_decisions: 388, total: 790 },
              decision_rejected: [{ chunk_id: "c9", reason: "off_topic" }],
            },
          },
        },
        query_rewrite: {
          original: "a ile sam blik?",
          rewrite: "Ile kosztuje przelew BLIK w PKO Konto za Zero?",
          latency_ms: 640,
          fallback: false,
          fallback_reason: null,
          query: "Ile kosztuje przelew BLIK w PKO Konto za Zero?",
        },
        bank_actions: [],
        outcome: { reason: "answer_with_citation", final_text: "Za granicą 10 zł." },
        dialog_state: { product_id: null, channel: "text" },
        turn_total_ms: 120,
      },
    },
  ],
};

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubDebugFetch(body: unknown = DEBUG_BODY) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo) => {
      const url = String(input);
      if (url.includes("/debug")) {
        return new Response(JSON.stringify(body), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      if (url.includes("/v1/admin/conversations")) {
        return new Response(
          JSON.stringify({
            conversations: [
              {
                conversation_id: "c-debug",
                channel: "text",
                created_at: "2026-12-06T10:00:00Z",
                escalated: false,
                summary: "Ile kosztuje wypłata?",
              },
            ],
          }),
          { status: 200, headers: { "content-type": "application/json" } },
        );
      }
      return new Response("not found", { status: 404 });
    }),
  );
}

describe("DebugView", () => {
  it("SB-turn-timeout-stage: pokazuje czasy etapów i etap, który przekroczył limit", async () => {
    const body = structuredClone(DEBUG_BODY);
    Object.assign(body.turns[0].debug, {
      outcome: { reason: "technical:timeout:answer_llm", final_text: "x" },
      timing: {
        stages: { classify_ms: 900, rewrite_ms: 1576, ragger_ms: 1418, answer_llm_ms: 8100 },
        turn_limit_ms: 12000,
        timeout_stage: "answer_llm",
      },
    });
    stubDebugFetch(body);
    render(<DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />);
    const timing = await screen.findByRole("region", { name: "Czasy etapów" });
    expect(
      within(timing).getByText(/Odpowiedź LLM: 8100 ms — przekroczono limit tury/),
    ).toBeInTheDocument();
    expect(within(timing).getByText(/Ragger: 1418 ms$/)).toBeInTheDocument();
    expect(within(timing).getByText("Limit tury: 12000 ms")).toBeInTheDocument();
  });

  it("SB-debug-ttft: pokazuje TTFT, tokeny i tok/s, a brak TTFT pomija", async () => {
    const body = structuredClone(DEBUG_BODY);
    Object.assign(body.turns[0].debug, {
      timing: {
        stages: {
          classify_ms: 900,
          answer_llm_ms: 2625,
          answer_ttft_ms: 1840,
          rewrite_ttft_ms: null,
        },
        llm: {
          classify_ms: { total_ms: 880, ttft_ms: null, output_tokens: 0, tokens_per_s: null },
          answer_llm_ms: {
            llm_request_ms: 1200,
            total_ms: 2600,
            ttft_ms: 640,
            output_tokens: 180,
            tokens_per_s: 69,
          },
        },
      },
    });
    stubDebugFetch(body);
    render(<DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />);
    const timing = await screen.findByRole("region", { name: "Czasy etapów" });
    expect(
      within(timing).getByText(
        "Odpowiedź LLM: 2625 ms (wysłanie od startu tury: 1200 ms, pierwszy token: 640 ms, 180 tokenów, 69 tok/s)",
      ),
    ).toBeInTheDocument();
    expect(within(timing).getByText("Klasyfikator: 900 ms")).toBeInTheDocument();
    expect(
      within(timing).getByText("Pierwszy token odpowiedzi (od startu tury): 1840 ms"),
    ).toBeInTheDocument();
    expect(within(timing).queryByText(/Pierwszy token przepisania/)).not.toBeInTheDocument();
  });

  it("SB-debug-cache: pokazuje tokeny z cache także gdy 0, brak pola pomija", async () => {
    const body = structuredClone(DEBUG_BODY);
    Object.assign(body.turns[0].debug, {
      timing: {
        stages: { rewrite_ms: 400, answer_llm_ms: 2600 },
        llm: {
          rewrite_ms: { total_ms: 400, prompt_tokens: 700, cached_tokens: null },
          answer_llm_ms: { total_ms: 2600, prompt_tokens: 9000, cached_tokens: 0 },
        },
      },
    });
    stubDebugFetch(body);
    render(<DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />);
    const timing = await screen.findByRole("region", { name: "Czasy etapów" });
    expect(
      within(timing).getByText("Odpowiedź LLM: 2600 ms (wejście: 9000 tokenów, z cache: 0)"),
    ).toBeInTheDocument();
    expect(
      within(timing).getByText("Przepisanie pytania: 400 ms (wejście: 700 tokenów)"),
    ).toBeInTheDocument();
  });

  it("SB-debug-abstain-reason: pokazuje, czemu bot odmówił", async () => {
    const body = structuredClone(DEBUG_BODY);
    Object.assign(body.turns[0].debug, {
      answer: {
        outcome: "abstained",
        abstain_reason: "wrong_product",
        detail: "brak dokumentów produktu: Konto dla Młodych",
        documents: ["Regulamin Konta bez Granic"],
        model: {
          sentences: [],
          sources: [],
          reason: "dokumenty dotyczą Konta bez Granic, pytanie o Konto dla Młodych",
        },
      },
    });
    stubDebugFetch(body);
    render(<DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />);
    const block = await screen.findByRole("region", { name: "Dlaczego brak odpowiedzi" });
    expect(within(block).getByText(/innego produktu/)).toBeInTheDocument();
    expect(within(block).getByText(/pytanie o Konto dla Młodych/)).toBeInTheDocument();
    expect(within(block).getByText(/Regulamin Konta bez Granic/)).toBeInTheDocument();
  });

  it("SB-debug-abstain-reason: bez bloku odmowy przy udanej odpowiedzi", async () => {
    const body = structuredClone(DEBUG_BODY);
    Object.assign(body.turns[0].debug, {
      answer: { outcome: "answered", abstain_reason: null, model: { sentences: ["x"] } },
    });
    stubDebugFetch(body);
    render(<DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />);
    await screen.findByText(/Tura 1/);
    expect(screen.queryByRole("region", { name: "Dlaczego brak odpowiedzi" })).toBeNull();
  });

  it("renderuje turę i zwija sekcje", async () => {
    const user = userEvent.setup();
    stubDebugFetch();

    render(<DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />);

    expect(await screen.findByRole("heading", { name: "Debug" })).toBeInTheDocument();
    const turn = await screen.findByText(/Tura 1/);
    expect(turn).toBeInTheDocument();
    expect(screen.getByText(/Klient:/)).toBeInTheDocument();

    const prompts = screen.getByText("Prompty");
    const details = prompts.closest("details");
    expect(details).not.toBeNull();
    expect(details?.open).toBe(false);
    await user.click(prompts);
    expect(details?.open).toBe(true);
    const promptsPanel = details as HTMLElement;
    expect(within(promptsPanel).getByText(/classifier/)).toBeInTheDocument();
    expect(within(promptsPanel).getByRole("button", { name: "Kopiuj" })).toBeInTheDocument();
  });

  it("SB-debug-accordion: sekcje rozwijają się i zwijają niezależnie", async () => {
    const user = userEvent.setup();
    stubDebugFetch();
    const { rerender } = render(
      <DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />,
    );
    await screen.findByText(/Tura 1/);

    const section = (name: string) =>
      screen.getByText(name).closest("details") as HTMLDetailsElement;
    const turn = screen.getByText(/Tura 1/).closest("details") as HTMLDetailsElement;
    await user.click(screen.getByText("Prompty"));
    await user.click(screen.getByText("Klasyfikator"));
    await waitFor(() => expect(section("Klasyfikator").open).toBe(true));
    expect(section("Prompty").open).toBe(true);

    await user.click(screen.getByText("Prompty"));
    await waitFor(() => expect(section("Prompty").open).toBe(false));
    expect(section("Klasyfikator").open).toBe(true);
    expect(section("Wynik / powód").open).toBe(true);
    expect(turn.open).toBe(true);

    // Odświeżenie danych (rozmowa pobrana ponownie) nie resetuje stanu sekcji.
    rerender(<DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />);
    await screen.findByText(/Tura 1/);
    expect(section("Prompty").open).toBe(false);
    expect(section("Klasyfikator").open).toBe(true);
  });

  it("SB-gemini-decisions-fields: pokazuje czas decyzji i odrzuconych", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo) => {
        if (String(input).includes("/debug")) return Response.json(DEBUG_BODY);
        return Response.json({
          conversations: [
            {
              conversation_id: "c-debug",
              channel: "text",
              created_at: "2026-12-06T10:00:00Z",
              escalated: false,
              summary: "Ile kosztuje wypłata?",
            },
          ],
        });
      }),
    );
    render(<DebugView onSessionExpired={() => undefined} />);
    const block = (await screen.findByText("Etapy Raggera (gemini_decisions)")).closest("details");
    const panel = block as HTMLDetailsElement;
    expect(panel.open).toBe(true);
    expect(within(panel).getByText(/"gemini_decisions": 388/)).toBeInTheDocument();
    expect(within(panel).getByText(/off_topic/)).toBeInTheDocument();
  });

  it("D-110: pokazuje oryginał, przepisanie, czas, fallback i query do Raggera", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo) => {
        const url = String(input);
        if (url.includes("/debug")) return Response.json(DEBUG_BODY);
        return Response.json({
          conversations: [
            {
              conversation_id: "c-debug",
              channel: "text",
              created_at: "2026-12-06T10:00:00Z",
              escalated: false,
              summary: "Ile kosztuje wypłata?",
            },
          ],
        });
      }),
    );
    render(<DebugView onSessionExpired={() => undefined} />);
    const block = (await screen.findByText("Query rewrite (D-110)")).closest("details");
    expect(block?.open).toBe(true);
    const panel = block as HTMLElement;
    expect(within(panel).getByText(/a ile sam blik\?/)).toBeInTheDocument();
    expect(within(panel).getByText(/"latency_ms": 640/)).toBeInTheDocument();
    expect(within(panel).getByText(/"fallback": false/)).toBeInTheDocument();
    expect(within(panel).getByText(/"query": "Ile kosztuje przelew BLIK/)).toBeInTheDocument();
  });

  it("lists stage times in turn order, with unknown stages last", async () => {
    const body = structuredClone(DEBUG_BODY);
    Object.assign(body.turns[0].debug, {
      timing: {
        stages: {
          zzz_nowy_ms: 11,
          tts_ms: 10,
          tts_first_audio_ms: 9,
          tts_first_sentence_ms: 8,
          answer_ttft_ms: 7,
          answer_llm_ms: 6,
          ragger_ms: 5,
          rewrite_ttft_ms: 4,
          rewrite_ms: 3,
          classify_ms: 2,
          stt_ms: 1,
          aaa_nowy_ms: 12,
        },
      },
    });
    stubDebugFetch(body);
    render(<DebugView onSessionExpired={() => undefined} initialConversationId="c-debug" />);

    const timing = await screen.findByRole("region", { name: "Czasy etapów" });
    const rows = within(timing)
      .getAllByRole("listitem")
      .map((row) => row.textContent);
    expect(rows).toEqual([
      "STT: 1 ms",
      "Klasyfikator: 2 ms",
      "Przepisanie pytania: 3 ms",
      "Pierwszy token przepisania (od wysłania zapytania): 4 ms",
      "Ragger: 5 ms",
      "Odpowiedź LLM: 6 ms",
      "Pierwszy token odpowiedzi (od startu tury): 7 ms",
      "Pierwsze zdanie do TTS (od startu tury): 8 ms",
      "Pierwsze audio TTS: 9 ms",
      "TTS: 10 ms",
      "zzz_nowy_ms: 11 ms",
      "aaa_nowy_ms: 12 ms",
    ]);
  });
});

describe("App Debug nav", () => {
  it("pokazuje zakładkę Debug tylko adminowi", async () => {
    const user = userEvent.setup();
    const base = fakeBotCore([() => sse("")], {
      me: { id: "a", login: "admin", role: "admin", must_change_password: false },
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo, init?: RequestInit) => {
        const url = String(input);
        if (url.includes("/v1/admin/conversations") && url.includes("/debug")) {
          return new Response(JSON.stringify(DEBUG_BODY), {
            status: 200,
            headers: { "content-type": "application/json" },
          });
        }
        if (url.includes("/v1/admin/conversations")) {
          return new Response(
            JSON.stringify({
              conversations: [
                {
                  conversation_id: "c-debug",
                  channel: "text",
                  created_at: "2026-12-06T10:00:00Z",
                  escalated: false,
                  summary: "Ile kosztuje wypłata?",
                },
              ],
            }),
            { status: 200, headers: { "content-type": "application/json" } },
          );
        }
        return base(input, init);
      }),
    );

    render(<App />);
    expect(await screen.findByRole("button", { name: "Debug" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Debug" }));
    expect(await screen.findByRole("heading", { name: "Debug" })).toBeInTheDocument();
  });
});
