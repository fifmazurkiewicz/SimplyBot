# Evidence — s0-01-bot-core-turn (2026-11-29, macOS arm64)

| Kontrola | Wynik |
|---|---|
| `uv sync --locked`, `uv lock` | pydantic-settings 2.16.3 (+ python-dotenv 1.2.4), karencja 14 dni |
| TDD | przed implementacją: 3 błędy kolekcji (brak modułów) → po: 35 passed, 23 subtesty |
| `uv run ruff check .`, `ruff format --check .` | czysto |
| `uv run mypy` (strict + `pydantic.mypy`) | 19 plików bez błędów |
| Celowe zepsucie: `timeout=None` dla wyszukiwania wiedzy | T-4 (`test_slow_knowledge_...`) czerwony; przywrócone → zielony |
| `uv build --all-packages` | sdist + wheel; `bot_core/fixtures/knowledge.json` w wheelu |
| `FASTAPI_OTEL_AUTO_CONFIGURE=true` + `create_app` | aplikacja startuje; jawne `auto_configure=False` ma pierwszeństwo, brak eksportera w locku |
| Ręcznie: uvicorn 127.0.0.1:8000 + curl | `POST /v1/conversations` → greeting; tura → 2× `sentence` + `final` z cytatem `fake-toip-konto-proste`; nieznana rozmowa → 404 |
| Ręcznie: `bot-core-chat` | powitanie, odpowiedź z cytatem, „nie mam tej informacji” + konsultant, pożegnanie kończy rozmowę |

## Tabela regresji (behavioral-tests)

| Test | Chroni przed |
|---|---|
| `test_new_conversation_greets_and_asks_how_to_help` | rozmowa bez powitania (D-33) |
| `test_knowledge_question_is_answered_from_document_with_citation` | odpowiedź bez źródła / z markdown (R-05, D-63) |
| `test_question_without_evidence_says_so_instead_of_guessing` | zgadywanie bez dowodów, brak propozycji konsultanta (R-05) |
| `test_slow_knowledge_gets_filler_then_apology_and_turn_still_completes` | zawieszona rozmowa przy wolnej wiedzy (R-11) |
| `test_failing_knowledge_service_apologises_instead_of_erroring` | 500/urwany strumień przy awarii wiedzy (R-11) |
| `test_fast_answer_has_no_filler_and_searches_knowledge_once` | zbędny filler, podwójne wyszukiwanie |
| `test_goodbye_ends_conversation_without_searching_knowledge` | Ragger w trasie meta (D-84) |
| `test_greeting_with_a_question_is_not_treated_as_small_talk` | powitanie przesłania prośbę (formuła grzecznościowa nie jest intencją) |
| `test_turn_stream_follows_the_contract_for_ui_and_voice_gateway` | rozjazd kształtu SSE z ADR (R-13) |
| `test_citation_entries_have_document_id_title_and_locator` | rozjazd schematu cytatów (R-13) |
| `test_turn_for_unknown_conversation_is_not_found`, `..._valid_channel_and_ends_after_goodbye` | 404/409/422 kontraktu |
| `test_empty_or_oversized_utterance_is_rejected`, `test_utterance_length_limit_...` | nadużycie wejścia (granice 2000/2001, `asr_confidence`) |
| `test_settings_are_read_from_environment`, `test_default_environment_is_local` | konfiguracja z `.env.example` |
| `test_service_refuses_...production...`, `test_server_process_exits_with_error_in_production` | start bez kont poza lokalnym środowiskiem (D-83) |
| `test_real_ragger_client_is_not_available_before_s4` | ciche włączenie nieistniejącego klienta HTTP (D-85) |
| `test_cli_*` (3) | CLI nie odpowiada / nie kończy po pożegnaniu / nie działa jako proces |

## Ograniczenia
- Znane ostrzeżenie `StarletteDeprecationWarning` (decyzja: zostaje `httpx`).
- Magazyn rozmów w pamięci (S0); brak kont, PII i monitoringu — zaplanowane w S2.
- Gitleaks tylko w CI.

## Po implementation-review (runda 1: Revise, REV-001…007)

| Kontrola | Wynik |
|---|---|
| Nowe testy przed poprawką | 4 czerwone (anulowanie, wyjątek, meta po słowach, walidator); budżet pierwszego zdania już zielony (brakował tylko test) |
| Po poprawkach | 40 passed + 23 subtesty; ruff, format, mypy czysto |
| Mutacja: bez `work.cancel()` | `test_abandoned_turn_...` czerwony |
| Mutacja: `except Exception` → `except ZeroDivisionError` | `test_unexpected_turn_error_...` czerwony |
