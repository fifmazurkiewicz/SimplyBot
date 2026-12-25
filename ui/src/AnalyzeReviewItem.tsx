import { useState } from "react";
import type { PatchItem, ReviewItem } from "./analyzeApi";
import { wordDiff } from "./wordDiff";

const STATUS_LABELS: Record<ReviewItem["status"], string> = {
  pending: "do decyzji",
  accepted: "zaakceptowana",
  rejected: "odrzucona",
  regenerating: "asystent poprawia",
};

const FLAG_LABELS: Record<string, string> = {
  number_not_in_source: "liczba, której nie ma w źródle",
  quote_not_verbatim: "cytat niezgodny ze źródłem",
  page_missing: "brak wskazanej strony",
  judge_unsupported: "źródło tego nie potwierdza",
  judge_partial: "źródło potwierdza tylko częściowo",
};

function ChangedText({ before, after }: { before?: string | null; after: string }) {
  const parts = before ? wordDiff(before, after) : null;
  if (!parts) return <p className="analyze-text">{after}</p>;
  return (
    <p className="analyze-text">
      {parts.map((part, index) => {
        const key = index;
        if (part.type === "same") return <span key={key}>{part.text}</span>;
        const added = part.type === "add";
        const Tag = added ? "ins" : "del";
        return (
          <Tag key={key}>
            <span className="visually-hidden">{added ? "[dodano] " : "[usunięto] "}</span>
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
      <ChangedText before={item.source.original_text} after={item.text} />
      {mode ? (
        <div className="analyze-editor">
          {moved ? (
            <p className="error" role="alert">
              Ta pozycja zmieniła się, gdy ją edytowałeś. Aktualna treść jest wyżej.
            </p>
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
