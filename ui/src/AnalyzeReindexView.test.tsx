import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AnalyzeReindexView } from "./AnalyzeReindexView";
import type { ReviewItem, Session } from "./analyzeApi";
import { changeKind, wordDiff } from "./wordDiff";

const BASE = "/v1/analyze-reindex/groups/testowa/sessions";

const session = (over: Partial<Session> = {}): Session => ({
  session_id: "s1",
  state: "review",
  cost: { spent_usd: 0.03, limit_usd: 1 },
  documents_total: 1,
  plan: null,
  ...over,
});

const item = (over: Partial<ReviewItem> = {}): ReviewItem => ({
  item_id: "i1",
  kind: "chunk",
  title: "Wypłata",
  text: "Wypłata: 7 zł.",
  product: "Konto Testowe",
  doc_type: "cennik",
  source: { doc_id: "d1", doc_title: "Cennik", page: 2, original_text: "Wypłata: 5 zł." },
  verification: {
    status: "flagged",
    checks: [
      { check: "number_in_source", result: "fail", flag: "number_not_in_source", value: "7 zł" },
    ],
  },
  status: "pending",
  revision: 1,
  edited: false,
  ...over,
});

type Reply = { status?: number; body: unknown; headers?: Record<string, string> };
type Route = Reply | Reply[]; // tablica = kolejne odpowiedzi na kolejne żądania
let calls: { method: string; url: string; body: unknown }[];

/** Atrapa fetch: `METODA ścieżka` → odpowiedź; strumień zdarzeń z podanego tekstu. */
function serve(routes: Record<string, Route>, events = "") {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init: RequestInit = {}) => {
      const url = input.split("?")[0];
      const method = init.method ?? "GET";
      calls.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : undefined });
      if (url.endsWith("/events")) {
        // Strumień zostaje otwarty jak na serwerze (bez ponawiania w teście).
        const stream = new ReadableStream({
          start(controller) {
            controller.enqueue(new TextEncoder().encode(events));
          },
        });
        return new Response(stream);
      }
      const found = routes[`${method} ${url}`] ?? { status: 404, body: { detail: "not_found" } };
      const reply = Array.isArray(found) ? (found.length > 1 ? found.shift() : found[0]) : found;
      return new Response(JSON.stringify(reply?.body), {
        status: reply?.status ?? 200,
        headers: reply?.headers,
      });
    }),
  );
}

function routes(current: Session, items: ReviewItem[] = [], extra: Record<string, Route> = {}) {
  return {
    [`GET ${BASE}`]: { body: { items: [current] } },
    [`GET ${BASE}/s1`]: { body: current },
    [`GET ${BASE}/s1/messages`]: { body: { items: [] } },
    [`GET ${BASE}/s1/items`]: { body: { items, last_seq: 0 } },
    ...extra,
  };
}

const view = () =>
  render(
    <AnalyzeReindexView
      groupId="testowa"
      groupName="Testowa"
      onClose={() => {}}
      onSessionExpired={() => {}}
    />,
  );

beforeEach(() => vi.unstubAllGlobals());

