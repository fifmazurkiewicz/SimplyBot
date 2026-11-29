# EVAL-02 — postęp

Specyfikacja i plan: **zaakceptowane przez koordynatora**. Branch `feat/s2-sim-caller`
(z `origin/feat/s1-classifier`). Graft niedostępny (MCP connection closed) — użyto `rg`.

- [x] Pakiet `eval/simulator`: scenariusze, rozmówca LLM, budżet, runner, raport.
- [x] 18 testów offline (fake transport, sieć zablokowana); cała suita 130 + 30 podtestów.
- [x] ruff, ruff format, mypy strict — zielone.
- [x] implementation-review (nie niezależny): `reviews/review-decisions.md`.
- [ ] Prawdziwy przebieg 5 scenariuszy < 0.30 USD — **świadomie odłożony**.

## Decyzja koordynatora
Na tej gałęzi bot nie ma jeszcze routera/flow/odpowiedzi akcji (odpowiada „obsługa nie jest
jeszcze dostępna”), więc płatny przebieg nie ma sensu i **nie został uruchomiony** (0 USD).
Prawdziwy przebieg 5 scenariuszy wykonamy po scaleniu z `feat/s1-answer` (CORE-08, codex):
`uv run python -m eval_simulator --name eval-02-run-1`, limit 0.30 USD. Do tego czasu
EVAL-02 w roadmapie: In progress; PR #7 domknięty jako zakres kodu + testy na fake.
