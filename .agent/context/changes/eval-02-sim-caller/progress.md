# EVAL-02 — postęp

Specyfikacja i plan: **zaakceptowane przez koordynatora**. Branch `feat/s2-sim-caller`
(z `origin/feat/s1-classifier`). Graft niedostępny (MCP connection closed) — użyto `rg`.

- [x] Pakiet `eval/simulator`: scenariusze, rozmówca LLM, budżet, runner, raport.
- [x] 18 testów offline (fake transport, sieć zablokowana); cała suita 130 + 30 podtestów.
- [x] ruff, ruff format, mypy strict — zielone.
- [ ] Prawdziwy przebieg 5 scenariuszy < 0.30 USD — **zablokowany** (patrz niżej).
- [ ] implementation-review, CI PR.

## Blokada
Wywołanie `uv run python -m eval_simulator` (płatne API w limicie 0.30 USD, klucz z .env)
odrzucił klasyfikator uprawnień sesji; nie obchodzono. Wymaga zgody użytkownika.
