import type { ReactNode } from "react";

interface AttributionLink {
  title: string;
  url: string;
}

function linksFrom(knowledgeAnswer: Record<string, unknown> | null | undefined): AttributionLink[] {
  const raw = knowledgeAnswer?.attribution_links;
  if (!Array.isArray(raw)) return [];
  return raw.filter(
    (l): l is AttributionLink =>
      typeof l?.title === "string" && typeof l?.url === "string" && /^https?:\/\//i.test(l.url),
  );
}

/**
 * SB-answer-attribution: „Na podstawie „Tytuł”, …” — tytuł jest linkiem do `source_url`
 * (z ramki `knowledge_answer.attribution_links`); bez URL zostaje sam tytuł.
 */
export function AttributedText({
  text,
  knowledgeAnswer,
}: {
  text: string;
  knowledgeAnswer: Record<string, unknown> | null | undefined;
}) {
  const parts: ReactNode[] = [];
  let rest = text;
  for (const link of linksFrom(knowledgeAnswer)) {
    const needle = `„${link.title}”`;
    const at = rest.indexOf(needle);
    if (at < 0) continue;
    parts.push(rest.slice(0, at + 1));
    parts.push(
      <a key={link.url} href={link.url} target="_blank" rel="noreferrer noopener">
        {link.title}
      </a>,
    );
    rest = rest.slice(at + needle.length - 1);
  }
  if (parts.length === 0) return <>{text}</>;
  return (
    <>
      {parts}
      {rest}
    </>
  );
}
