/**
 * H2/W7: treść tury (zwłaszcza kwoty) bierze się z finalnej ramki `knowledge_answer`,
 * nie z chwilowego tekstu strumienia.
 */
export function appendSentence(text: string, sentence: string): string {
  if (!text) return sentence;
  return joinSentences([text, sentence]);
}

/** D-154: blok Markdown (tabela, lista) idzie w osobnym akapicie, zwykłe zdania po spacji. */
export function joinSentences(parts: string[]): string {
  return parts.some((s) => s.includes("\n")) ? parts.join("\n\n") : parts.join(" ");
}

export function botTextFromFinalAnswer(
  streamedText: string,
  knowledgeAnswer: Record<string, unknown> | null | undefined,
): string {
  if (!knowledgeAnswer || knowledgeAnswer.rejected) return streamedText;
  const raw = knowledgeAnswer.sentences;
  if (!Array.isArray(raw) || raw.length === 0) return streamedText;
  const answerParts = raw.filter((s): s is string => typeof s === "string" && s.trim() !== "");
  if (answerParts.length === 0) return streamedText;
  return joinSentences(answerParts);
}

/** Indeks tury Debug (pary user→bot) dla pozycji w transkrypcie admina. */
export function debugTurnIndexForTranscript(
  transcript: ReadonlyArray<{ role: string }>,
  messageIndex: number,
): number {
  let index = -1;
  let awaitingBot = false;
  for (let i = 0; i < transcript.length; i += 1) {
    const row = transcript[i];
    if (row.role === "user") {
      awaitingBot = true;
      continue;
    }
    if (row.role === "bot" && awaitingBot) {
      index += 1;
      if (i === messageIndex) return index;
      awaitingBot = false;
    }
  }
  return Math.max(index, 0);
}
