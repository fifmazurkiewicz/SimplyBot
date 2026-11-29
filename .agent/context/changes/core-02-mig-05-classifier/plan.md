# CORE-02 + MIG-05 Implementation Plan

**Goal:** Klasyfikator P0 za portem classify, bez sieci w testach, eval /160.
**Architecture:** httpx + wymuszony function tool, lokalna walidacja i routing.
Synchroniczny port uruchamiany poza event loop; deadline całej odpowiedzi.
**Tech Stack:** Python 3.12, httpx, Pydantic, pytest, Decimal, YAML.
**Spec:** design.md, zaakceptowane przez koordynatora; metoda native.

## Global Constraints
Tylko feat/s1-classifier w bieżącym worktree; bez persona/, bank_client/, flows/.
google/gemini-3.8-flash; bez LangChain/CrewAI, retry i alternatywnych modeli.
Budżet 0.95 USD < 1 USD. Klucz odczytywany lokalnie, nigdy wypisywany.
Ryzyka i scenariusze: design.md oraz docs/testing-strategy.md R-06/07/09/11/12/13.
Oceny nie obniżają test depth.

## Review Focus
1. Nieprawidłowe tool arguments i niedozwolone sloty → bezpieczny błąd (T1).
2. Niska pewność i multi → pytanie bez wyszukiwania/akcji (T1/T2).
3. Wolny klasyfikator → filler i final w deadline, bez blokowania loop (T2).
4. PII w zapytaniu/wyjątku → brak wycieku w wiedzy i logach (T1/T2).
5. Crash, brak usage lub zbyt mały budżet → brak kolejnego POST (T3).

## T1 — Klient i klasyfikacja
Pliki: openrouter.py (HTTP/request/usage), classifier.py (wynik/port/stub),
llm_classifier.py (schema/prompt/walidacja/mapa), config.py, pyproject.toml,
uv.lock; tests/test_bot_core_classifier.py.
Interfejs: OpenRouterClient.complete(text, schema) -> completion z payload/cost;
LLMClassifier.classify(text) -> Classification. create_classifier(settings).
- [x] Najpierw test fake transport: card_lost_stolen + card_last4='0042' → action.
  `assert result.slots == {'card_last4': '0042'}`; multi → meta + clarification.
- [x] Uruchomić pytest pliku, potwierdzić red przed zmianą kodu.
- [x] Wdrożyć wymuszony tool, walidację P0/slotów, próg, redakcję search_query;
  nieznane pola, NaN/inf, duplikaty, błędny tool, truncated, HTTP errors odrzucone.
- [x] Sprawdzić próg 0.75 inclusive, wyjątki bez treści użytkownika/klucza;
  `uv run pytest services/bot-core/tests/test_bot_core_classifier.py`.

## T2 — Tura i konfiguracja
Pliki: main.py, cli.py, turns.py, responder.py, routers/conversations.py,
istniejące testy turns/cli, nowy test_bot_core_classifier_turns.py, .env.example,
docs/installation.md. Port pozostaje synchroniczny; SSE pola addytywne.
- [x] Testy multi, low confidence, action/escalation bez knowledge; fake transport
  przez rzeczywisty LLMClassifier. Timeout slow fake → filler + final.
- [x] Uruchomić red, następnie przesunąć pracę do task + to_thread i wait_for;
  deadline obejmuje oba etapy. Wyłącznie knowledge uruchamia wyszukiwanie.
- [x] main/CLI używają create_classifier; stare testy jawnie wybierają stub.
- [x] Testy turns, cli, classifier_turns zielone; celowo złamać izolację tras,
  potwierdzić red, przywrócić. Diagram Archify: źródło + HTML.

## T3 — Eval, raport i zamknięcie
Pliki: datasets/intents/evaluate.py, datasets/tests/test_evaluate.py,
datasets/intents/reports/, README datasetu; progress/evidence/reviews i roadmap.
Interfejs: evaluate(rows, classifier, budget ledger) → serializowalny raport;
CLI z gold v1.1, walidacja przez istniejący validate.py.
- [x] Testy metryk na niezależnym fixture: exact set ignoruje kolejność,
  błąd pozostaje w mianowniku; macierz single nie spłaszcza multi.
- [x] Testy budżetu: rezerwa przed POST, settle usage.cost Decimal, crash/restart,
  brak usage, limit graniczny; red → implementacja → green.
- [x] Eval sekwencyjny z write-ahead ledger; cena limitowana w provider.max_price,
  max_tokens ograniczone; token bound konserwatywny z bajtów requestu + margines.
  Nieznany koszt zatrzymuje. Klucz Settings z .env bez ujawnienia.
- [x] Uruchomić cały gold jeden raz, lub zapisać blocked/missing_key przy braku
  klucza. Raport JSON + Markdown, hash gold/promptu i koszt z usage.
- [x] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`,
  `uv run mypy`, `uv build --all-packages --out-dir /tmp/simplybot-core02-dist`.
- [ ] Niezależny implementation-review, disposition i poprawki. Roadmap/status
  zależne od rzeczywistych dowodów; render_roadmap_kanban.py po źródle.
- [ ] Commit, push origin feat/s1-classifier, gh run list/watch PR #3.

Automatyczne: testy, metryki, budget guard, lint/types/build/CI i diagram gates.
Ręczne: przegląd diff i raportu, niezależna ocena review. Bez produkcyjnych operacji.
