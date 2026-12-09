# Evidence — h2-turn-stability

## Testy

| Check | Wynik |
|-------|-------|
| `pytest` log_redaction + turn failure + answer amount (focused) | PASS (16) |
| `pytest` classifier slow + guardrails | PASS (34) |
| `vitest` finalAnswerText + ConversationsView + DebugView | PASS (22) |
| ruff / mypy (touched bot-core) | PASS |
| biome (touched UI) | PASS |

## Smoke lokalny (własny port 18080, stub+fake)

- Start: `uvicorn bot_core.main:app --port 18080` (worktree; apps :8080 nietknięte).
- Startup: `Uvicorn running on http://127.0.0.1:18080` — bez literalnych `%s://%s:%d`.
- Access log: `127.0.0.1 … "GET /health HTTP/1.1" 200` — bez `TypeError` unpack None.
- Koszt płatny: **0,00 USD** (bez OpenRouter / Ragger live).

## Nie zweryfikowano

- Live smoke F4-REV-02 / kwoty na prawdziwym LLM+Ragger (właściciel / pełny golden).
- Access log na długo działającym procesie z „apps” (stary kod do restartu właściciela).
