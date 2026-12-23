import { describe, expect, it } from "vitest";
import {
  appendSentence,
  botTextFromFinalAnswer,
  debugTurnIndexForTranscript,
} from "./finalAnswerText";

describe("botTextFromFinalAnswer", () => {
  it("uses knowledge_answer sentences as the amount source of truth", () => {
    const streamed = "Wypłata kosztuje 99 zł.\nŹródło: Taryfa opłat.";
    const final = botTextFromFinalAnswer(streamed, {
      sentences: ["Wypłata za granicą kosztuje 3% kwoty, nie mniej niż 10,50 zł."],
      sources: [0],
    });
    expect(final).toContain("10,50");
    expect(final).not.toContain("99 zł");
    expect(final).toContain("Źródło: Taryfa opłat.");
  });

  it("keeps every source on its own line with its page number", () => {
    const streamed = [
      "Wypłata kosztuje 5 zł.",
      "Źródło: Regulamin PKO BP S.A., s. 6.",
      "Źródło: Przewodnik, s. 17.",
    ].reduce(appendSentence, "");
    expect(botTextFromFinalAnswer(streamed, { sentences: ["Wypłata kosztuje 5 zł."] })).toBe(
      "Wypłata kosztuje 5 zł.\nŹródło: Regulamin PKO BP S.A., s. 6.\nŹródło: Przewodnik, s. 17.",
    );
  });

  it("keeps streamed text when answer was rejected", () => {
    const streamed = "Nie mam tej informacji w dostępnych źródłach.";
    expect(
      botTextFromFinalAnswer(streamed, {
        sentences: ["Wypłata kosztuje 5 zł."],
        rejected: "ungrounded_number",
      }),
    ).toBe(streamed);
  });
});

describe("debugTurnIndexForTranscript", () => {
  it("maps bot transcript rows to Debug turn indices", () => {
    const transcript = [{ role: "user" }, { role: "bot" }, { role: "user" }, { role: "bot" }];
    expect(debugTurnIndexForTranscript(transcript, 1)).toBe(0);
    expect(debugTurnIndexForTranscript(transcript, 3)).toBe(1);
  });
});
