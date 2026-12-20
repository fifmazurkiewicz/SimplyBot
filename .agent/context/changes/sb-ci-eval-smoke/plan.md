# Plan — SB-ci-eval-smoke

**Karta:** SB-ci-eval-smoke · F1 · P1 · decyzja właściciela accepted 2026-12-19

## Cel

Spadek jakości widać od razu, bez płatnych przebiegów. CI uruchamia harness EVAL-03 na atrapach: bez żywego Raggera i bez modelu.

## Acceptance

1. `scripts/toipa_eval_harness.py --stub` działa bez `ADMIN_*`, bez Raggera i bez OpenRouter.
2. Job Python w CI ma krok harnessu stub obok EVAL-02 SC-03.
3. Test CLI: stub kończy się raportem; bez `--stub` i bez poświadczeń exit 2.
4. ruff, mypy, pytest zielone.

## Ryzyka

| Scenariusz | Wpływ | Prawd. | Głębokość |
|---|---|---|---|
| CI woła żywy Ragger albo model | wysoki | średnie | CLI stub + test bez kluczy |
| Harness psuje się i CI tego nie widzi | średni | średnie | krok CI + test raportu |
