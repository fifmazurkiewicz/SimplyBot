export interface DiffPart {
  type: "same" | "add" | "del";
  text: string;
}

const MAX_CELLS = 4_000_000;

/** Różnica po słowach (LCS); `null`, gdy teksty są za długie na porównanie w przeglądarce. */
export function wordDiff(before: string, after: string): DiffPart[] | null {
  const a = before.match(/\s+|\S+/g) ?? [];
  const b = after.match(/\s+|\S+/g) ?? [];
  if (a.length * b.length > MAX_CELLS) return null;
  const width = b.length + 1;
  const table = new Uint16Array((a.length + 1) * width);
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      table[i * width + j] =
        a[i] === b[j]
          ? table[(i + 1) * width + j + 1] + 1
          : Math.max(table[(i + 1) * width + j], table[i * width + j + 1]);
    }
  }
  const parts: DiffPart[] = [];
  const push = (type: DiffPart["type"], text: string) => {
    const last = parts.at(-1);
    if (last?.type === type) last.text += text;
    else parts.push({ type, text });
  };
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      push("same", a[i]);
      i++;
      j++;
    } else if (table[(i + 1) * width + j] >= table[i * width + j + 1]) push("del", a[i++]);
    else push("add", b[j++]);
  }
  while (i < a.length) push("del", a[i++]);
  while (j < b.length) push("add", b[j++]);
  return parts;
}

export type ChangeKind = "unchanged" | "changed" | "new" | "removed";

/** Stan pozycji względem oryginału; same różnice w odstępach to nie zmiana. */
export function changeKind(original: string | null | undefined, text: string): ChangeKind {
  const words = (value: string) => value.trim().split(/\s+/).join(" ");
  if (!words(original ?? "")) return "new";
  if (!words(text)) return "removed";
  return words(original ?? "") === words(text) ? "unchanged" : "changed";
}
