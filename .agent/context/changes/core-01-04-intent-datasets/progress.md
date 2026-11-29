# Postęp — core-01-04-intent-datasets

Kanoniczny zapis statusu. Plan/evidence/reviews przeniesione z datasets/.

## Punkt integracji — 2026-11-29

- Start: `feat/intent-datasets`, `9bbb0f8`, czysty worktree.
- Fetch origin wykonany. Commity datasetów są już w bazie (merge `ff5aa64`).
  Rebase bez konfliktów: najpierw `a18cefd`, następnie aktualny remote-tracking
  `origin/rebuild/bank-voicebot` = `4259a91e9217192a81661158d0dbeb93c1a94cf9`.
  Branch zawiera tę bazę; brak zmian implementacji wymagających ponownego merge.
- Chronione dokumenty, services/, ui/ i s0-02-ui-chat: bez własnych edycji.
  Nowe pliki z tych obszarów pochodzą wyłącznie z historii bazy.
- Końcowe checki na `4259a91`: walidator 150/15/0, pytest 40 PASS,
  ruff check PASS, format --check PASS (87 plików), mypy PASS (19 plików),
  uv build --all-packages PASS (oba pakiety, sdist i wheel).
  Jedno ostrzeżenie deprecacji Starlette/httpx; brak błędów testów.
- Graft check: Permission denied również poza sandboxem; focused rg i dokumentacja.
- W tej sesji nie zamykamy Q-DS-01/03–08 ani nie zmieniamy rekomendacji,
  etykiet lub 8 policy_pending. Uwaga dla koordynatora: pobrana baza już zawiera
  odpowiedzi właściciela Q-41–Q-47 (D-86–D-92); historyczna lista poniżej
  opisuje stan pakietu datasetów, a nie aktualny status chronionego rejestru.
  Dostosowanie datasetu do tych odpowiedzi pozostaje poza tą sesją.
- Review integracji: drugi przegląd w tej samej sesji, bez niezależnego agenta;
  brak konfliktów i zmian kodu, własny diff ograniczony do zapisu statusu.
  Historyczne niezależne approve pozostaje w reviews/. Brak nowych findingów.
- Publikacja: remote branch i PR nie istniały przy sprawdzeniu. Przygotowany
  zwykły push `git push -u origin feat/intent-datasets`, bez force i bez merge.
  PR nie jest wymagany przez opisany proces repo; przekazanie przez push.
  Push zakończony powodzeniem: `ee149b1`, hash potwierdzony przez ls-remote.
  `gh run list --branch feat/intent-datasets` zwrócił []; workflow nie uruchamia
  CI na push do feature branch (tylko main/rebuild i PR). Niniejszy zapis
  potwierdzenia jest kolejnym commitem publikowanym zwykłym push.
  Koordynator: dataset już jest w rebuild; porównać branch z aktualną bazą,
  przejrzeć wyłącznie aktualizację kontekstu i ewentualnie włączyć ją standardowym
  PR/merge. Ta sesja nie wykonuje merge ani nie uruchamia następnych CORE/MB.

## Historyczne wykonanie pakietu

| Krok | Status | Dowód |
|---|---|---|
| Rebase na rebuild/bank-voicebot | Done | 89dd656; dataset po rebase 362b37d |
| Plan i walidacja planu | Done | plan.md; reviews/plan-review.md |
| Routing/persona/scenariusze | Done | ADR 0001, D-28/79/80/84/85 |
| Kontekst lifecycle | Done | ten katalog zastępuje datasets/{plan,progress,evidence,reviews} |
| Root dev/test/lint | Done | 11 pytest PASS, ruff/format/mypy PASS, 150/15/0 |
| Niezależny review | Done | approve po poprawkach REV-004/005 |
| Commit | Done | commit zawierający ten zapis w historii feat/intent-datasets; bez push/merge |

Graft check ponowiony po eskalacji: Permission denied, runtime niedostępny.
Użyto focused rg i dokumentacji. Bez instalacji ani deep build.
Poprzedni pakiet miał 150 rekordów, 8 testów CLI PASS i approve po poprawkach;
historia wyników i review zachowana w evidence.md i reviews/.

Pozostałe pytania: Q-DS-01/03/04/05/06/07/08 z rekomendacjami w docs/intents.md;
Q-DS-02 zamknięte D-84 i usunięte z otwartej listy. Etykiety korpusu bez zmian,
8 policy_pending pozostaje poza końcowym accuracy do akceptacji Q-DS-07.
Chronione vision/roadmap/open-questions/services bez zmian. Oceny ryzyk w nowej
strategii są szkicem; nie obniżono test depth. Brak rozmów z botem/realnym Raggerem.
