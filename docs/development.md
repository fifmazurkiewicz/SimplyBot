# Rozwój SimplyBot

## Struktura repozytorium (uv workspace, D-18)

```text
pyproject.toml           # root workspace'u: grupy dev/docs, ruff, mypy, pytest
uv.lock                  # wspólny lockfile (commitowany; exclude-newer 14 dni)
.github/workflows/ci.yml # Gitleaks + lint, format, typy, testy, build
services/
  bot-core/              # port 8000 — src/bot_core:
                         #   config.py (BOT_CORE_*), routers/conversations.py (kontrakt tury SSE),
                         #   turns.py (przebieg tury + timeouty), classifier.py (stub),
                         #   knowledge.py (KnowledgeClient + FakeKnowledgeClient), fixtures/,
                         #   responder.py (szablony), conversations.py (magazyn w pamięci), cli.py
  mock-bank/             # port 8001 — na razie /health (MB-01 w S1)
voice/                   # w workspace: gateway (S3); voice/elevenlabs (Track B) wykluczony
datasets/                # intents/ (zbiór testowy CORE-04 + walidator), scenarios/ (EVAL-01), tests/
docs/                    # vision, ADR, roadmapa, intencje, akcje, strategia testów, diagramy
.agent/context/          # changes/<id>/ (aktywne zmiany), archive/ (zamknięte)
legacy/simplybot/        # stary prototyp, poza workspace'em, do usunięcia (MIG-03)
scripts/                 # tablica roadmapy (tylko biblioteka standardowa)
```

Nowy pakiet w `services/` lub `voice/` z własnym `pyproject.toml` (backend
`uv_build`, układ `src/`) automatycznie trafia do workspace'u; dodaj go też do
`dependencies` i `[tool.uv.sources]` w root `pyproject.toml`.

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

## Tablica roadmapy

```bash
uv run python scripts/render_roadmap_kanban.py   # re-render docs/roadmap-kanban.html
uv run python scripts/roadmap_server.py          # http://127.0.0.1:8766/ (komentarze)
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
