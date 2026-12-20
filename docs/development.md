# Rozwój SimplyBot

## Struktura repozytorium (uv workspace, D-18)

```text
pyproject.toml           # root workspace'u: grupy dev/docs, ruff, mypy, pytest
uv.lock                  # wspólny lockfile (commitowany; exclude-newer 14 dni)
.github/workflows/ci.yml # Gitleaks + lint, format, typy, testy, build
services/
  bot-core/              # lokalnie :8080 (proxy UI); src/bot_core:
                         #   config.py (BOT_CORE_*), turns.py, llm_classifier.py, answer.py,
                         #   http_knowledge.py, retention.py, debug_trace.py, routers/…
  mock-bank/             # port 8001 — SQLite, prepare/commit
voice/                   # gateway :8002 — audio WS, STT/TTS (docs/voice-gateway.md)
datasets/                # intents/, scenarios/, tests/
docs/                    # vision, ADR, roadmapa, eval/, architecture/, OPS
.agent/context/          # changes/<id>/, archive/
scripts/                 # roadmap kanban, toipa_eval_harness.py (H4/EVAL-03)
ui/                      # React+Vite :5173 — App, DebugView, ConversationsView, VoiceCall; Vitest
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
uv run pytest                             # testy wszystkich serwisów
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
```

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
Przy deployu UI i bot-core muszą być pod tym samym originem (albo bot-core dostaje CORS).

## Eval harness

```bash
# smoke / właściciel: docs/eval/README.md
uv run python scripts/toipa_eval_harness.py --runs 1 --only 1,3,M1 --base http://127.0.0.1:8080
uv run python scripts/toipa_eval_harness.py --stub --runs 1 --only 1,3,M1 --out-dir /tmp/h4-stub
```

## Tablica roadmapy

```bash
uv run python scripts/render_roadmap_kanban.py   # re-render docs/roadmap-kanban.html
uv run python scripts/roadmap_server.py          # http://127.0.0.1:8766/ (komentarze)
# Stan i fazy: http://127.0.0.1:8766/roadmap-phases.html
```

Najpierw aktualizujesz pliki kanoniczne (`docs/vision.md`, `docs/roadmap.md`,
`docs/open-questions.md`, `docs/intents.md`, `docs/actions.md`), potem
renderujesz tablicę.

## Proces zmian (agent-toolkit)

Każda znacząca zmiana: kontekst w `.agent/context/changes/<change-id>/`
(frame → plan → plan-review → testy według `docs/testing-strategy.md` →
implementation-review → commit). Szczegóły w `AGENTS.md`.

## Dokumentacja

```bash
uv sync --group docs                 # zwykłe `uv sync` usuwa potem grupę docs
uv run mkdocs serve -a 127.0.0.1:8010 # 8000 zajmuje bot-core
```
