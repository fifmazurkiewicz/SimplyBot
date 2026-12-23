import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, type DocumentChunk, fetchDocumentChunks } from "./api";

const ERRORS: Record<string, string> = {
  document_not_ready: "Dokument jest jeszcze przetwarzany. Fragmenty pojawią się po indeksowaniu.",
  document_in_trash: "Dokument jest w koszu, więc nie ma podglądu fragmentów.",
  document_not_found: "Nie znaleziono dokumentu w tej grupie. Odśwież listę.",
  index_unavailable: "Indeks wyszukiwania jest chwilowo niedostępny. Spróbuj ponownie.",
  ragger_unavailable: "Serwis dokumentów jest niedostępny. Spróbuj ponownie później.",
  forbidden: "Brak uprawnień do podglądu tego dokumentu.",
  group_not_found: "Grupa nie istnieje lub nie masz do niej dostępu.",
};
const FALLBACK = "Nie udało się pobrać fragmentów.";
const RETRYABLE = new Set(["index_unavailable", "ragger_unavailable", FALLBACK]);

function pages(chunk: DocumentChunk): string | null {
  if (chunk.page === null) return null;
  return chunk.page_end !== null && chunk.page_end !== chunk.page
    ? `Strony ${chunk.page}–${chunk.page_end}`
    : `Strona ${chunk.page}`;
}

/** Podgląd fragmentów jednego dokumentu; `status` z listy decyduje, czy jest po co pytać. */
export function DocumentChunks({
  docId,
  groupId,
  status,
  onSessionExpired,
}: {
  docId: string;
  groupId: string;
  status: string;
  onSessionExpired: () => void;
}) {
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [problem, setProblem] = useState<string | null>(null);
  const listRef = useRef<HTMLOListElement>(null);
  const focusFrom = useRef<number | null>(null);

  // Po „Pokaż więcej” fokus idzie na pierwszy nowy fragment (przycisk może zniknąć).
  useEffect(() => {
    if (focusFrom.current === null || chunks.length <= focusFrom.current) return;
    (listRef.current?.children[focusFrom.current] as HTMLElement | undefined)?.focus();
    focusFrom.current = null;
  }, [chunks]);

  const load = useCallback(
    async (offset: number, signal?: AbortSignal) => {
      setLoading(true);
      setProblem(null);
      try {
        const page = await fetchDocumentChunks(docId, groupId, offset, signal);
        setChunks((all) => (offset === 0 ? page.items : [...all, ...page.items]));
        setNextOffset(page.next_offset);
      } catch (failure) {
        if (signal?.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
        else {
          const code = failure instanceof ApiError ? failure.message : "";
          setProblem(ERRORS[code] ? code : FALLBACK);
        }
      }
      setLoading(false);
    },
    [docId, groupId, onSessionExpired],
  );

  const failed = status === "failed" || status === "rejected";
  const pending = ["queued", "parsing", "chunking", "indexing"].includes(status);

  useEffect(() => {
    if (failed || pending) return;
    const controller = new AbortController();
    void load(0, controller.signal);
    return () => controller.abort();
  }, [load, failed, pending]);

  if (pending) {
    return (
      <p className="status" role="status">
        {ERRORS.document_not_ready}
      </p>
    );
  }
  if (failed) {
    return (
      <p className="status">
        Indeksowanie się nie powiodło, więc dokument nie ma fragmentów. Wgraj plik ponownie.
      </p>
    );
  }

  return (
    <>
      {chunks.length > 0 ? (
        <ol ref={listRef} className="chunk-list" aria-label="Fragmenty dokumentu">
          {chunks.map((chunk, index) => (
            <li key={chunk.chunk_id || index} className="chunk" tabIndex={-1}>
              <p className="chunk-meta">
                <span className="badge">{chunk.kind === "table" ? "tabela" : "tekst"}</span>
                {pages(chunk) ? <span>{pages(chunk)}</span> : null}
                {chunk.section ? <span>Sekcja: {chunk.section}</span> : null}
              </p>
              <p className="chunk-text">{chunk.text}</p>
            </li>
          ))}
        </ol>
      ) : null}
      {loading ? (
        <p className="status" role="status">
          Ładuję fragmenty…
        </p>
      ) : null}
      {!loading && !problem && chunks.length === 0 ? (
        <p className="status" role="status">
          Ten dokument nie ma żadnych fragmentów. Bot nie znajdzie w nim odpowiedzi.
        </p>
      ) : null}
      {problem ? (
        <div className="error" role="alert">
          <p>{ERRORS[problem] ?? problem}</p>
          {RETRYABLE.has(problem) ? (
            <button type="button" className="secondary" onClick={() => void load(chunks.length)}>
              Spróbuj ponownie
            </button>
          ) : null}
        </div>
      ) : null}
      {nextOffset !== null && !problem ? (
        <button
          type="button"
          className="secondary chunk-more"
          aria-disabled={loading || undefined}
          onClick={() => {
            if (loading) return;
            focusFrom.current = chunks.length;
            void load(nextOffset);
          }}
        >
          Pokaż więcej fragmentów
        </button>
      ) : null}
    </>
  );
}
