# Decisions — sh-03-04-frame-adr

Kanoniczny rejestr: `docs/vision.md`. Tu tylko wybory tej zmiany i uzasadnienie.

| ID w vision | Wybór | Dlaczego | Alternatywa odrzucona |
|---|---|---|---|
| D-76 | Kryteria S-1…S-11; progi trafności po pierwszym pomiarze; A vs B odłożone | Wynika z D-35, D-42, D-43; bez danych próg byłby zgadywany | Próg z góry (np. 90%) |
| D-77 | Granice i dane na granicach (ADR §1) | D-04, D-71; jedno miejsce decyzji ułatwia ewaluację | Logika w voice gateway |
| D-78 | Wspólny kontrakt tury SSE dla czatu i głosu | D-64; głos potrzebuje zdań strumieniowo | Osobne API per kanał |
| D-79 | `KnowledgeClient` + fake; samodzielne zapytanie; redakcja PII; bez retry | Ragger API-01 nie istnieje; Ragger loguje pełną treść (Ragger D-93) | Czekanie na Raggera; `history` w `/search` |
| D-80 | Dwufazowe `prepare/commit` z `confirmation_id` | AGENTS.md: kod egzekwuje zatwierdzenia; LLM nie może sam „potwierdzić” | Flaga `confirmed=true` |
| D-81 | Timeouty startowe zamiast celu latencji | D-35; rozmowa nie może zawisnąć | Cel < 1 s z pierwotnego szkicu |
| D-82 | `voice/gateway` zamiast `voice/native`; porty 8000/8001/8002/5173 | Po D-23 Track A nie jest „native” | Zostawić nazwę z D-18 |
| D-83 | Sesja konta na wejściu bot-core; transkrypt po redakcji PII w Langfuse i magazynie, Sentry tylko metadane | D-61, AGENTS.md (Sentry allowlist), REV-004/005 | Rozmowa dostępna po samym `conversation_id` |
| D-84 | `meta` i `escalation` bez Raggera (propozycja, REV-006) | D-04 „RAG tylko wtedy, kiedy musi”; latencja | Ragger przy każdej nie-akcji, dosłownie wg D-58 |

Wartości liczbowe (timeouty, 5 min ważności `confirmation_id`, 700 ms frazy)
to propozycje autora do akceptacji właściciela.
