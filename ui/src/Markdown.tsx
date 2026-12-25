import type { ReactNode } from "react";

/**
 * D-154: bezpieczny Markdown odpowiedzi w czacie bez zależności. Wynik to elementy Reacta
 * (tekst jest escapowany przez React; nie ma `dangerouslySetInnerHTML` ani surowego HTML),
 * a linki to tylko http(s) z `rel="noopener noreferrer"`. Obsługa: akapity, **pogrubienie**,
 * listy punktowane i numerowane, tabele GFM (th/scope, przewijanie poziome).
 */

const INLINE = /\*\*([^*\n]+)\*\*|\[([^\]\n]{1,300})\]\((https?:\/\/[^\s)]{1,2048})\)/g;

function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const key = `${keyBase}-${at}`;
    if (m[1] !== undefined) {
      out.push(<strong key={key}>{m[1]}</strong>);
    } else {
      out.push(
        <a key={key} href={m[3]} target="_blank" rel="noopener noreferrer">
          {m[2]}
        </a>,
      );
    }
    last = at + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const ROW = /^\s*\|.*\|\s*$/;
const SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBERED = /^\s*\d{1,2}[.)]\s+(.*)$/;

function cells(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((c) => c.trim());
}

type Block =
  | { kind: "p"; lines: string[] }
  | { kind: "ul" | "ol"; items: string[] }
  | { kind: "table"; head: string[]; rows: string[][] };

function parse(text: string): Block[] {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.trim() === "") {
      i += 1;
    } else if (ROW.test(line) && i + 1 < lines.length && SEPARATOR.test(lines[i + 1])) {
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && ROW.test(lines[i])) {
        rows.push(cells(lines[i]));
        i += 1;
      }
      blocks.push({ kind: "table", head, rows });
    } else if (BULLET.test(line) || NUMBERED.test(line)) {
      const kind = BULLET.test(line) ? "ul" : "ol";
      const re = kind === "ul" ? BULLET : NUMBERED;
      const items: string[] = [];
      while (i < lines.length && re.test(lines[i])) {
        items.push((re.exec(lines[i]) as RegExpExecArray)[1]);
        i += 1;
      }
      blocks.push({ kind, items });
    } else {
      const para: string[] = [];
      while (
        i < lines.length &&
        lines[i].trim() !== "" &&
        !(ROW.test(lines[i]) && i + 1 < lines.length && SEPARATOR.test(lines[i + 1])) &&
        !BULLET.test(lines[i]) &&
        !NUMBERED.test(lines[i])
      ) {
        para.push(lines[i]);
        i += 1;
      }
      blocks.push({ kind: "p", lines: para });
    }
  }
  return blocks;
}

export function Markdown({ text }: { text: string }) {
  return (
    <>
      {parse(text).map((b, n) => {
        const key = `b${n}`;
        if (b.kind === "p") {
          return <p key={key}>{inline(b.lines.join("\n"), key)}</p>;
        }
        if (b.kind !== "table") {
          const List = b.kind;
          return (
            <List key={key}>
              {b.items.map((item, k) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: statyczna lista bez zmian kolejności
                <li key={k}>{inline(item, `${key}-${k}`)}</li>
              ))}
            </List>
          );
        }
        return (
          <div className="md-table-wrap" key={key}>
            <table>
              <thead>
                <tr>
                  {b.head.map((h, k) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: statyczna tabela
                    <th key={k} scope="col">
                      {inline(h, `${key}-h${k}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {b.rows.map((row, r) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: statyczna tabela
                  <tr key={r}>
                    {row.map((c, k) =>
                      k === 0 ? (
                        // biome-ignore lint/suspicious/noArrayIndexKey: statyczna tabela
                        <th key={k} scope="row">
                          {inline(c, `${key}-${r}-${k}`)}
                        </th>
                      ) : (
                        // biome-ignore lint/suspicious/noArrayIndexKey: statyczna tabela
                        <td key={k}>{inline(c, `${key}-${r}-${k}`)}</td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
    </>
  );
}
