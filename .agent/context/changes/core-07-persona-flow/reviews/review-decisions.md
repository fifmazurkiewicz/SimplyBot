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

## Independent review (2026-11-29) — `reviews/independent-review.md`

Dyspozycja koordynatora: REV-01 opcja A; REV-01…08 Fix now; REV-09…11 Fix now (małe).

## IND-REV-01 — BankClient zwraca PromptSafeResult

- Finding: independent-review REV-01
- Severity: blocker
- Decision: Fix now (opcja A)
- Status: verified
- Evidence: `PromptSafeResult` (`for_prompt` + `data_for_code`); flow używa tylko `data_for_code`; testy ASGI + flow

## IND-REV-02 — sekrety po znormalizowanym kluczu + allowlista

- Finding: independent-review REV-02
- Severity: blocker
- Decision: Fix now
- Status: verified
- Evidence: `_SECRET_KEY_RE` + `_SAFE_KEYS`; parametryzowane testy cvv2/card_pin/…

## IND-REV-03 — NRB 26 cyfr, IBAN ze spacjami, int

- Finding: independent-review REV-03
- Severity: blocker
- Decision: Fix now
- Status: verified
- Evidence: `_NRB`/`_IBAN`/stringify int; `test_spaced_iban_and_bare_nrb…`, `test_int_pan…`

## IND-REV-04 — tekst swobodny / nieznane pola

- Finding: independent-review REV-04
- Severity: major
- Decision: Fix now
- Status: verified
- Note: verification.md → verified (partial) (brak „PIN to…"); zamknięte 2026-11-29
- Evidence: allowlista + `_FREE_SECRET` z wypełniaczami (`PIN to 9911`, `kod cvv jest 123`); test `note` odrzucony; `test_free_text_secret_variants_with_fillers_are_scrubbed`

## IND-REV-05 — persona/profile w turze

- Finding: independent-review REV-05
- Severity: major
- Decision: Fix now
- Status: verified
- Evidence: test turn extra `persona_id`; `profile_id` ignorowane do CORE-14

## IND-REV-06 — allowlista tool/phase

- Finding: independent-review REV-06
- Severity: major
- Decision: Fix now
- Status: verified
- Evidence: `_validate_tool_path`; test `../audit`

## IND-REV-07 — HttpBankClient bez lifespan + seed sync

- Finding: independent-review REV-07
- Severity: major
- Decision: Fix now
- Status: verified
- Evidence: `create_app` buduje Http od razu; test zgodności Fake↔seed.yaml

## IND-REV-08 — testy maskowania

- Finding: independent-review REV-08
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: parametryzacja + property-style; integracja PromptSafeResult

## IND-REV-09 — SecretStr token

- Finding: independent-review REV-09
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: `mock_bank_token: SecretStr`; test repr

## IND-REV-10 — mapowanie 4xx/timeout

- Finding: independent-review REV-10
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: kod w `ToolCallError` bez body; MockTransport timeout

## IND-REV-11 — dokumentacja/proces

- Finding: independent-review REV-11
- Severity: minor
- Decision: Fix now
- Status: verified
- Evidence: ten plik + `progress.md`; status CORE-07 Done po weryfikacji
