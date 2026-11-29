# Frame — MIG-01: Poetry/requirements → uv workspace, Python 3.12

**Problem:** `pyproject.toml` (Poetry, `^3.10`) i `requirements.txt` pinują różne
wersje tych samych bibliotek (np. langchain `^0.1.16` vs `0.0.350`). Nie da się
odtworzyć środowiska, a układ nie pasuje do D-18 (monorepo `services/*`,
`voice/*`, uv workspace).

**Kogo dotyczy:** właściciela i agentów w trzech worktree'ach (SimplyBot,
simplybot-cursor, SimplyBot-datasets), CI z SH-05.

**Kryteria sukcesu:**
- `uv sync` na czystym klonie tworzy jedno środowisko Python 3.12 z `uv.lock`.
- `services/bot-core` i `services/mock-bank` startują (`/health` → 200).
- `ruff check`, `ruff format --check`, `mypy`, `pytest` przechodzą z roota.
- Legacy nie psuje narzędzi: wyłączony z workspace'u i kontroli jakości.
- Dokumentacja instalacji i rozwoju opisuje uv; brak odwołań do Poetry/pip
  w tych plikach.

**Ograniczenia:** bez Dockera; bez logiki biznesowej (MIG-02, MB-01); bez
`docs/intents.md` i `datasets/`; bez sekretów i `.env*`.
