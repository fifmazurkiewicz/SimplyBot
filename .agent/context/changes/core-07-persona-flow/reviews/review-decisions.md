# Review decisions — core-07-persona-flow (implementation-review)

Źródło: `reviews/implementation-review.md` (2026-11-29).

## REV-001 — Roadmap CORE-07 Done przed zamknięciem review

- Finding: `implementation-review.md` REV-001
- Severity: medium
- Decision: Fix now
- Status: verified
- Evidence: po poprawkach REV-002…005 i zielonych testach roadmap ponownie Done; `progress.md` + kanban zsynchronizowane

## REV-002 — Test create nie asercuje `persona_id` w ConversationStore

- Finding: `implementation-review.md` REV-002
- Severity: medium
- Decision: Fix now
- Status: verified
- Evidence: `test_persona_catalog.py` asercuje `app.state.store.get(...).persona_id`; typ `Conversation.persona_id: str`

## REV-003 — installation.md bez `BOT_CORE_MOCK_BANK_TOKEN`

- Finding: `implementation-review.md` REV-003
- Severity: low
- Decision: Fix now
- Status: verified
- Evidence: `docs/installation.md` — wiersze URL (pusty → Fake) + `BOT_CORE_MOCK_BANK_TOKEN`

## REV-004 — FakeBankClient bez kart Anny/Tomasza

- Finding: `implementation-review.md` REV-004
- Severity: low
- Decision: Fix now
- Status: verified
- Evidence: `_CARDS` uzupełnione; test fake pokrywa anna/tomasz

## REV-005 — Brak walidacji tokenu przy ustawionym mock_bank_url

- Finding: `implementation-review.md` REV-005
- Severity: low
- Decision: Fix now
- Status: verified
- Evidence: `check_startup` + `test_mock_bank_url_requires_token`
