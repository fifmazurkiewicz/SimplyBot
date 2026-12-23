import { describe, expect, it } from "vitest";
import {
  botTextFromFinalAnswer,
  debugTurnIndexForTranscript,
} from "./finalAnswerText";

describe("botTextFromFinalAnswer", () => {
  it("uses knowledge_answer sentences as the amount source of truth", () => {
    const streamed = "Wypłata kosztuje 99 zł.";
    const final = botTextFromFinalAnswer(streamed, {
      sentences: [
        "Wypłata za granicą kosztuje 3% kwoty, nie mniej niż 10,50 zł.",
      ],
      sources: [0],
    });
    expect(final).toContain("10,50");
    expect(final).not.toContain("99 zł");
    expect(final).not.toContain("Źródło:");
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
    const transcript = [
      { role: "user" },
      { role: "bot" },
      { role: "user" },
      { role: "bot" },
    ];
    expect(debugTurnIndexForTranscript(transcript, 1)).toBe(0);
    expect(debugTurnIndexForTranscript(transcript, 3)).toBe(1);
  });
});
