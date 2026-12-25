import { useMemo, useState } from "react";
import type { PatchItem, ReviewItem } from "./analyzeApi";
import { type ChangeKind, changeKind, type DiffPart, wordDiff } from "./wordDiff";

const STATUS_LABELS: Record<ReviewItem["status"], string> = {
  pending: "do decyzji",
  accepted: "zaakceptowana",
  rejected: "odrzucona",
  regenerating: "asystent poprawia",
};

export const FLAG_LABELS: Record<string, string> = {
  number_not_in_source: "liczba, której nie ma w źródle",
  quote_not_verbatim: "cytat niezgodny ze źródłem",
  page_missing: "brak wskazanej strony",
  judge_unsupported: "źródło tego nie potwierdza",
  judge_partial: "źródło potwierdza tylko częściowo",
};

const CHANGE_LABELS: Record<ChangeKind, string> = {
  unchanged: "bez zmian",
  changed: "zmieniona",
  new: "nowa",
  removed: "usunięta",
};

/** Jedna strona porównania: oryginał pokazuje usunięcia, wynik dodania. */
function DiffText({
  parts,
  text,
  side,
}: {
  parts: DiffPart[] | null;
  text: string;
  side: "del" | "add";
}) {
  if (!parts) return <p className="analyze-text">{text}</p>;
  const Tag = side === "add" ? "ins" : "del";
  return (
    <p className="analyze-text">
      {parts.map((part, index) => {
        const key = index;
        if (part.type === "same") return <span key={key}>{part.text}</span>;
        if (part.type !== side) return null;
        return (
          <Tag key={key}>
            <span className="visually-hidden">{side === "add" ? "[dodano] " : "[usunięto] "}</span>
            {part.text}
          </Tag>
        );
      })}
    </p>
  );
}

