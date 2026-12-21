import type { ReactNode } from "react";

const MD_LINK = /\[([^\]\n]{1,300})\]\((https?:\/\/[^\s)]{1,2048})\)/gi;

/**
 * SB-attribution-via-prompt: przypisanie „Na podstawie dokumentu [Tytuł](url), …” pisze model
 * (instrukcja w prompcie). Renderujemy tylko linki markdown http(s); reszta tekstu zostaje
 * zwykłym tekstem (bez innego markdown, bez HTML).
 */
export function AttributedText({ text }: { text: string }) {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(MD_LINK)) {
    const at = m.index ?? 0;
    if (at > last) parts.push(text.slice(last, at));
    parts.push(
      <a key={`${at}-${m[2]}`} href={m[2]} target="_blank" rel="noreferrer noopener">
        {m[1]}
      </a>,
    );
    last = at + m[0].length;
  }
  if (parts.length === 0) return <>{text}</>;
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts}</>;
}
