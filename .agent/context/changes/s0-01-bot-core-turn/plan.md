# Plan — s0-01-bot-core-turn

Zakres: `services/bot-core` + `.env.example`/docs. Bez UI, LLM, mock-banku.

## Kroki

| # | Krok | Rodzaj |
|---|---|---|
| P-1 | `uv add --package bot-core pydantic-settings` (karencja 14 dni) | ręczny |
| P-2 | TDD: testy behawioralne T-1…T-9 (czerwone) | tdd |
| P-3 | `config.py` (Settings `BOT_CORE_*`), `knowledge.py` (port + fake + fixture), `classifier.py` (stub), `responder.py` (szablony), `conversations.py` (magazyn w pamięci), `routers/conversations.py` (kontrakt tury SSE z fillerem i timeoutami), `main.py` (create_app, telemetry off, guard środowiska), `cli.py` | implementacja |
| P-4 | Checki: ruff, format, mypy strict, pytest; ręcznie `uvicorn` + `curl -N` tury | weryfikacja |
| P-5 | Docs: `docs/installation.md` (jak porozmawiać: curl i CLI), `docs/api-reference.md` → nowy kontrakt (legacy usuwam z tej strony), `testing-strategy.md` (znane ostrzeżenie, nowe testy w profilu) | ręczny |
| P-6 | Review (świeży subagent) → poprawki → commit → push → CI | review |
| P-7 | Roadmapa: MIG-02, RAG-01, CORE-11 Done; re-render | ręczny |

## Testy (z mapy ryzyk; poziom: API przez `TestClient`, SSE parsowane z odpowiedzi)

| ID | Zachowanie | Ryzyko |
|---|---|---|
| T-1 | Nowa rozmowa zwraca id i powitanie „W czym mogę pomóc?” | R-13 |
| T-2 | Pytanie o opłatę z fixture'u → zdanie z faktem z dokumentu, `final.route=knowledge`, cytat z tytułem; brak markdown | R-05, R-13 |
| T-3 | Pytanie bez dowodów → „nie mam tej informacji…”, brak cytatów | R-05 |
| T-4 | Wolny klient wiedzy (> timeout) → `filler`, potem komunikat „nie mogę teraz tego sprawdzić”, `final` emitowany, czas odpowiedzi ograniczony | R-11, R-05 |
| T-5 | Pożegnanie → `route=meta`, `end_conversation=true`, klient wiedzy nie był wołany | D-84 |
| T-6 | Tura do nieistniejącej rozmowy → 404; pusty tekst i tekst > 2000 znaków → 422 | R-13, nadużycie wejścia |
| T-7 | `BOT_CORE_ENVIRONMENT=production` → aplikacja nie startuje; `BOT_CORE_KNOWLEDGE_CLIENT=http` → nie startuje | D-83, D-85 |
| T-8 | CLI: pytanie na stdin → odpowiedź z cytatem na stdout | CORE-11 |
| T-9 | Istniejące `/health` dalej działa | R-03 |

Weryfikacja zła: celowo usunąć timeout wiedzy → T-4 musi być czerwony.

## Weryfikacja i dowody
`uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest`;
ręcznie `uv run --package bot-core uvicorn bot_core.main:app --port 8000` +
`curl -N -X POST .../turns`; wynik CI po pushu. Dowody w `evidence.md`.

## Uzupełnienia po plan-review (PR-01…PR-17)

### Kontrakt (wiąże UI i voice gateway)
- `POST /v1/conversations` body `{channel: "text"|"voice", persona_id?: str≤64, profile_id?: str≤64}`
  → 201 `{conversation_id (uuid4 hex), greeting}`; zły/brak `channel` → 422. Kanał stały.
- `POST /v1/conversations/{id}/turns` body `{text: 1…2000 znaków po przycięciu, asr_confidence?: 0…1}`;
  nieznana rozmowa → 404, zakończona (po pożegnaniu) → 409 — rozstrzygane przed startem strumienia.
