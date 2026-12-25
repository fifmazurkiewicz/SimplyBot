import { type DragEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnalyzeReindexView } from "./AnalyzeReindexView";
import {
  ApiError,
  DEFAULT_GROUP_UPLOAD,
  fetchGroupDocumentJob,
  fetchGroupDocuments,
  type GroupDocument,
  type GroupDocumentsListing,
  uploadGroupDocument,
} from "./api";
import { DocumentChunks } from "./DocumentChunks";
import { GroupSelect, useMyGroups } from "./GroupSelect";

const MESSAGES = {
  loading: "Ładuję dokumenty grupy…",
  empty: "Brak dokumentów w tej grupie. Wgraj pierwszy dokument, aby bot mógł z niego korzystać.",
  noGroups: "Nie masz jeszcze grupy. Utwórz ją w „Moje grupy”, aby wgrywać dokumenty.",
  noMatches: "Żaden dokument nie pasuje do wyszukiwania.",
  error: "Nie udało się pobrać dokumentów grupy.",
  uploaded: "Plik przyjęty do indeksowania.",
  uploadError: "Nie udało się wgrać dokumentu.",
  notPdf: "Wybierz plik PDF.",
  unsupported: "Nieobsługiwany format pliku.",
  tooLarge: "Plik jest za duży.",
  forbidden: "Brak uprawnień do wgrania dokumentu do tej grupy.",
  unavailable: "Serwis indeksowania jest niedostępny. Spróbuj ponownie później.",
  rejected: "Serwis dokumentów odrzucił plik. Sprawdź, czy dokument jest poprawny.",
  wrongGroup:
    "Ragger przyjął plik poza wybraną grupą — bot go nie zobaczy. Sprawdź grupy klucza Raggera.",
  hint: (group: string) => `Bot korzysta z tych dokumentów w rozmowach w grupie ${group}.`,
  readOnly: "Masz dostęp do odczytu — dokumenty wgrywa właściciel grupy.",
  emptyReadOnly: "Brak dokumentów w tej grupie.",
};

const FORMAT_ACCEPT: Record<string, string> = {
  pdf: ".pdf,application/pdf",
  docx: ".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document",
};

const PENDING_STATUSES = new Set(["queued", "parsing", "chunking", "indexing"]);
const POLL_MS = 4000;

type SortKey = "newest" | "name" | "status";

function docTime(doc: GroupDocument): number {
  const t = Date.parse(doc.created_at ?? doc.updated_at ?? "");
  return Number.isNaN(t) ? 0 : t;
}

const DATE_FORMAT = new Intl.DateTimeFormat("pl-PL", { dateStyle: "medium" });

function formatDate(iso: string | null | undefined): string | null {
  const t = Date.parse(iso ?? "");
  return Number.isNaN(t) ? null : DATE_FORMAT.format(new Date(t));
}

function megabytes(bytes: number): string {
  return `${Math.round(bytes / (1024 * 1024))} MB`;
}

function uploadErrorMessage(failure: unknown, maxBytes: number): string {
  if (failure instanceof ApiError) {
    if (failure.message === "not_pdf") return MESSAGES.notPdf;
    if (failure.message === "unsupported_type") return MESSAGES.unsupported;
    if (failure.message === "too_large") return `Plik jest za duży (limit ${megabytes(maxBytes)}).`;
    if (failure.status === 403 || failure.message === "forbidden") return MESSAGES.forbidden;
    if (failure.message === "ragger_unavailable") return MESSAGES.unavailable;
    if (failure.message === "upload_rejected") return MESSAGES.rejected;
    if (failure.message === "wrong_group") return MESSAGES.wrongGroup;
  }
  return MESSAGES.uploadError;
}

function listErrorMessage(failure: unknown): string {
  if (failure instanceof ApiError) {
    if (failure.status === 403 || failure.message === "forbidden") {
      return "Brak uprawnień do przeglądania dokumentów grupy.";
    }
    if (failure.message === "ragger_unavailable") return MESSAGES.unavailable;
  }
  return MESSAGES.error;
}

