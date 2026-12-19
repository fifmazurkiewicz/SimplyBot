# Research

- `toipa_eval_harness.py` liczy task success, intent accuracy, timeouty,
  brakujące/zbędne Ragger call, p50/p95 i szacowany koszt.
- Surowy JSON zapisuje `meta` i `runs`, ale nie zapisuje zagregowanych metryk ani gate’u.
- CLI potrafi renderować istniejący JSON bez sieci; to właściwa granica dla CI.
- Obecne CI nie ma jeszcze kroku TOiPA. Zależny branch/PR `feat/sb-ci-eval-smoke`
  nie jest widoczny na GitHubie na początku pracy.
- Pełny live run ma 17 scenariuszy i więcej niż 22 tury; N=2 pełnej macierzy może
  przekroczyć budżet 0,30 USD. Reprezentatywny podzbiór N=2 musi być jawnie opisany.
- Graft niedostępny; użyto dokumentów, skryptu, testów i workflow.