- SSE (`text/event-stream`): `event: filler` (≤1, przed zdaniami), `event: sentence` (≥1),
  `event: final` (dokładnie raz, ostatni). `data:` to JSON: `{"text"}` dla filler/sentence;
  `final` = `{intent, route, citations: [{doc_id, title, locator}], end_conversation, escalation_reason: null}`.
- `intent` ze stubu: `greeting`/`thanks`/`goodbye` (trasa `meta`, intencje meta z katalogu CORE-01)
  albo `unclassified` (trasa `knowledge`) — CORE-02 zastąpi je etykietami katalogu.
- Bez dowodów: „Nie mam tej informacji…” + propozycja konsultanta (ADR §3).
- Timeouty: `filler_after_s` i `timeout_first_sentence_s` od przyjęcia tury; `timeout_knowledge_s`
  od startu wyszukiwania; wyjątek klienta wiedzy = ta sama ścieżka co timeout (`unavailable`), nigdy 500.
- Logi: tylko etap i rodzaj zdarzenia, bez treści wypowiedzi.

### Środowisko i uruchomienie
- `BOT_CORE_ENVIRONMENT` domyślnie `local`; `test` dla testów; `production` → `RuntimeError` przy
  imporcie aplikacji (proces uvicorna kończy się kodem ≠ 0). Testy nie czytają `.env` (`_env_file=None`).
- Uruchamianie na `127.0.0.1`, jeden worker; magazyn w pamięci — restart lub `--reload` czyści rozmowy;
  limit 1000 rozmów (najstarsze usuwane).
- CLI `bot-core-chat` używa tej samej `run_turn` co router; runtime nie importuje `httpx`.
- Fake wiedzy: słowa małymi literami (`\w+`), ręcznie dobrane formy fleksyjne w fixture'ze,
  próg ≥ 2 wspólnych słów kluczowych.

### Scenariusze zmiany (ocena robocza, do potwierdzenia przez właściciela)

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| UI/gateway dostaje strumień w innym kształcie niż ADR (np. brak `final`) | średni | średnie | T-10 kontrakt surowego strumienia (R-13) |
| Rozmowa zawisa przy wolnej lub padniętej wiedzy | średni | średnie | T-4, T-11 wyjątek, T-12 brak fillera przy szybkiej odpowiedzi (R-11) |
| Bot zgaduje bez dowodów | średni | średnie | T-2, T-3 (R-05) |
| **Nadużycie:** zalewanie API długimi/pustymi wypowiedziami lub tysiącami rozmów | niski (lokalnie) | średnie | T-6, T-13 granice długości i `asr_confidence`, limit magazynu |
| **Nadużycie:** uruchomienie bez kont poza lokalnym środowiskiem | wysoki | niskie | T-7 + test procesu z kodem ≠ 0 (D-83) |

### Dodatkowe testy
T-10 kontrakt strumienia, T-11 wyjątek klienta wiedzy, T-12 brak fillera i jedno wywołanie wiedzy,
T-13 granice 2000/2001 i `asr_confidence`, T-14 422 dla złego `channel` i 409 po pożegnaniu,
T-15 domyślne środowisko `local`, T-16 proces w `production` kończy się błędem, T-17 CLI jako proces.

### Poza S0 (YAGNI)
`HttpKnowledgeClient`, timeouty klasyfikacji/narzędzi, abstrakcja magazynu, konta i `account_id`
(CORE-14, S2), redakcja PII, Sentry/Langfuse (SH-09/EVAL-04, S2 — brak Sentry to znana luka
produkcyjna), `/interrupt` (S3), diagram (SH-11).

### Weryfikacja
`uv sync --locked`, ruff check, ruff format --check, mypy, pytest, `uv build --all-packages`;
ręcznie uvicorn + `curl -N`; po pushu `gh run watch`.