/** Jedna pozycja: zmiany względem źródła, flagi weryfikacji i decyzje człowieka. */
export function AnalyzeReviewItem({
  item,
  editable,
  onPatch,
  onUndo,
}: {
  item: ReviewItem;
  editable: boolean;
  onPatch: (patch: PatchItem) => Promise<boolean>;
  onUndo: () => void;
}) {
  const [mode, setMode] = useState<"edit" | "comment" | null>(null);
  const [draft, setDraft] = useState("");
  const [base, setBase] = useState(item.revision);
  const title = item.title || "Fragment";
  const flags = item.verification.checks.filter((c) => c.flag);
  const url = item.source.source_url;
  const moved = mode === "edit" && item.revision !== base;
  const original = item.source.original_text ?? "";
  // W trakcie edycji porównujemy szkic, więc podświetlenie nadąża za pisaniem.
  const text = mode === "edit" ? draft : item.text;
  const change = changeKind(original, text);
  const parts = useMemo(
    () => (change === "changed" ? wordDiff(original, text) : null),
    [change, original, text],
  );
  const chunks = item.source.original_chunk_ids?.join(", ") || item.source.chunk_id || undefined;

  function open(next: "edit" | "comment") {
    setMode(next);
    setDraft(next === "edit" ? item.text : "");
    setBase(item.revision);
  }

  async function save() {
    const patch =
      mode === "edit" ? { text: draft, base_revision: base } : { comment: draft.trim() };
    if (await onPatch(patch)) setMode(null);
    // Po konflikcie szkic zostaje, a kolejny zapis świadomie zastępuje nową wersję.
    else if (mode === "edit") setBase((current) => Math.max(current, item.revision));
  }

  return (
    <li className={`analyze-item analyze-item-${item.status}`}>
      <div className="group-title">
        <h4>{title}</h4>
        <span className="badge">{CHANGE_LABELS[change]}</span>
        <span className="badge">{STATUS_LABELS[item.status]}</span>
        {item.edited ? <span className="badge">edytowana</span> : null}
        {flags.length > 0 ? <span className="badge badge-escalated">oflagowana</span> : null}
      </div>
      <p className="hint">
        {item.product ?? "bez produktu"} · {item.doc_type ?? "bez typu"} · źródło:{" "}
        {url && /^https?:\/\//i.test(url) ? (
          <a href={url} target="_blank" rel="noreferrer">
            {item.source.doc_title ?? "dokument"}, s. {item.source.page}
          </a>
        ) : (
          `${item.source.doc_title ?? "dokument"}, s. ${item.source.page}`
        )}
      </p>
      {flags.length > 0 ? (
        <ul className="analyze-flags" aria-label={`Do sprawdzenia: ${title}`}>
          {flags.map((check) => (
            <li key={`${check.check}-${check.flag}`}>
              {FLAG_LABELS[check.flag ?? ""] ?? check.flag}
              {check.value ? `: ${check.value}` : ""}
            </li>
          ))}
        </ul>
      ) : null}
      {change === "changed" && !parts ? (
        <p className="hint">Tekst za długi, żeby podświetlić różnice. Porównaj kolumny ręcznie.</p>
      ) : null}
      <div className="analyze-compare">
        <figure aria-label={`Oryginał: ${title}`}>
          <figcaption>
            Oryginał · s. {item.source.page}
            {chunks ? ` · fragment ${chunks}` : ""}
          </figcaption>
          {change === "new" ? (
            <p className="hint">Brak oryginału.</p>
          ) : (
            <DiffText parts={parts} text={original} side="del" />
          )}
        </figure>
        <figure aria-label={`Po zmianie: ${title}`}>
          <figcaption>Po zmianie</figcaption>
          {text.trim() ? (
            <DiffText parts={parts} text={text} side="add" />
          ) : (
            <p className="hint">Brak treści.</p>
          )}
          {mode ? (
            <div className="analyze-editor">
              {moved ? (
                <div className="error" role="alert">
                  <p>Ta pozycja zmieniła się, gdy ją edytowałeś. Aktualna treść:</p>
                  <p className="analyze-text">{item.text}</p>
                </div>
              ) : null}
              <label>
                {mode === "edit" ? `Treść: ${title}` : `Co poprawić: ${title}`}
                <textarea
                  value={draft}
                  rows={mode === "edit" ? 6 : 3}
                  maxLength={mode === "edit" ? 20000 : 2000}
                  onChange={(event) => setDraft(event.target.value)}
                />
              </label>
              <div className="group-actions">
                <button type="button" disabled={!draft.trim()} onClick={() => void save()}>
                  {mode === "edit" ? "Zapisz treść" : "Wyślij do asystenta"}
                </button>
                <button type="button" className="secondary" onClick={() => setMode(null)}>
                  Anuluj
                </button>
              </div>
            </div>
          ) : null}
        </figure>
      </div>
      {editable && !mode && item.status !== "regenerating" ? (
        <div className="group-actions">
          <button
            type="button"
            className="secondary"
            aria-pressed={item.status === "accepted"}
            aria-label={`Akceptuj: ${title}`}
            onClick={() => void onPatch({ status: "accepted", base_revision: item.revision })}
          >
            Akceptuj
          </button>
          <button
            type="button"
            className="secondary"
            aria-pressed={item.status === "rejected"}
            aria-label={`Odrzuć: ${title}`}
            onClick={() => void onPatch({ status: "rejected", base_revision: item.revision })}
          >
            Odrzuć
          </button>
          <button
            type="button"
            className="secondary"
            aria-label={`Edytuj: ${title}`}
            onClick={() => open("edit")}
          >
            Edytuj
          </button>
          <button
            type="button"
            className="secondary"
            aria-label={`Popraw z asystentem: ${title}`}
            onClick={() => open("comment")}
          >
            Popraw
          </button>
          <button
            type="button"
            className="secondary"
            aria-label={`Cofnij zmianę: ${title}`}
            onClick={onUndo}
          >
            Cofnij
          </button>
        </div>
      ) : null}
    </li>
  );
}