function statusLabel(status: string): string {
  switch (status) {
    case "queued":
      return "w kolejce";
    case "parsing":
      return "parsowanie";
    case "chunking":
      return "dzielenie na fragmenty";
    case "indexing":
      return "indeksowanie";
    case "completed":
      return "gotowy";
    case "failed":
      return "błąd";
    case "rejected":
      return "odrzucony";
    case "unchanged":
      return "bez zmian";
    default:
      return status;
  }
}

/** Zwraca komunikat błędu, gdy plik nie ma dozwolonego rozszerzenia/MIME; inaczej null. */
function validateFile(file: File, formats: string[]): string | null {
  const name = file.name.toLowerCase();
  const ext = name.includes(".") ? name.slice(name.lastIndexOf(".") + 1) : "";
  if (!formats.includes(ext)) {
    return formats.includes("docx") ? MESSAGES.unsupported : MESSAGES.notPdf;
  }
  return null;
}

/** Dokumenty wybranej grupy: lista dla uprawnionych, upload (PDF/DOCX) dla właściciela i admina. */
export function GroupDocumentsView({ onSessionExpired }: { onSessionExpired: () => void }) {
  const { groups } = useMyGroups(onSessionExpired);
  // Grupa bazowa jest tylko dla admina; zwykły użytkownik widzi dokumenty swoich grup.
  const selectable = useMemo(
    () => (groups ?? []).filter((g) => !(g.is_default && g.access !== "admin")),
    [groups],
  );
  const [groupId, setGroupId] = useState("");
  const activeGroup = selectable.find((g) => g.group_id === groupId) ?? selectable[0];
  const activeId = activeGroup?.group_id ?? "";
  const canWrite = activeGroup?.access === "admin" || activeGroup?.access === "owner";
  const [items, setItems] = useState<GroupDocument[] | null>(null);
  const [upload, setUpload] = useState<GroupDocumentsListing["upload"]>(DEFAULT_GROUP_UPLOAD);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [jobNote, setJobNote] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortKey>("newest");
  const [expanded, setExpanded] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  // D-148: otwarty asystent — cała grupa (`doc` puste) albo jeden dokument.
  const [analysis, setAnalysis] = useState<{ doc?: GroupDocument } | null>(null);
  const openerRef = useRef<string | null>(null);

  // Po zamknięciu asystenta fokus wraca na przycisk, który go otworzył.
  useEffect(() => {
    if (analysis || !openerRef.current) return;
    document.getElementById(openerRef.current)?.focus();
    openerRef.current = null;
  }, [analysis]);

  function openAnalysis(doc?: GroupDocument) {
    openerRef.current = doc ? `analyze-doc-${doc.doc_id}` : "analyze-group";
    setAnalysis({ doc });
  }

  const formats = upload.formats;
  const accept = formats.map((f) => FORMAT_ACCEPT[f] ?? `.${f}`).join(",");
  const formatsLabel = formats.map((f) => f.toUpperCase()).join(" i ");

  const reload = useCallback(
    (signal?: AbortSignal) => {
      setError(null);
      return fetchGroupDocuments(activeId, signal)
        .then((listing) => {
          setItems(listing.documents);
          setUpload(listing.upload);
        })
        .catch((failure) => {
          if (signal?.aborted) return;
          if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
          else setError(listErrorMessage(failure));
        });
    },
    [onSessionExpired, activeId],
  );

  useEffect(() => {
    if (!activeId) return;
    const controller = new AbortController();
    setItems(null);
    void reload(controller.signal);
    return () => controller.abort();
  }, [reload, activeId]);

  // Odświeżaj, dopóki jakikolwiek dokument jest w trakcie indeksowania.
  const hasPending = items?.some((doc) => PENDING_STATUSES.has(doc.status)) ?? false;
  useEffect(() => {
    if (!hasPending) return;
    const controller = new AbortController();
    const timer = window.setInterval(() => void reload(controller.signal), POLL_MS);
    return () => {
      window.clearInterval(timer);
      controller.abort();
    };
  }, [hasPending, reload]);

  const visible = useMemo(() => {
    if (!items) return [];
    const needle = query.trim().toLowerCase();
    const filtered = needle
      ? items.filter((doc) => `${doc.title} ${doc.filename}`.toLowerCase().includes(needle))
      : items.slice();
    if (sort === "name") {
      filtered.sort((a, b) => a.title.localeCompare(b.title, "pl"));
    } else if (sort === "status") {
      filtered.sort((a, b) => statusLabel(a.status).localeCompare(statusLabel(b.status), "pl"));
    }
    // "newest": po dacie dodania (created_at), stabilnie; bez dat (starszy Ragger) zostaje kolejność serwera.
    return sort === "newest" ? filtered.sort((a, b) => docTime(b) - docTime(a)) : filtered;
  }, [items, query, sort]);

  function choose(next: File | null) {
    setStatus(null);
    setJobNote(null);
    if (!next) {
      setFile(null);
      setFormError(null);
      return;
    }
    const problem = validateFile(next, formats);
    if (problem) {
      setFile(null);
      setFormError(problem);
      if (fileRef.current) fileRef.current.value = "";
      return;
    }
    if (next.size > upload.max_bytes) {
      setFile(null);
      setFormError(`Plik jest za duży (limit ${megabytes(upload.max_bytes)}).`);
      if (fileRef.current) fileRef.current.value = "";
      return;
    }
    setFormError(null);
    setFile(next);
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    if (busy || !canWrite) return;
    choose(event.dataTransfer.files?.[0] ?? null);
  }

  async function submit() {
    setFormError(null);
    setStatus(null);
    setJobNote(null);
    if (!file) return;
    setBusy(true);
    try {
      const uploaded = await uploadGroupDocument(file, activeId);
      setFile(null);
      if (fileRef.current) fileRef.current.value = "";
      setStatus(MESSAGES.uploaded);
      await reload();
      const first = uploaded[0];
      if (first?.job_id) {
        try {
          const job = await fetchGroupDocumentJob(first.job_id, activeId);
          setJobNote(`Indeksowanie: ${statusLabel(job.status)}.`);
        } catch {
          setJobNote("Indeksowanie: przyjęty.");
        }
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setFormError(uploadErrorMessage(failure, upload.max_bytes));
    } finally {
      setBusy(false);
    }
  }

  if (analysis && activeGroup && canWrite) {
    return (
      <AnalyzeReindexView
        groupId={activeId}
        groupName={activeGroup.name}
        doc={analysis.doc}
        onClose={() => {
          setAnalysis(null);
          void reload();
        }}
        onSessionExpired={onSessionExpired}
      />
    );
  }

  return (
    <main className="group-documents">
      <div className="page-header">
        <h2>Dokumenty grupy</h2>
        {canWrite ? (
          <button
            id="analyze-group"
            type="button"
            className="secondary page-header-action"
            disabled={busy}
            onClick={() => openAnalysis()}
          >
            Analizuj i reindeksuj grupę
          </button>
        ) : null}
        <button
          type="button"
          className="page-header-action"
          disabled={busy || !canWrite}
          onClick={() => fileRef.current?.click()}
        >
          Wgraj dokument
        </button>
      </div>
      {groups !== null && selectable.length === 0 ? (
        <p className="status" role="status">
          {MESSAGES.noGroups}
        </p>
      ) : null}
      {selectable.length > 0 ? (
        <GroupSelect
          groups={selectable}
          value={activeId}
          onChange={(next) => {
            setGroupId(next);
            setExpanded(null);
            setFile(null);
            setStatus(null);
            setJobNote(null);
            setFormError(null);
          }}
          disabled={busy}
        />
      ) : null}
      {activeGroup ? (
        <p className="hint">
          {MESSAGES.hint(activeGroup.name)}
          {canWrite ? "" : ` ${MESSAGES.readOnly}`}
        </p>
      ) : null}

      <section
        className={`upload-card${dragging ? " upload-card-active" : ""}`}
        aria-label="Wgrywanie dokumentu"
        hidden={!canWrite}
        onDragOver={(event) => {
          event.preventDefault();
          if (!busy) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <input
          ref={fileRef}
          id="group-doc-file"
          hidden
          name="file"
          type="file"
          accept={accept}
          disabled={busy}
          aria-label="Plik dokumentu"
          aria-invalid={formError ? true : undefined}
          aria-describedby={formError ? "group-doc-error" : "group-doc-formats"}
          onChange={(event) => choose(event.target.files?.[0] ?? null)}
        />
        <p id="group-doc-formats" className="upload-formats">
          Przeciągnij plik tutaj lub użyj przycisku „Wgraj dokument”. Akceptowane formaty:{" "}
          {formatsLabel}, maks. {megabytes(upload.max_bytes)}.
        </p>
        {file ? (
          <div className="upload-selected">
            <span className="doc-name">{file.name}</span>
            <button
              type="button"
              disabled={busy}
              aria-busy={busy || undefined}
              onClick={() => void submit()}
            >
              {busy ? "Wgrywanie…" : "Wgraj do grupy"}
            </button>
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => choose(null)}
            >
              Anuluj
            </button>
          </div>
        ) : null}
        {formError ? (
          <p id="group-doc-error" className="error" role="alert">
            {formError}
          </p>
        ) : null}
        {status ? (
          <p className="status" role="status">
            {status}
          </p>
        ) : null}
        {jobNote ? (
          <p className="status" role="status">
            {jobNote}
          </p>
        ) : null}
      </section>

      <div className="doc-toolbar">
        <label className="doc-search">
          <span className="visually-hidden">Szukaj dokumentu</span>
          <input
            type="search"
            placeholder="Szukaj po tytule…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <label className="doc-sort">
          Sortuj
          <select value={sort} onChange={(event) => setSort(event.target.value as SortKey)}>
            <option value="newest">Najnowsze</option>
            <option value="name">Nazwa</option>
            <option value="status">Status</option>
          </select>
        </label>
        <button type="button" className="secondary" onClick={() => void reload()}>
          Odśwież
        </button>
      </div>

      {items === null && !error && activeId ? (
        <p className="status" role="status">
          {MESSAGES.loading}
        </p>
      ) : null}
      {error ? (
        <div className="error" role="alert">
          <p>{error}</p>
          <button type="button" className="secondary" onClick={() => void reload()}>
            Spróbuj ponownie
          </button>
        </div>
      ) : null}
      {items && items.length === 0 ? (
        <p className="status" role="status">
          {canWrite ? MESSAGES.empty : MESSAGES.emptyReadOnly}
        </p>
      ) : null}
      {items && items.length > 0 && visible.length === 0 ? (
        <p className="status" role="status">
          {MESSAGES.noMatches}
        </p>
      ) : null}
      {visible.length > 0 ? (
        <ul className="doc-list" aria-label="Lista dokumentów grupy">
          {visible.map((doc) => {
            const open = expanded === doc.doc_id;
            const panelId = `chunks-${doc.doc_id}`;
            const added = formatDate(doc.created_at);
            const changed = formatDate(doc.updated_at);
            return (
              <li key={doc.doc_id || doc.filename} className="doc-item">
                <div className="doc-row">
                  <button
                    type="button"
                    className="doc-toggle"
                    aria-expanded={open}
                    aria-controls={open ? panelId : undefined}
                    disabled={!doc.doc_id}
                    onClick={() => setExpanded(open ? null : doc.doc_id)}
                  >
                    <span className="doc-chevron" aria-hidden="true">
                      {open ? "▾" : "▸"}
                    </span>
                    <span className="doc-name">{doc.title || doc.filename}</span>
                  </button>
                  {added ? (
                    <time className="doc-date" dateTime={doc.created_at ?? undefined}>
                      Dodano {added}
                      {changed && changed !== added ? `, zmieniono ${changed}` : ""}
                    </time>
                  ) : null}
                  <span className={`badge badge-doc-${doc.status}`} aria-live="polite">
                    {statusLabel(doc.status)}
                  </span>
                  {canWrite && doc.doc_id && doc.status === "completed" ? (
                    <button
                      id={`analyze-doc-${doc.doc_id}`}
                      type="button"
                      className="secondary"
                      onClick={() => openAnalysis(doc)}
                      aria-label={`Analizuj dokument ${doc.title || doc.filename}`}
                    >
                      Analizuj
                    </button>
                  ) : null}
                </div>
                {open ? (
                  <section
                    id={panelId}
                    className="doc-chunks"
                    aria-label={`Fragmenty: ${doc.title || doc.filename}`}
                  >
                    <DocumentChunks
                      docId={doc.doc_id}
                      groupId={activeId}
                      status={doc.status}
                      onSessionExpired={onSessionExpired}
                    />
                  </section>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}
    </main>
  );
}
