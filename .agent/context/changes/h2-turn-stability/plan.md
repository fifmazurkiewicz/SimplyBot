# Plan H2 — turn stability

## Zadania

1. **Log redaction** — formatuj + redaguj wiadomość; `args=()` (nie `None`); specjalnie `uvicorn.access` (redakcja elementów krotki, bez niszczenia struktury). Test regresji placeholderów i unpack.
2. **turn failed + reason** — bezpieczny kod z typu wyjątku; log z `exc_info` (PII redagowane); `technical_problem(reason=…)`; outcome Debug `technical:<code>`; UI zawsze z kodem.
3. **answer vs stream** — przy `final` UI ustawia treść z `knowledge_answer.sentences` (gdy brak `rejected`); test kwot.
4. **Rozmowy → Debug** — przycisk w detalu transkryptu (tura bota) → `onOpenDebugTurn`.

## PR-y (małe)

- A: fix log redaction
- B: turn failure reason (+ Debug outcome)
- C: answer final + Conversations→Debug link (+ docs/roadmap)
