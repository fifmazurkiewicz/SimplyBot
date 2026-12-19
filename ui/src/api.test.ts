import { afterEach, describe, expect, it, vi } from "vitest";
import {
  asProductId,
  citationDetails,
  createConversation,
  dedupeCitations,
  productLabel,
  streamTurn,
} from "./api";
import { event, final, sse } from "./test/fakeServer";

async function collect(body: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => sse(body)),
  );
  const out = [];
  for await (const ev of streamTurn("c1", "Halo", new AbortController().signal)) out.push(ev);
  return out;
}

async function kinds(body: string) {
  return (await collect(body)).map((ev) => ev.kind);
}

afterEach(() => vi.unstubAllGlobals());

describe("streamTurn", () => {
  it("ignores unknown events even when their data is not JSON", async () => {
    expect(
      await kinds(
        `event: progress\ndata: not json\n\n${event("sentence", { text: "a" })}${final()}`,
      ),
    ).toEqual(["sentence", "final"]);
  });

  it("stops at final and ignores anything sent after it", async () => {
    expect(
      await kinds(
        `${event("sentence", { text: "a" })}${final()}${event("sentence", { text: "b" })}`,
      ),
    ).toEqual(["sentence", "final"]);
  });

  it("rejects a sentence whose text is not a string", async () => {
    await expect(kinds(`${event("sentence", { text: 42 })}${final()}`)).rejects.toThrow();
  });

  it("normalizuje citations z final do listy odnośników wiedzy", async () => {
    const cite = {
      doc_id: "d1",
      title: "TOiP",
      locator: "pkt 1",
    };
    const events = await collect(
      `${event("sentence", { text: "Odpowiedź." })}${final({
        citations: [cite, { doc_id: 1 }, null, "x", { doc_id: "e", title: "  ", locator: "" }],
      })}`,
    );
    const last = events.at(-1);
    expect(last?.kind).toBe("final");
    if (last?.kind === "final") expect(last.final.citations).toEqual([cite]);
  });

  it("brak citations w final daje pustą listę", async () => {
    const events = await collect(
      `${event("sentence", { text: "x" })}event: final\ndata: {"intent":"meta","route":"meta","end_conversation":false}\n\n`,
    );
    const last = events.at(-1);
    expect(last?.kind).toBe("final");
    if (last?.kind === "final") expect(last.final.citations).toEqual([]);
  });

  it("czyta product_id z final (kontrakt bot-core)", async () => {
    const events = await collect(
      `${event("sentence", { text: "Ok." })}${final({ product_id: "pko_konto_dla_mlodych" })}`,
    );
    const last = events.at(-1);
    expect(last?.kind).toBe("final");
    if (last?.kind === "final") expect(last.final.product_id).toBe("pko_konto_dla_mlodych");
  });

  it("brak product_id w final → null", async () => {
    const events = await collect(`${event("sentence", { text: "x" })}${final()}`);
    const last = events.at(-1);
    expect(last?.kind).toBe("final");
    if (last?.kind === "final") expect(last.final.product_id).toBeNull();
  });

  it("F5: clarification_needed z final lub knowledge_answer", async () => {
    const fromFlag = await collect(
      `${event("sentence", { text: "x" })}${final({ clarification_needed: true })}`,
    );
    const flagFinal = fromFlag.at(-1);
    expect(flagFinal?.kind).toBe("final");
    if (flagFinal?.kind === "final") expect(flagFinal.final.clarification_needed).toBe(true);

    const fromAnswer = await collect(
      `${event("sentence", { text: "x" })}${final({
        knowledge_answer: { needs_clarification: true },
      })}`,
    );
    const answerFinal = fromAnswer.at(-1);
    expect(answerFinal?.kind).toBe("final");
    if (answerFinal?.kind === "final") expect(answerFinal.final.clarification_needed).toBe(true);
  });
});

describe("product_id helper / createConversation", () => {
  it("asProductId i productLabel", () => {
    expect(asProductId("  pko_konto_za_zero ")).toBe("pko_konto_za_zero");
    expect(asProductId("")).toBeNull();
    expect(asProductId(null)).toBeNull();
    expect(productLabel("pko_konto_za_zero")).toBe("PKO Konto za Zero");
    expect(productLabel("nieznany")).toBe("nieznany");
  });

  it("createConversation normalizuje product_id z odpowiedzi", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json(
          {
            conversation_id: "c1",
            greeting: "Cześć",
            product_id: "konto_aurum",
          },
          { status: 201 },
        ),
      ),
    );
    await expect(createConversation(new AbortController().signal)).resolves.toEqual({
      conversation_id: "c1",
      greeting: "Cześć",
      product_id: "konto_aurum",
    });
  });
});

describe("citationDetails (RG-CITATION-SCHEMA)", () => {
  const base = { doc_id: "d", title: "Taryfa", locator: "Taryfa, s. 4" };

  it("pokazuje zakres stron, sekcję i skrót wersji treści", () => {
    expect(
      citationDetails({
        ...base,
        page: 4,
        page_end: 6,
        section: "6. Przelewy krajowe",
        content_hash: "a".repeat(64),
      }),
    ).toBe("strony 4–6 · sekcja: 6. Przelewy krajowe · wersja treści: aaaaaaaa");
  });

  it("starsza odpowiedź bez pól strukturalnych nie dodaje niczego", () => {
    expect(citationDetails(base)).toBeNull();
    expect(citationDetails({ ...base, page: 4 })).toBeNull();
  });

  it("dedupe: ta sama etykieta w innej wersji treści to osobne źródło", () => {
    const v1 = { ...base, content_hash: "1".repeat(64) };
    const v2 = { ...base, content_hash: "2".repeat(64) };
    expect(dedupeCitations([v1, { ...v1 }, v2])).toEqual([v1, v2]);
    expect(dedupeCitations([base, { ...base }])).toEqual([base]);
  });
});
