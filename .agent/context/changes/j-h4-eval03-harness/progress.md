# progress — j-h4-eval03-harness

## Status
Implementacja gotowa; review + CI w toku. Pełne N× = właściciel.

## Zakres
`scripts/toipa_eval_harness.py`, `docs/eval/h4-scenarios.json`, `docs/eval/README.md`,
`datasets/tests/test_toipa_eval_harness.py`, D-107, roadmap EVAL-03/H4.

## Scenariusze ryzyka (test-strategy)
- Bot zgaduje produkt zamiast dopytać (impact wysoki, likelihood wysoki, D-106) — harness
  mierzy kierunek + zbędny Ragger; testy jednostkowe `judge`/`observe`.
- Wyciek poświadczeń: harness czyta admina z env, nie wypisuje; surowy JSON zawiera tylko
  odpowiedzi bota (syntetyczne persony).

## Weryfikacja
- pytest harnessu: 5 zielonych; ruff check/format czyste.
- Smoke plumbing na własnej instancji (port 18765, stub classifier, fake knowledge, 0 USD):
  przebieg 5 scenariuszy/7 tur działa (wyniki „0/5” są oczekiwane dla stuba — nie jakość).
- NIE zweryfikowano: żywy Ragger + LLM (brak dostępu do sekretów/usług; zasada „nie ruszaj”).
