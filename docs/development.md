# Rozwój SimplyBot

## Struktura repozytorium (uv workspace, D-18)

```text
pyproject.toml           # root workspace'u: grupa dev (w tym MkDocs), ruff, mypy, pytest
uv.lock                  # wspólny lockfile (commitowany; exclude-newer 14 dni)
.github/workflows/ci.yml # Gitleaks; Python (lint, format, typy, testy, smoke EVAL-02/03, build);
                         # UI (Biome, typy, Vitest, build); UI e2e (Playwright)
services/
  bot-core/              # lokalnie :8080 (proxy UI), start `uvicorn … --factory`; src/bot_core:
                         #   config.py (BOT_CORE_*), turns.py, intent_classifier.py, answer.py,
                         #   ragger_client.py (jedyny klient Raggera, ADR 0002), knowledge.py,
                         #   products.py (słownik produktów D-118), retention.py,
                         #   logging_redaction.py, debug_trace.py, routers/…
  mock-bank/             # port 8001 — SQLite, prepare/commit
voice/                   # gateway :8002 — audio WS, STT/TTS (docs/voice-gateway.md)
datasets/                # intents/, scenarios/, tests/
docs/                    # vision, ADR, roadmapa, eval/, architecture/, OPS
.agent/context/          # changes/<id>/, archive/
scripts/                 # roadmap kanban, toipa_eval_harness.py (H4/EVAL-03)
ui/                      # React+Vite :5173 — App, DebugView, ConversationsView, VoiceCall; Vitest,
                         #   e2e/ (Playwright: czat, dostępność, panel źródeł)
```

Nowy pakiet w `services/` lub `voice/` z własnym `pyproject.toml` (backend
`uv_build`, układ `src/`) automatycznie trafia do workspace'u; dodaj go też do
`dependencies` i `[tool.uv.sources]` w root `pyproject.toml`.

## Historia: usunięty prototyp (`legacy/`)

MIG-03 usunął katalog `legacy/simplybot/` (stary czat RAG: upload, Qdrant,
embeddingi, Streamlit, stary SDK ElevenLabs). Ostatni commit z tym drzewem:
`50bea29f861c158396461a9cc3a38905470a8bf3` — przeglądaj
`git show 50bea29:legacy/simplybot/`.

## Codzienna praca

```bash
uv sync                                   # środowisko
uv run ruff check .                       # lint
uv run ruff format .                      # formatowanie (CI: --check)
uv run mypy                               # typy (strict, services/)
uv run pytest                             # testy wszystkich serwisów (w tym test allowlisty logów)
uv add --package bot-core <pakiet>        # zależność serwisu
uv add --dev <pakiet>                     # narzędzie deweloperskie
```

## Ragger live (grupa simplybot)

W repo Raggera (`backend/`): `uv run ragger-admin group create simplybot`, potem
`uv run ragger-admin key create --app simplybot --group simplybot --scope read`
(klucz raz; w SimplyBot: `RAGGER_BASE_URL`/`RAGGER_URL` + `RAGGER_API_KEY`, header `Authorization: Bearer` (+ `X-API-Key`)).
Live smoke (skip bez env): `uv run pytest services/bot-core/tests/test_ragger_live_search.py -q`.

## UI

```bash
cd ui
npm ci
npx biome ci .          # lint + format (CI); `npm run format` poprawia
npm run typecheck
npm test               # Vitest + Testing Library (jsdom)
npm run build
npm run e2e            # Playwright (czat na atrapie wiedzy; własne porty 18082/15174)
```

E2E uruchamia własnego bot-core (`BOT_CORE_KNOWLEDGE_CLIENT=fake`, klasyfikator stub)
i UI na portach 18082/15174 (nie dotyka wspólnych 8080/5173), bez sieci do Raggera.
Każde uruchomienie dostaje świeże bazy kont i rozmów w nowym katalogu
`simplybot-e2e-*` w katalogu tymczasowym systemu, usuwanym po zakończeniu.
W CI zadanie „UI e2e” instaluje Chromium (`npx playwright install --with-deps chromium`);
lokalnie, gdy rewizja Chromium z `@playwright/test` nie jest pobrana, wskaż istniejący
plik wykonywalny: `E2E_CHROMIUM_PATH=/ścieżka/do/chrome npm run e2e`.

