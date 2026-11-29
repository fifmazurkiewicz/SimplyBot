# Frame — s0-01-bot-core-turn (S0: MIG-02 + RAG-01 + CORE-11)

**Problem:** bot-core ma tylko `/health`. Walking skeleton S0 wymaga tury
tekstowej end-to-end: rozmowa → tura → klasyfikacja → wiedza → odpowiedź z
cytatem, zgodnie z kontraktem z ADR 0001 §2–§3, §5 (D-78, D-79, D-84, D-85).
UI (MIG-06, SH-12) to osobna, następna zmiana na tym samym kontrakcie.

**Kogo dotyczy:** właściciel (pierwsza rozmowa z botem), UI i voice gateway
(późniejsi konsumenci kontraktu tury), CI.

**Kryteria sukcesu:**
- `POST /v1/conversations` → `conversation_id` + powitanie „W czym mogę pomóc?”.
- `POST /v1/conversations/{id}/turns` → SSE: `sentence`…, opcjonalnie `filler`,
  zawsze `final` `{intent, route, citations, end_conversation, escalation_reason}`.
- Pytanie wiedzowe → odpowiedź z treści fixture'u i cytat (tytuł dokumentu);
  brak dowodów → jawne „nie mam tej informacji”; wolna wiedza → fraza
  wypełniająca i komunikat po timeoucie, `final` zawsze emitowany.
- Trasa `meta` (powitanie/podziękowanie/pożegnanie) nie woła klienta wiedzy (D-84).
- Konfiguracja przez pydantic-settings (`BOT_CORE_*` z `.env.example`); poza
  `local`/`test` serwis nie startuje bez kont (D-83, CORE-14 w S2);
  `knowledge_client=http` odrzucone do S4 (D-85).
- Tekstowy CLI rozmawia z botem w procesie.
- Wszystkie checki i CI zielone.

**Poza zakresem:** LLM (S1), mock-bank (S1), `/interrupt` (S3), konta (S2),
trwały magazyn rozmów (S2; w S0 pamięć procesu), redakcja PII (S2), Langfuse/Sentry (S2).
