# Implementation review — round 1: revise

Niezależny agent classifier_review, read-only, zakres od 74bf25e + nowe pliki.
45 ukierunkowanych testów offline pass. Bez odczytu .env i bez płatnych API.

- REV-001 medium: safe_query ATM nie pasuje do minimum 2 keywords fake knowledge;
  brak odpowiedzi z cytatem na standardowe pytanie. Testy stare używają stub.
- REV-002 medium: kolejne uruchomienie eval powtarza gold mimo settled ledger;
  narusza najwyżej jedną próbę na rekord. Odmowa dla niepustego ledger lub resume.
- REV-003 low: docs/api-reference.md nadal opisuje domyślny stub/stary final.

Budget guard pierwszego run: rezerwa przed POST i fail-closed poprawne;
nie zidentyfikowano blokady kosztowej pierwszego eval. Diagram i końcowe
raporty/CI podlegają przeglądowi po uzupełnieniu. Dispositions w review-decisions.md.

## Round 2/3 — approve poprawki REV-001…005
Ten sam niezależny reviewer: potwierdził query/cytat, replay refusal,
aktualne API docs, izolację subprocess i lock obejmujący finalny zapis.
49 ukierunkowanych testów offline passed, diff --check czysty. Bez sieci.
Nie dotykał realnego ledger ani .env. Końcowy raport/diagram/CI jeszcze w toku.