describe("asystent porządkowania danych", () => {
  it("startuje dopiero po kliknięciu, z limitem kosztu użytkownika", async () => {
    serve({
      [`GET ${BASE}`]: { body: { items: [] } },
      [`POST ${BASE}`]: { status: 202, body: session({ state: "analyzing" }) },
    });
    view();
    const limit = await screen.findByLabelText("Limit kosztu (USD)");
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(0);
    await userEvent.clear(limit);
    await userEvent.type(limit, "0,5");
    await userEvent.click(screen.getByRole("button", { name: "Rozpocznij analizę" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({ max_cost_usd: 0.5 }),
    );
  });

  it("nie akceptuje planu bez zgody na koszt i zakres", async () => {
    const plan = {
      plan_id: "p1",
      version: 1,
      operations: [{ op_id: "o1", description: "Usunięcie powtórzeń" }],
      estimate: { cost_usd_min: 0.1, cost_usd_max: 0.4, duration_s: 120, items: 3 },
    };
    const current = session({ state: "awaiting_plan_approval", plan });
    serve(
      routes(current, [], { [`POST ${BASE}/s1/plan/approve`]: { status: 202, body: current } }),
    );
    view();
    const approve = await screen.findByRole("button", { name: "Akceptuję plan i reindeksację" });
    expect(approve).toBeDisabled();
    await userEvent.click(
      screen.getByRole("checkbox", { name: /0,40 USD i reindeksację: cała grupa „Testowa”/ }),
    );
    await userEvent.click(approve);
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        plan_id: "p1",
        confirm_cost_usd: 0.4,
      }),
    );
  });

  it("wysyła propozycję asystenta jednym kliknięciem", async () => {
    const current = session({ state: "awaiting_answers" });
    const message = {
      message_id: "m1",
      role: "assistant",
      content: "Znalazłem dwie wersje cennika.",
      proposals: [
        {
          proposal_id: "a",
          label: "Nowszy",
          answers: [{ question_id: "q1", value: "nowszy" }],
          recommended: true,
        },
      ],
    };
    serve(
      routes(current, [], {
        [`GET ${BASE}/s1/messages`]: { body: { items: [message] } },
        [`POST ${BASE}/s1/messages`]: {
          status: 202,
          body: {
            session: session({ state: "planning" }),
            message: { message_id: "m2", role: "user", content: "nowszy" },
          },
        },
      }),
    );
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Nowszy (polecane)" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        answers: [{ question_id: "q1", value: "nowszy" }],
        request_plan: false,
      }),
    );
    expect(await screen.findByText("Asystent układa plan…", { exact: false })).toBeVisible();
  });

  it("pokazuje zmiany ze strumienia i pominięte fragmenty", async () => {
    const changes = [
      { seq: 1, type: "item_added", item_id: "i1", item: item() },
      { seq: 2, type: "source_dropped", reason: "Powtórzony przypis" },
    ];
    serve(
      routes(session({ state: "running" })),
      changes.map((c) => `id: ${c.seq}\nevent: change\ndata: ${JSON.stringify(c)}\n\n`).join(""),
    );
    view();
    const list = await screen.findByRole("list", { name: "Treść do indeksu" });
    expect(within(list).getByText("7").closest("ins")).toHaveTextContent("[dodano]");
    expect(within(list).getByText("5").closest("del")).toHaveTextContent("[usunięto]");
    expect(screen.getByText("Powtórzony przypis")).toBeVisible();
    // Przed końcem pracy nie ma jeszcze decyzji.
    expect(screen.queryByRole("button", { name: "Akceptuj: Wypłata" })).toBeNull();
  });

  it("blokuje publikację do decyzji o oflagowanych, a potem pyta o potwierdzenie", async () => {
    serve(
      routes(session(), [item()], {
        [`PATCH ${BASE}/s1/items/i1`]: { body: item({ status: "rejected", revision: 2 }) },
        [`POST ${BASE}/s1/publish`]: { body: session({ state: "published" }) },
      }),
    );
    view();
    const publish = await screen.findByRole("button", { name: "Opublikuj" });
    expect(publish).toBeDisabled();
    await userEvent.click(await screen.findByRole("button", { name: "Odrzuć: Wypłata" }));
    await waitFor(() => expect(publish).toBeEnabled());
    await userEvent.click(publish);
    expect(calls.some((c) => c.url.endsWith("/publish"))).toBe(false);
    expect(screen.getByRole("button", { name: "Anuluj" })).toHaveFocus();
    await userEvent.click(screen.getByRole("button", { name: "Tak, opublikuj" }));
    expect(await screen.findByRole("button", { name: "Wycofaj" })).toBeVisible();
  });

  it("gdy po usunięciu nowa analiza nie rusza, mówi dlaczego i pozwala ponowić", async () => {
    const table = routes(session(), [item()], {
      [`DELETE ${BASE}/s1`]: { body: session({ state: "cancelled" }) },
      [`POST ${BASE}`]: { status: 409, body: { detail: "session_active" } },
    });
    serve(table);
    view();
    await userEvent.click(
      await screen.findByRole("button", { name: "Usuń analizę i zacznij od nowa" }),
    );
    table[`GET ${BASE}/s1`] = { body: session({ state: "cancelled" }) }; // serwer po DELETE
    await userEvent.click(screen.getByRole("button", { name: "Tak, usuń i zacznij od nowa" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("trwa już inna analiza");
    expect(screen.getByRole("button", { name: "Zacznij nową analizę" })).toBeEnabled();
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(1);
  });

  it("akceptuj wszystkie: pomija ręcznie poprawione i pokazuje częściowy sukces", async () => {
    const clean = { status: "verified", checks: [] } as ReviewItem["verification"];
    const one = item({ verification: clean });
    const two = item({ item_id: "i2", title: "Przelew", verification: clean });
    const manual = item({ item_id: "i3", title: "Karta", verification: clean, edited: true });
    serve(
      routes(session(), [one, two, manual], {
        [`PATCH ${BASE}/s1/items/i1`]: { body: { ...one, status: "accepted" } },
        [`PATCH ${BASE}/s1/items/i2`]: { status: 409, body: { detail: "revision_conflict" } },
      }),
    );
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Akceptuj wszystkie (2)" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nie zaakceptowano: 1.");
    expect(screen.getByText("Zaakceptowano 1 z 2.")).toBeVisible();
    expect(calls.filter((c) => c.method === "PATCH").map((c) => c.url)).toEqual([
      `${BASE}/s1/items/i1`,
      `${BASE}/s1/items/i2`,
    ]);
  });

  const clean = { status: "verified", checks: [] } as ReviewItem["verification"];
  const pair = () => [
    item({ verification: clean }),
    item({ item_id: "i2", title: "Przelew", verification: clean }),
  ];

  it("akceptuj wszystkie: gdy jest endpoint zbiorczy, wysyła jedno żądanie", async () => {
    serve(
      routes(session(), pair(), {
        [`POST ${BASE}/s1/items/bulk`]: { body: { updated: ["i1", "i2"], skipped: [] } },
      }),
    );
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Akceptuj wszystkie (2)" }));
    expect(await screen.findByText("Zaakceptowano 2 z 2.")).toBeVisible();
    expect(calls.filter((c) => c.method !== "GET")).toEqual([
      {
        method: "POST",
        url: `${BASE}/s1/items/bulk`,
        body: { item_ids: ["i1", "i2"], status: "accepted", include_flagged: false },
      },
    ]);
  });

  it("akceptuj wszystkie: po 429 czeka i ponawia, aż wszystko się zaakceptuje", async () => {
    const [one, two] = pair();
    const limited = {
      status: 429,
      headers: { "Retry-After": "0" },
      body: { detail: "rate_limited" },
    };
    serve(
      routes(session(), [one, two], {
        [`PATCH ${BASE}/s1/items/i1`]: [limited, { body: { ...one, status: "accepted" } }],
        [`PATCH ${BASE}/s1/items/i2`]: [limited, limited, { body: { ...two, status: "accepted" } }],
      }),
    );
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Akceptuj wszystkie (2)" }));
    expect(await screen.findByText("Zaakceptowano 2 z 2.")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(calls.filter((c) => c.method === "PATCH")).toHaveLength(5);
  });

  it("akceptuj wszystkie: nieudane da się ponowić jednym przyciskiem", async () => {
    const [one, two] = pair();
    serve(
      routes(session(), [one, two], {
        [`PATCH ${BASE}/s1/items/i1`]: { body: { ...one, status: "accepted" } },
        [`PATCH ${BASE}/s1/items/i2`]: [
          { status: 502, body: { detail: "ragger_unavailable" } },
          { body: { ...two, status: "accepted" } },
        ],
      }),
    );
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Akceptuj wszystkie (2)" }));
    expect(await screen.findByText("Zaakceptowano 1 z 2.")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Ponów nieudane (1)" }));
    expect(await screen.findByText("Zaakceptowano 1 z 1.")).toBeVisible();
    expect(screen.queryByRole("button", { name: /Ponów nieudane/ })).toBeNull();
  });

  it("po konflikcie edycji zostawia szkic i mówi, co się stało", async () => {
    serve(
      routes(session(), [item()], {
        [`PATCH ${BASE}/s1/items/i1`]: { status: 409, body: { detail: "revision_conflict" } },
      }),
    );
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Edytuj: Wypłata" }));
    const field = screen.getByLabelText("Treść: Wypłata");
    await userEvent.clear(field);
    await userEvent.type(field, "Moja wersja");
    await userEvent.click(screen.getByRole("button", { name: "Zapisz treść" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Asystent zmienił tę pozycję");
    expect(field).toHaveValue("Moja wersja");
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      text: "Moja wersja",
      base_revision: 1,
    });
  });

  it("doczytuje pytanie asystenta, gdy strumień zmienia stan bez powtórzenia wiadomości", async () => {
    const message = { message_id: "m1", role: "assistant", content: "Mam pytanie." };
    const asking = session({ state: "awaiting_answers" });
    let reads = 0;
    serve(
      routes(session({ state: "analyzing" }), [], {
        [`GET ${BASE}/s1/messages`]: {
          get body() {
            return { items: reads++ === 0 ? [] : [message] };
          },
        },
      }),
      `event: state\ndata: ${JSON.stringify(asking)}\n\n`,
    );
    view();
    expect(await screen.findByText("Mam pytanie.", { exact: false })).toBeVisible();
  });

  it("stawia oryginał obok zmiany i filtruje pozycje bez zmian", async () => {
    const same = item({
      item_id: "i2",
      title: "Przelew",
      text: "Przelew: 0 zł.",
      source: { doc_id: "d1", page: 3, original_text: "Przelew: 0 zł." },
      verification: { status: "verified", checks: [] },
    });
    const added = item({
      item_id: "i3",
      title: "Nowość",
      text: "Nowe zdanie.",
      source: { doc_id: "d1", page: 4, original_text: "" },
    });
    const changed = item({
      source: {
        doc_id: "d1",
        page: 2,
        original_text: "Wypłata: 5 zł.",
        original_chunk_ids: ["c-17"],
      },
    });
    serve(routes(session(), [changed, same, added]));
    view();
    const before = await screen.findByRole("figure", { name: "Oryginał: Wypłata" });
    const after = screen.getByRole("figure", { name: "Po zmianie: Wypłata" });
    expect(before).toHaveTextContent("s. 2 · fragment c-17");
    expect(before).toHaveTextContent("[usunięto] 5");
    expect(before).not.toHaveTextContent("7 zł");
    expect(after).toHaveTextContent("[dodano] 7");
    expect(after).not.toHaveTextContent("5");
    const row = (name: string) =>
      screen.getByRole("heading", { name }).closest("li") as HTMLElement;
    expect(within(row("Wypłata")).getByText("zmieniona")).toBeVisible();
    expect(within(row("Przelew")).getByText("bez zmian")).toBeVisible();
    expect(within(row("Nowość")).getByText("nowa")).toBeVisible();
    expect(screen.getByRole("figure", { name: "Oryginał: Nowość" })).toHaveTextContent(
      "Brak oryginału.",
    );

    await userEvent.click(screen.getByRole("checkbox", { name: "Tylko zmienione" }));
    expect(screen.queryByRole("heading", { name: "Przelew" })).toBeNull();
    expect(screen.getByRole("heading", { name: "Nowość" })).toBeVisible();
    await userEvent.click(screen.getByRole("checkbox", { name: "Tylko oflagowane" }));
    expect(screen.getByRole("heading", { name: "Wypłata" })).toBeVisible();
  });

  it("odświeża porównanie podczas ręcznej edycji", async () => {
    serve(routes(session(), [item()]));
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Edytuj: Wypłata" }));
    const after = screen.getByRole("figure", { name: "Po zmianie: Wypłata" });
    const field = within(after).getByLabelText("Treść: Wypłata");
    await userEvent.clear(field);
    expect(screen.getByText("usunięta")).toBeVisible();
    await userEvent.type(field, "Wypłata: 5 zł.");
    expect(screen.getByText("bez zmian")).toBeVisible();
    expect(after.querySelector("ins")).toBeNull();
    await userEvent.type(field, " Gratis.");
    expect(after.querySelector("ins")).toHaveTextContent("Gratis.");
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("mówi wprost, że dla bardzo długiego tekstu nie ma podświetlenia", async () => {
    const long = item({
      text: "b ".repeat(2000),
      source: { doc_id: "d1", page: 1, original_text: "a ".repeat(2000) },
    });
    serve(routes(session(), [long]));
    view();
    expect(await screen.findByText("Tekst za długi", { exact: false })).toBeVisible();
    expect(screen.getByText("zmieniona")).toBeVisible();
  });

  it("tłumaczy wyłączoną funkcję", async () => {
    serve({ [`GET ${BASE}`]: { status: 404, body: { detail: "feature_disabled" } } });
    view();
    expect(await screen.findByRole("alert")).toHaveTextContent("wyłączony na serwerze");
  });
});

describe("asystent porządkowania danych po częściowej porażce", () => {
  const progress = {
    documents_done: 2,
    documents_total: 2,
    items_done: 1,
    items_total: 1,
    warnings: ["Dokument Cennik: partia 3 fragm. nie została wygenerowana (kind=timeout)."],
    uncovered_chunk_ids: { d1: ["c1", "c2"], d2: ["c3"] },
  };

  it("przegląd z ostrzeżeniami: mówi, czego brakuje, i pozwala decydować oraz publikować", async () => {
    serve(
      routes(session({ progress }), [item()], {
        [`PATCH ${BASE}/s1/items/i1`]: { body: item({ status: "accepted", revision: 2 }) },
        [`POST ${BASE}/s1/publish`]: { body: session({ state: "published" }) },
      }),
    );
    view();
    const warnings = await screen.findByRole("region", { name: "Ostrzeżenia analizy" });
    expect(warnings).toHaveTextContent("Fragmenty nieprzeanalizowane (bez pozycji): 3");
    expect(warnings).toHaveTextContent("znikną z odpowiedzi bota");
    expect(warnings).toHaveTextContent("kind=timeout");
    expect(await screen.findByRole("button", { name: "Odrzuć: Wypłata" })).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Akceptuj: Wypłata" }));
    const publish = screen.getByRole("button", { name: "Opublikuj" });
    await waitFor(() => expect(publish).toBeEnabled());
    await userEvent.click(publish);
    expect(screen.getByRole("alertdialog")).toHaveTextContent("fragmenty bez pozycji: 3");
    await userEvent.click(screen.getByRole("button", { name: "Tak, opublikuj" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/publish"))).toBe(true),
    );
  });

  it("same ostrzeżenia bez listy fragmentów: i tak mówi o skutku publikacji", async () => {
    const restarted = { ...progress, uncovered_chunk_ids: undefined };
    serve(routes(session({ progress: restarted }), [item({ status: "accepted" })]));
    view();
    const publish = await screen.findByRole("button", { name: "Opublikuj" });
    await waitFor(() => expect(publish).toBeEnabled());
    await userEvent.click(publish);
    expect(screen.getByRole("alertdialog")).toHaveTextContent("znikną z odpowiedzi bota");
  });

  it("przegląd bez ostrzeżeń nie straszy", async () => {
    serve(routes(session(), [item()]));
    view();
    await screen.findByRole("button", { name: "Akceptuj: Wypłata" });
    expect(screen.queryByRole("region", { name: "Ostrzeżenia analizy" })).toBeNull();
  });

  const reason = "Dostawca modelu jest niedostępny. (etap generate, model x, http=402)";
  const failed = session({
    state: "failed",
    failure: { code: "llm_unavailable", message: reason },
  });

  it("porażka w trakcie pracy: podaje przyczynę i nie zostawia pozycji bez przycisków", async () => {
    serve(
      routes(session({ state: "running" }), [item()]),
      `event: state\ndata: ${JSON.stringify(failed)}\n\n`,
    );
    view();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(reason);
    expect(alert).toHaveTextContent("Nie ma czego akceptować");
    expect(screen.queryByRole("list", { name: "Treść do indeksu" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Opublikuj" })).toBeNull();
    expect(screen.getByRole("button", { name: "Zacznij nową analizę" })).toBeEnabled();
  });
});

describe("wordDiff", () => {
  it("rozpoznaje brak zmian, zmianę słowa, nową i usuniętą pozycję", () => {
    expect(changeKind("opłata 5 zł", "opłata  5 zł\n")).toBe("unchanged");
    expect(changeKind("opłata 5 zł", "opłata 7 zł")).toBe("changed");
    expect(changeKind(null, "nowe zdanie")).toBe("new");
    expect(changeKind("opłata 5 zł", " ")).toBe("removed");
  });

  it("zaznacza tylko zmienione słowa", () => {
    expect(wordDiff("opłata 5 zł", "opłata 7 zł")).toEqual([
      { type: "same", text: "opłata " },
      { type: "del", text: "5" },
      { type: "add", text: "7" },
      { type: "same", text: " zł" },
    ]);
  });

  it("rezygnuje przy bardzo długich tekstach", () => {
    expect(wordDiff("a ".repeat(2000), "b ".repeat(2000))).toBeNull();
  });
});
