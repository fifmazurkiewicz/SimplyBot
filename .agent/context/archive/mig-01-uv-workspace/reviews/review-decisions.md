# Review decisions — MIG-01 (runda 1, 2026-11-29)

Źródło: [implementation-review.md](implementation-review.md). Decyzje są
propozycjami recenzenta; ostateczną dyspozycję wybiera autor/właściciel.
Tablica Kanban pominięta na życzenie zlecającego.

## REV-001 — merge `feat/intent-datasets` łamie ruff z roota

- Finding: `implementation-review.md#średnie` (M-1)
- Severity: medium
- Impact: operations / plan fidelity (kryterium „ruff przechodzi z roota”, CI SH-05)
- Decision: Fix differently
- Owner: właściciel projektu (koordynacja z worktree `SimplyBot-datasets`)
- Rationale: `datasets/` należy do worktree `feat/intent-datasets`; nie edytuję go i nie osłabiam ruff. Lista błędów przekazana właścicielowi dla codexa: poprawić przed merge'em (autofix, uzasadnione noqa dla S506), decyzja o uruchamianiu walidatora i zależności PyYAML przy SH-05
  zaraz po merge'u; walidator datasets nie jest uruchamiany przez `pytest`.
- Status: in progress
- Follow-up: właściciel/codex przed merge'em feat/intent-datasets; SH-05
  albo `per-file-ignores` dla `datasets/**`; decyzja, jak SH-05 uruchamia
  `check_validator.py`; po merge'u `uv run ruff check . && uv run ruff format --check .`.
- Evidence: raport w czacie 2026-11-29

## REV-002 — glob `voice/*` wymaga `pyproject.toml` w każdym katalogu

- Finding: `implementation-review.md#średnie` (M-2)
- Severity: medium
- Impact: operations (każde `uv run`/`uv sync` pada)
- Decision: Fix now
- Owner: właściciel projektu
- Rationale: `exclude = ["voice/elevenlabs"]` w workspace + notka w development.md
  workspace; `voice/elevenlabs` (EB-02) to według ADR §6/D-18 konfiguracja,
  nie pakiet Pythona.
- Status: verified
- Follow-up: —
  albo `exclude = ["voice/elevenlabs"]`; zdanie w `docs/development.md`.
- Evidence: uv lock z pustym voice/elevenlabs przechodzi

## REV-003 — README: przykład workflow i komendy docs

- Finding: `implementation-review.md#niskie` (L-1)
- Severity: low
- Impact: security (deploy z PR w przykładzie) / dokumentacja
- Decision: Fix now
- Owner: autor MIG-01
- Rationale: usunięty przykład gh-deploy (wraca w MIG-08), `uv run mkdocs build`, mkdocs na 8010, Python 3.12, notka o grupie docs
  `permissions`/`fetch-depth: 0`; `mkdocs build` bez `uv run`; port 8000 koliduje
  z bot-core; „Python 3.10+”; `uv sync` usuwa grupę docs.
- Status: verified
- Follow-up: —
  `uv run --group docs mkdocs serve -a 127.0.0.1:8003`; wymagania oznaczyć jako legacy.
- Evidence: README.md, docs/development.md, docs/installation.md

## REV-004 — świeże wersje i brak dolnych granic zależności

- Finding: `implementation-review.md#niskie` (L-2)
- Severity: low
- Impact: security (łańcuch dostaw) / correctness przy upgrade
- Decision: Fix now
- Owner: autor MIG-01
- Rationale: `exclude-newer = "14 days"` + dolne granice zależności
  z 2026-11-28); specyfikatory bez dolnych granic.
- Status: verified
- Follow-up: —
  dolne granice dla bezpośrednich zależności. Alternatywnie Skip z akceptacją
  właściciela i wyzwalaczem (np. SH-05 / pierwszy deploy).
- Evidence: uv lock: uvicorn 0.55.0→0.54.0, ruff 0.17.6→0.17.5 i in.; lock --check ok

## REV-005 — indeks Git niegotowy do commita

- Finding: `implementation-review.md#niskie` (L-3)
- Severity: low
- Impact: correctness (commit bez root `pyproject.toml` i `uv.lock`)
- Decision: Fix now
- Owner: autor MIG-01
- Rationale: commit po ścieżkach, SH-03/04 osobnymi commitami (f08f95e, 73620f2)
  docs/scripts niezastage'owane; pliki SH-03/04 w tym samym drzewie.
- Status: verified
- Follow-up: —
  po commicie `git show --stat HEAD` + `uv lock --check`; SH-03/04 osobno.
- Evidence: git log

## REV-006 — `site/` poza `.gitignore`

- Finding: `implementation-review.md#niskie` (L-4)
- Severity: low
- Impact: operations (artefakt buildu w commicie)
- Decision: Fix now
- Owner: autor MIG-01
- Rationale: `site/` w .gitignore
- Status: verified
- Follow-up: —
- Evidence: .gitignore
