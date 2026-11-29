import { describe, expect, it, vi } from "vitest";
import { streamTurn } from "./api";
import { event, final, sse } from "./test/fakeServer";

async function kinds(body: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => sse(body)),
  );
  const out = [];
  for await (const ev of streamTurn("c1", "Halo", new AbortController().signal)) out.push(ev.kind);
  return out;
}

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
});