Fixture'y SSE w `ui/src/test/fixtures/` są nagrane z prawdziwego bot-core — po
zmianie kontraktu tury nagraj je ponownie z roota repo:

```bash
uv run python - <<'PY'
from fastapi.testclient import TestClient
from bot_core.config import Settings
from bot_core.main import create_app
c = TestClient(create_app(Settings(_env_file=None, environment="test")))
for name, text in [("turn-knowledge", "Ile kosztuje wypłata z bankomatu za granicą?"),
                   ("turn-goodbye", "Dziękuję, do widzenia"),
                   ("turn-no-evidence", "Jaki będzie kurs bitcoina?")]:
    cid = c.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    r = c.post(f"/v1/conversations/{cid}/turns", json={"text": text})
    open(f"ui/src/test/fixtures/{name}.sse", "w").write(r.text)
PY
```

Limit całej tury w UI: 30 s (`TURN_TIMEOUT_MS` w `ui/src/App.tsx`).
Styl: czysty CSS z tokenami w `:root`, jasny/ciemny motyw, cele ≥ 44 px, widoczny fokus.
Treść bota i źródeł zawsze jako tekst (Biome: `noDangerouslySetInnerHtml` = error).
UI nie pisze do `console.*` ani nie ma SDK monitoringu (test `test_observability_allowlist.py`).
Przy deployu UI i bot-core muszą być pod tym samym originem (albo bot-core dostaje CORS).

## Eval harness

```bash
# smoke / właściciel: docs/eval/README.md
uv run python scripts/toipa_eval_harness.py --runs 1 --only 1,3,M1 --base http://127.0.0.1:8080
uv run python scripts/toipa_eval_harness.py --stub --runs 1 --only 1,3,M1 --out-dir /tmp/h4-stub
# pomiar z progami regresji (D-120) — live tylko za zgodą na koszt, na własnym porcie:
uv run python scripts/toipa_eval_harness.py --runs 2 --thresholds docs/eval/h4-quality-thresholds.json \
  --max-estimated-cost 0.30 --base http://127.0.0.1:18085
```

CI uruchamia wyłącznie atrapy (EVAL-02 SC-03 `--stub`, EVAL-03 `--stub`): bez Raggera, modelu
i sekretów. Pomiar live z progami jest ręczny (opt-in, preflight kosztu).

## Monitoring i logi

Bez zewnętrznego monitoringu błędów (D-119). Awarie: lokalny log po redakcji (`logging_redaction`), zakładka **Debug**
(D-105) i opcjonalny Langfuse. Co wolno zapisać w logu: [observability.md](observability.md)
(allowlista metadanych; test skanuje klucze `extra=`).

## Tablica roadmapy

```bash
uv run python scripts/render_roadmap_kanban.py   # re-render docs/roadmap-kanban.html
uv run python scripts/roadmap_server.py          # http://127.0.0.1:8766/ (komentarze)
# Stan i fazy: http://127.0.0.1:8766/roadmap-phases.html
```

Najpierw aktualizujesz pliki kanoniczne (`docs/vision.md`, `docs/roadmap.md`,
`docs/open-questions.md`, `docs/intents.md`, `docs/actions.md`), potem
renderujesz tablicę.

## Utrzymanie narzędzi (OPS-03)

Aktualizacja skilla Archify i `agent-toolkit` wymaga zgody właściciela (W-4 w roadmapie); bez niej
nie aktualizujemy. Przed zmianą: `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest`,
w `ui/`: `npx biome ci . && npm run typecheck && npm test && npm run e2e`.

## Proces zmian (agent-toolkit)

Każda znacząca zmiana: kontekst w `.agent/context/changes/<change-id>/`
(frame → plan → plan-review → testy według `docs/testing-strategy.md` →
implementation-review → commit). Szczegóły w `AGENTS.md`.

## Dokumentacja

MkDocs + Material (grupa `dev`, instaluje je zwykłe `uv sync`). Diagramy HTML z
`docs/architecture/` i raporty HTML są kopiowane do `site/` jako pliki statyczne.

```bash
uv run mkdocs serve -a 127.0.0.1:8090   # podgląd lokalny (8000 zajmuje bot-core)
uv run mkdocs build --strict            # jak w CI: ostrzeżenia = błąd; wynik w site/ (git-ignorowany)
```

Referencja kodu (`docs/reference.md`) powstaje z docstringów przez mkdocstrings.
