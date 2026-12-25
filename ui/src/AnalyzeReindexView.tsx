import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { AnalyzeReviewItem } from "./AnalyzeReviewItem";
import type { Answer, Message, Plan, PostMessage, SessionState } from "./analyzeApi";
import { DocumentChunks } from "./DocumentChunks";
import { useAnalyzeSession } from "./useAnalyzeSession";
import { changeKind } from "./wordDiff";

const STATE_LABELS: Record<SessionState, string> = {
  analyzing: "Asystent czyta dokumenty…",
  awaiting_answers: "Czeka na Twoje odpowiedzi",
  planning: "Asystent układa plan…",
  awaiting_plan_approval: "Plan czeka na Twoją zgodę",
  running: "Porządkowanie w toku…",
  review: "Przegląd przed publikacją",
  published: "Opublikowane",
  rolled_back: "Wycofane — działa tryb domyślny",
  failed: "Analiza nie powiodła się",
  cancelled: "Analiza przerwana",
};

const CANCELLABLE = new Set<SessionState>([
  "analyzing",
  "awaiting_answers",
  "planning",
  "awaiting_plan_approval",
  "running",
  "review",
]);

const usd = (value: number) => `${value.toFixed(2).replace(".", ",")} USD`;

function Confirm({
  text,
  label,
  busy,
  onConfirm,
  onCancel,
}: {
  text: string;
  label: string;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  useEffect(() => cancelRef.current?.focus(), []);
  return (
    <div
      className="group-confirm"
      role="alertdialog"
      aria-label={label}
      aria-describedby="analyze-confirm-text"
      onKeyDown={(event) => {
        if (event.key === "Escape" && !busy) onCancel();
      }}
    >
      <p id="analyze-confirm-text">{text}</p>
      <div className="group-actions">
        <button type="button" disabled={busy} onClick={onConfirm}>
          {label}
        </button>
        <button
          ref={cancelRef}
          type="button"
          className="secondary"
          disabled={busy}
          onClick={onCancel}
        >
          Anuluj
        </button>
      </div>
    </div>
  );
}

/** Przyciski odpowiedzi: propozycje asystenta, a bez nich opcje z pytań. */
function QuickReplies({
  message,
  busy,
  onSend,
}: {
  message: Message;
  busy: boolean;
  onSend: (body: PostMessage) => void;
}) {
  const proposals = message.proposals ?? [];
  if (proposals.length > 0) {
    return (
      <div className="group-actions">
        {proposals.map((p) => (
          <button
            key={p.proposal_id}
            type="button"
            className="secondary"
            disabled={busy}
            onClick={() =>
              onSend({
                content: p.content ?? (p.answers?.length ? undefined : p.label),
                answers: p.answers,
                request_plan: p.request_plan ?? false,
              })
            }
          >
            {p.label}
            {p.recommended ? " (polecane)" : ""}
          </button>
        ))}
      </div>
    );
  }
  return (message.questions ?? []).map((question) => {
    const options: [string, Answer["value"]][] =
      question.kind === "yes_no"
        ? [
            ["Tak", true],
            ["Nie", false],
          ]
        : question.kind === "single_choice"
          ? (question.options ?? []).map((o) => [o, o])
          : [];
    return options.length === 0 ? null : (
      // biome-ignore lint/a11y/useSemanticElements: grupa przycisków, nie pola formularza
      <div
        key={question.question_id}
        className="group-actions"
        role="group"
        aria-label={question.text}
      >
        {options.map(([label, value]) => (
          <button
            key={label}
            type="button"
            className="secondary"
            disabled={busy}
            onClick={() => onSend({ answers: [{ question_id: question.question_id, value }] })}
          >
            {label}
            {question.suggested === label ? " (polecane)" : ""}
          </button>
        ))}
      </div>
    );
  });
}

function PlanCard({
  plan,
  subject,
  busy,
  onApprove,
}: {
  plan: Plan;
  subject: string;
  busy: boolean;
  onApprove: () => void;
}) {
  const [consent, setConsent] = useState(false);
  const { estimate } = plan;
  return (
    <section className="analyze-plan" aria-label="Plan porządkowania">
      <h3>Plan (wersja {plan.version})</h3>
      {plan.summary ? <p>{plan.summary}</p> : null}
      <ul>
        {plan.operations.map((op) => (
          <li key={op.op_id}>{op.description}</li>
        ))}
      </ul>
      <p className="analyze-cost">
        Szacowany koszt: <strong>{usd(estimate.cost_usd_min)}</strong> –{" "}
        <strong>{usd(estimate.cost_usd_max)}</strong> · czas ok.{" "}
        {Math.max(1, Math.round(estimate.duration_s / 60))} min
      </p>
      <label className="analyze-consent">
        <input
          type="checkbox"
          checked={consent}
          onChange={(event) => setConsent(event.target.checked)}
        />
        Zgadzam się na koszt do {usd(estimate.cost_usd_max)} i reindeksację: {subject}.
      </label>
      <button type="button" disabled={!consent || busy} onClick={onApprove}>
        Akceptuję plan i reindeksację
      </button>
      <p className="hint">Chcesz coś zmienić? Napisz to asystentowi, a przygotuje nowy plan.</p>
    </section>
  );
}

/** D-148: asystent porządkowania danych — rozmowa po lewej, treść do indeksu po prawej. */
export function AnalyzeReindexView({
  groupId,
  groupName,
  doc,
  onClose,
  onSessionExpired,
}: {
  groupId: string;
  groupName: string;
  doc?: { doc_id: string; title: string };
  onClose: () => void;
  onSessionExpired: () => void;
}) {
  const state = useAnalyzeSession({ groupId, docId: doc?.doc_id }, onSessionExpired);
  const { api, session, messages, items, dropped, busy, run } = state;
  const [limit, setLimit] = useState("1");
  const [draft, setDraft] = useState("");
  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const [onlyChanged, setOnlyChanged] = useState(false);
  const [confirm, setConfirm] = useState<"publish" | "rollback" | "cancel" | null>(null);
  const [tab, setTab] = useState<"chat" | "content">("chat");
  const headingRef = useRef<HTMLHeadingElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => headingRef.current?.focus(), []);

  const subject = doc ? `tylko dokument „${doc.title}”` : `cała grupa „${groupName}”`;
  const phase = session?.state;
  const canTalk = phase === "awaiting_answers" || phase === "awaiting_plan_approval";
  const last = messages.at(-1);
  const flagged = items.filter((i) => i.verification.status === "flagged");
  const unresolved = flagged.filter((i) => i.status !== "accepted" && i.status !== "rejected");
  const regenerating = items.some((i) => i.status === "regenerating");
  const shown = (onlyFlagged ? flagged : items).filter(
    (i) => !onlyChanged || changeKind(i.source.original_text, i.text) !== "unchanged",
  );

  function send(body: PostMessage) {
    if (!session) return;
    void run(async () => {
      const result = await api.post(session.session_id, body);
      state.addMessage(result.message);
      state.setSession(result.session);
      setDraft("");
    }).then(() => inputRef.current?.focus());
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (draft.trim()) send({ content: draft.trim() });
  }

  function start(event: FormEvent) {
    event.preventDefault();
    const value = Number(limit.replace(",", "."));
    if (!(value > 0)) return;
    state.reset();
    void run(async () => state.setSession(await api.create(value)));
  }

  function transition(kind: "publish" | "rollback" | "cancel") {
    if (!session) return;
    void run(async () => state.setSession(await api[kind](session.session_id))).then(() => {
      setConfirm(null);
      headingRef.current?.focus();
    });
  }

  const confirmations = {
    publish: [`Opublikować wynik? Od teraz bot użyje nowej wersji: ${subject}.`, "Tak, opublikuj"],
    rollback: [`Wycofać wynik i wrócić do trybu domyślnego? Dotyczy: ${subject}.`, "Tak, wycofaj"],
    cancel: [
      "Przerwać analizę? Niepublikowany wynik przepadnie, a poniesiony koszt nie wróci.",
      "Tak, przerwij",
    ],
  };

  let content: ReactNode;
  if (items.length > 0) {
    content = (
      <>
        <p className="status" role="status">
          Pozycji: {items.length} · oflagowanych do decyzji: {unresolved.length}
        </p>
        <label className="analyze-consent">
          <input
            type="checkbox"
            checked={onlyFlagged}
            onChange={(event) => setOnlyFlagged(event.target.checked)}
          />
          Tylko oflagowane
        </label>
        <label className="analyze-consent">
          <input
            type="checkbox"
            checked={onlyChanged}
            onChange={(event) => setOnlyChanged(event.target.checked)}
          />
          Tylko zmienione
        </label>
        <p className="hint">W porównaniu usunięte słowa są przekreślone, a dodane podkreślone.</p>
        {phase === "running" ? (
          <p className="hint">Zmiany pojawiają się na żywo. Decyzje podejmiesz po zakończeniu.</p>
        ) : null}
        <ul className="analyze-items" aria-label="Treść do indeksu">
          {shown.map((item) => (
            <AnalyzeReviewItem
              key={item.item_id}
              item={item}
              editable={phase === "review"}
              onPatch={(patch) =>
                run(async () => {
                  if (session) {
                    state.putItem(await api.patch(session.session_id, item.item_id, patch));
                  }
                })
              }
              onUndo={() =>
                void run(async () => {
                  if (session) state.putItem(await api.undo(session.session_id, item.item_id));
                })
              }
            />
          ))}
        </ul>
        {shown.length === 0 ? <p className="hint">Brak pozycji dla wybranych filtrów.</p> : null}
        {dropped.length > 0 ? (
          <section aria-label="Pominięte fragmenty">
            <h4>Pominięte fragmenty</h4>
            <ul>
              {dropped.map((d) => (
                <li key={d.seq}>
                  <del>{d.reason}</del>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </>
    );
  } else if (doc) {
    content = (
      <>
        <p className="hint">Obecna treść dokumentu w indeksie (tryb domyślny).</p>
        <DocumentChunks
          docId={doc.doc_id}
          groupId={groupId}
          status="completed"
          onSessionExpired={onSessionExpired}
        />
      </>
    );
  } else {
    const findings = session?.report?.findings ?? [];
    content =
      findings.length > 0 ? (
        <ul aria-label="Co znalazł asystent">
          {findings.map((finding) => (
            <li key={finding.summary}>{finding.summary}</li>
          ))}
        </ul>
      ) : (
        <p className="hint">Tu pojawi się treść przygotowana do indeksu.</p>
      );
  }

  return (
    <main className="analyze">
      <div className="page-header">
        <h2 ref={headingRef} tabIndex={-1}>
          Asystent porządkowania danych
        </h2>
        <button type="button" className="secondary page-header-action" onClick={onClose}>
          Wróć do listy
        </button>
      </div>
      <p className="hint">
        Zakres: {subject}. Asystent tłumaczy, proponuje i dopytuje — decyzje należą do Ciebie.
      </p>
      {state.error ? (
        <div className="error" role="alert">
          <p>{state.error}</p>
          {session === undefined ? (
            <button type="button" className="secondary" onClick={state.retry}>
              Spróbuj ponownie
            </button>
          ) : null}
        </div>
      ) : null}
      {state.offline ? (
        <p className="status" role="status">
          Utracono połączenie. Łączę ponownie…
        </p>
      ) : null}
      {session === undefined && !state.error ? (
        <p className="status" role="status">
          Ładuję analizę…
        </p>
      ) : null}

      {session === null || phase === "failed" || phase === "cancelled" ? (
        <form className="group-form analyze-start" onSubmit={start}>
          {session?.failure ? <p className="error">{session.failure.message}</p> : null}
          <p>
            Asystent przejrzy dokumenty i zada pytania. To kosztuje: ustaw limit, powyżej którego
            nic nie zostanie wydane. Reindeksacja wymaga osobnej zgody po zobaczeniu planu.
          </p>
          <label>
            Limit kosztu (USD)
            <input
              inputMode="decimal"
              value={limit}
              onChange={(event) => setLimit(event.target.value)}
            />
          </label>
          <button type="submit" disabled={busy || !(Number(limit.replace(",", ".")) > 0)}>
            {busy ? "Uruchamiam…" : "Rozpocznij analizę"}
          </button>
        </form>
      ) : null}

      {session ? (
        <>
          <p className="status" role="status">
            {STATE_LABELS[session.state]} · wydano {usd(session.cost.spent_usd)} z{" "}
            {usd(session.cost.limit_usd)}
          </p>
          {phase === "running" && session.progress ? (
            <div>
              <progress
                aria-label="Postęp porządkowania"
                value={session.progress.items_done}
                max={session.progress.items_total || undefined}
              />
              <p className="hint">
                Pozycje: {session.progress.items_done}
                {session.progress.items_total ? ` z ${session.progress.items_total}` : ""} ·
                dokumenty: {session.progress.documents_done} z {session.progress.documents_total}
              </p>
            </div>
          ) : null}
          <fieldset className="analyze-tabs">
            <legend className="visually-hidden">Widok</legend>
            {(["chat", "content"] as const).map((name) => (
              <button
                key={name}
                type="button"
                className="secondary"
                aria-pressed={tab === name}
                onClick={() => setTab(name)}
              >
                {name === "chat" ? "Rozmowa" : "Treść"}
              </button>
            ))}
          </fieldset>
          <div className="analyze-columns" data-tab={tab}>
            <section className="analyze-chat" aria-label="Rozmowa z asystentem">
              <div role="log" aria-label="Dialog" className="analyze-log">
                {messages.map((message) => (
                  <div key={message.message_id} className={`analyze-msg analyze-${message.role}`}>
                    <p>
                      <strong>{message.role === "user" ? "Ty" : "Asystent"}:</strong>{" "}
                      {message.content}
                    </p>
                    {(message.questions ?? []).map((q) => (
                      <div key={q.question_id}>
                        <p>{q.text}</p>
                        {q.why ? <p className="hint">{q.why}</p> : null}
                        {q.kind === "multi_choice" && q.options ? (
                          <p className="hint">Możliwe odpowiedzi: {q.options.join(", ")}</p>
                        ) : null}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
              {phase === "awaiting_answers" && last?.role === "assistant" ? (
                <QuickReplies message={last} busy={busy} onSend={send} />
              ) : null}
              {phase === "awaiting_plan_approval" && session.plan ? (
                <PlanCard
                  key={session.plan.plan_id}
                  plan={session.plan}
                  subject={subject}
                  busy={busy}
                  onApprove={() =>
                    void run(async () => {
                      if (session.plan) {
                        state.setSession(await api.approve(session.session_id, session.plan));
                      }
                    })
                  }
                />
              ) : null}
              {canTalk ? (
                <form className="analyze-editor" onSubmit={submit}>
                  <label>
                    Twoja odpowiedź
                    <textarea
                      ref={inputRef}
                      rows={3}
                      maxLength={8000}
                      value={draft}
                      onChange={(event) => setDraft(event.target.value)}
                    />
                  </label>
                  <div className="group-actions">
                    <button type="submit" disabled={busy || !draft.trim()}>
                      Wyślij
                    </button>
                    {phase === "awaiting_answers" ? (
                      <button
                        type="button"
                        className="secondary"
                        disabled={busy}
                        onClick={() =>
                          send({
                            content: draft.trim() || "Zaproponuj plan.",
                            request_plan: true,
                          })
                        }
                      >
                        Zaproponuj plan
                      </button>
                    ) : null}
                  </div>
                </form>
              ) : null}
            </section>
            <section className="analyze-content" aria-label="Treść do indeksu">
              {content}
            </section>
          </div>

          {confirm ? (
            <Confirm
              text={confirmations[confirm][0]}
              label={confirmations[confirm][1]}
              busy={busy}
              onConfirm={() => transition(confirm)}
              onCancel={() => setConfirm(null)}
            />
          ) : (
            <div className="group-actions">
              {phase === "review" ? (
                <button
                  type="button"
                  disabled={busy || !state.loaded || unresolved.length > 0 || regenerating}
                  onClick={() => setConfirm("publish")}
                >
                  Opublikuj
                </button>
              ) : null}
              {phase === "published" ? (
                <button type="button" disabled={busy} onClick={() => setConfirm("rollback")}>
                  Wycofaj
                </button>
              ) : null}
              {phase && CANCELLABLE.has(phase) ? (
                <button
                  type="button"
                  className="danger"
                  disabled={busy}
                  onClick={() => setConfirm("cancel")}
                >
                  Przerwij analizę
                </button>
              ) : null}
            </div>
          )}
          {phase === "published" ? (
            <p className="hint">Żeby przeanalizować ponownie, najpierw wycofaj ten wynik.</p>
          ) : null}
          {phase === "review" && unresolved.length > 0 ? (
            <p className="hint">Publikacja wymaga decyzji o wszystkich oflagowanych pozycjach.</p>
          ) : null}
        </>
      ) : null}
    </main>
  );
}
