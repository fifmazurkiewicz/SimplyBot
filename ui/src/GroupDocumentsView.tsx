import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  fetchGroupDocumentJob,
  fetchGroupDocuments,
  type GroupDocument,
  uploadGroupDocument,
} from "./api";

const MESSAGES = {
  loading: "Ładuję dokumenty grupy…",
  empty: "Brak dokumentów w grupie simplybot.",
  error: "Nie udało się pobrać dokumentów grupy.",
  uploaded: "Plik przyjęty do indeksowania.",
  uploadError: "Nie udało się wgrać dokumentu.",
  notPdf: "Wybierz plik PDF.",
  tooLarge: "Plik jest za duży (limit 25 MB).",
  forbidden: "Brak uprawnień do wgrania dokumentu do grupy simplybot.",
  unavailable: "Serwis indeksowania jest niedostępny. Spróbuj ponownie później.",
  rejected: "Ragger odrzucił plik. Sprawdź, czy to poprawny PDF.",
  wrongGroup:
    "Ragger przyjął plik poza grupą simplybot — bot go nie zobaczy. Sprawdź grupy klucza Raggera.",
  hint: "Wgrywasz PDF do grupy wiedzy simplybot (widocznej dla bota).",
};

function uploadErrorMessage(failure: unknown): string {
  if (failure instanceof ApiError) {
    if (failure.message === "not_pdf") return MESSAGES.notPdf;
    if (failure.message === "too_large") return MESSAGES.tooLarge;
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
  }
  return failure instanceof Error ? failure.message : MESSAGES.error;
}

function statusLabel(status: string): string {
  switch (status) {
    case "queued":
      return "w kolejce";
    case "parsing":
      return "parsowanie";
    case "chunking":
      return "chunkowanie";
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

/** Admin F1: upload PDF do grupy simplybot + prosta lista / status joba. */
export function GroupDocumentsView({ onSessionExpired }: { onSessionExpired: () => void }) {
  const [items, setItems] = useState<GroupDocument[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [jobNote, setJobNote] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const reload = useCallback(
    (signal?: AbortSignal) => {
      setError(null);
      return fetchGroupDocuments(signal)
        .then(setItems)
        .catch((failure) => {
          if (signal?.aborted) return;
          if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
          else setError(listErrorMessage(failure));
        });
    },
    [onSessionExpired],
  );

  useEffect(() => {
    const controller = new AbortController();
    setItems(null);
    void reload(controller.signal);
    return () => controller.abort();
  }, [reload]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    setStatus(null);
    setJobNote(null);
    if (!file) {
      setFormError(MESSAGES.notPdf);
      return;
    }
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      setFormError(MESSAGES.notPdf);
      return;
    }
    setBusy(true);
    try {
      const uploaded = await uploadGroupDocument(file);
      setFile(null);
      if (fileRef.current) fileRef.current.value = "";
      setStatus(MESSAGES.uploaded);
      await reload();
      const first = uploaded[0];
      if (first?.job_id) {
        try {
          const job = await fetchGroupDocumentJob(first.job_id);
          setJobNote(`Job ${job.job_id}: ${statusLabel(job.status)}`);
        } catch {
          setJobNote(`Job ${first.job_id}: przyjęty`);
        }
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setFormError(uploadErrorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="group-documents">
      <h2 className="visually-hidden">Dokumenty grupy</h2>
      <p className="hint">{MESSAGES.hint}</p>

      {items === null && !error ? (
        <p className="status" role="status">
          {MESSAGES.loading}
        </p>
      ) : null}
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      {items && items.length === 0 ? (
        <p className="status" role="status">
          {MESSAGES.empty}
        </p>
      ) : null}
      {items && items.length > 0 ? (
        <ul className="doc-list" aria-label="Lista dokumentów grupy">
          {items.map((doc) => (
            <li key={doc.doc_id || doc.filename} className="doc-item">
              <span className="doc-name">{doc.filename}</span>
              <span className="badge">{statusLabel(doc.status)}</span>
              {doc.job_id ? <span className="doc-job">job {doc.job_id}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}

      <form className="users-form" onSubmit={(event) => void submit(event)}>
        <h3>Wgraj PDF</h3>
        <label htmlFor="group-doc-file">Plik PDF</label>
        <input
          ref={fileRef}
          id="group-doc-file"
          name="file"
          type="file"
          accept="application/pdf,.pdf"
          disabled={busy}
          aria-invalid={formError ? true : undefined}
          aria-describedby={formError ? "group-doc-error" : undefined}
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            if (formError) setFormError(null);
            if (status) setStatus(null);
            if (jobNote) setJobNote(null);
          }}
        />
        <button type="submit" disabled={busy || !file} aria-busy={busy || undefined}>
          {busy ? "Wgrywanie…" : "Wgraj do grupy"}
        </button>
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
      </form>
    </main>
  );
}
