> Historyczny review pierwszego pakietu przed rebase. Aktualizacja ADR/root: implementation-review-alignment.md.

# Implementation review — approve po poprawkach

Reviewer: niezależny agent review_datasets, read-only; autor wdrożył poprawki.
Baza: 3191affa89690a358c578e30f69c1a76ae8e8dea (merge-base z main).
Zakres: docs/intents.md i wszystkie pliki datasets/. Review początkowy: revise;
ponowny review: approve, oba findingi usunięte, brak nowych usterek.

## Ustalenia

- REV-001 (medium): tagi ASR w INT-004/005/006 były przesunięte; poprawiono
  na colloquial/asr_joined/asr_truncated, reviewer potwierdził.
- REV-002 (medium): „Zablokuj kartę” miało twardą etykietę unclear mimo Q-DS-04.
  Zastąpiono rekord nieczytelną wypowiedzią, wycofano narzuconą etykietę w opisie.
- REV-003 (low, dodatkowe zalecenie): robocze out_of_scope dla wyłudzeń powinno
  być maszynowo odróżnialne. Dodano policy_pending do 8 rekordów i wyłączenie
  z końcowego accuracy w README, potwierdzone w rereview.

Kanoniczne dyspozycje: [review-decisions.md](review-decisions.md), wszystkie
Fix now / verified. Bez wyjątków Skip. Pochodny widok statusów:
[review-decisions-kanban.html](review-decisions-kanban.html), prosta tabela
zamiast diagramu dla trzech ustaleń zgodnie z regułą diagram-design „don't draw”
gdy tabela przekazuje tę samą informację. Bez zmiany tokenów projektu.

## Pokrycie i dowody

15 P0, po 5 przykładów dokumentacyjnych; 150 rekordów, 15 × 10; 5 scenariuszy
z happy path, błędami, zgodą i granicą person. Plan pokrywa zlecony zakres.
D-15/28 zastępują historyczne Auth, D-58/62 definiują routing, D-71 maskowanie.
Nie narzucono polityki multi-intent ani etykiety nieokreślonej blokady.
Walidator: 150 rekordów / 15 intencji / 0 błędów; 8 testów CLI PASS, również
potwierdzone niezależnie na python3 + PyYAML 6.0.3. git diff --check PASS.
Szczegóły i tabela regresji: [../evidence.md](../evidence.md).

## Bezpieczeństwo i ograniczenia

Dane syntetyczne; brak rzeczywistych PIN/hasła/CVV, pełnych numerów kart,
profili person w promptach i narzędzi na cudzych obiektach. Dataset nie wykonuje
akcji. Bezpieczny parser odrzuca niebezpieczne tagi i duplikaty kluczy YAML.
Brak zmian aplikacji, services, pyproject, roadmapy lub vision. Brak merge/push.
Scenariuszy nie wykonano z botem, modeli nie oceniano. Osiem policy_pending
wymaga decyzji właściciela; Graft niedostępny, szczegóły w progress.md.
To ograniczenia zakresu i kontraktu, nie zaliczone testy runtime.
