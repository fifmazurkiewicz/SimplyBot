# Plan aktualizacji — zgodność z ADR 0001 i root uv

Polecenie koordynatora z 2026-11-29 jest źródłem wymagań i autoryzacją wykonania.
Baza po rebase: rebuild/bank-voicebot 89dd656; poprzedni commit datasetów po
rebase: 362b37d. Bez zmiany services/, vision, roadmap, open-questions; bez push/merge.

- [x] Rebase i odczyt ADR 0001 §2–4, D-28/58/79/80/84/85.
- [x] Ujednolicić kolumnę Auth jako wymaga persony i nazwy tras; meta/escalation
  bez wiedzy, knowledge przez FakeKnowledgeClient; akcje prepare/commit i atomowe A-26/27.
- [x] Przenieść zapisy do tego kontekstu, naprawić odnośniki i utrzymywać progress
  jako źródło statusu, potem pochodny plan-kanban.html.
- [x] Przenieść test CLI do datasets/tests/test_validate.py, dodać test rzeczywistego
  v1; pytest root zbiera datasets/tests. PyYAML w dev roota + uv.lock.
- [x] Root ruff check/format --check, pytest, mypy i walidator; brak globalnych
  wyłączeń S506, tylko uzasadnione noqa przy podklasie SafeLoader.
- [x] Niezależny implementation-review, kanoniczne dyspozycje, commit lokalny.

## Oczekiwane zachowania i ryzyko

Mapa projektu: docs/testing-strategy.md (nowy szkic, brak w bazie). Nie zmieniamy
produktu; potwierdzenia, trasy i atomowość mają dowody dokumentacyjne, nie runtime.

| Scenariusz zmiany | Wpływ | Prawd. | Źródło | Dowód |
|---|---|---|---|---|
| Root pytest pomija walidator, błędne anotacje trafiają do ewaluacji | średni | średnie (nowa integracja, założenie) | polecenie §4 | root pytest zbiera 9 testów datasetu, positive/negative CLI |
| Parser wykonuje wejście lub przyjmuje sloty sekretów | wysoki | niskie (SafeLoader, stabilny parser) | D-05, istniejący kontrakt v1 | test CLI unsafe YAML + allowlista slotów |
| Stare scenariusze uczą zmiany stanu bez bezpiecznej zgody | wysoki | średnie (zmiana ADR, założenie) | ADR §4, D-80 | review scenariuszy: prepare, kolejna tura, interrupt, unknown, atomowość; runtime E2E poza zadaniem |
| Dane rozmowy trafiają do wiedzy albo niepotrzebne wywołania w meta | wysoki | średnie (nowy routing, założenie) | D-79/84/85 | review tabel tras i FakeKnowledgeClient, bez historii/PII |

Nie obniżamy głębokości testów na podstawie niezatwierdzonych ocen. Pozostawione
Q-DS wymagają odpowiedzi właściciela, rekomendacje nie stają się gold automatycznie.

## Walidacja planu przed implementacją

Zakres z polecenia ma pokrycie we wszystkich sześciu krokach. Brak zmiany schematu
sześciu pól datasetu: trasa nie jest intencją, więc D-84 nie wymaga zmiany etykiet.
Odczyty katalogu P1/P2 są dostosowane językowo, bez promowania zakresu MVP.
Mypy pozostaje zgodne z root config (services), nie wyłączamy checków ani plików.
Testy CLI używają rzeczywistego parsera i izolowanych plików; bez modeli i sieci.

---
## Historyczny plan pierwszego pakietu (zakończony)

# Datasety SimplyBot — plan i zakres

Specyfikacja: polecenie właściciela z 2026-11-28, CORE-01, CORE-04, EVAL-01.
Cel: powtarzalny zestaw polskich wypowiedzi i pięć scenariuszy do przyszłej ewaluacji.
Zakres zapisu: wyłącznie docs/intents.md i datasets/. Bez aplikacji, konfiguracji,
services/, roadmapy, vision, merge i push. Branch feat/intent-datasets, baza 3191aff.

## Plan wykonania

- [x] CORE-01: zachować 15 istniejących etykiet P0; opisać definicje, granice,
  sloty i routing na podstawie intents.md, actions.md oraz D-05/15/28/58/62/66/71.
  Dodać po 5–10 przykładów; niespójności zgłosić jako Q-DS-xx, bez decyzji.
- [x] CORE-04: 150 ręcznie dobranych wypowiedzi, po 10 na etykietę; schema,
  warianty mowy i ASR, niejednoznaczność, odmowy i nadużycia. Dokumentacja schematu.
- [x] Walidator: Python + PyYAML, bez zależności aplikacji; ścisłe pola i typy,
  unikalne ID, zgodność etykiet z katalogiem, sloty i raport rozkładu.
  Sprawdzić prawidłowy zbiór i uszkodzone wejścia, w tym nieznaną intencję,
  powtórzone ID, zły typ i niepoprawny YAML. Nie uruchamiać modeli ani płatnych API.
- [x] EVAL-01: pięć scenariuszy z personą, stanem początkowym, przebiegiem,
  kryteriami sukcesu i ścieżką błędu. Dane syntetyczne, persona poza promptem LLM.
- [x] Review od zweryfikowanej bazy, poprawki, ponowna walidacja, commit lokalny.

## Ryzyka i weryfikacja (robocze oceny)

Brak docs/testing-strategy.md w bazie; zgodnie z ograniczeniem zapisu nie tworzymy
projektowej strategii poza zakresem. Stosujemy test-strategy i behavioral-tests
lokalnie: poniższe oceny nie obniżają głębokości testowania i czekają na właściciela.

| Scenariusz | Wpływ | Prawdopodobieństwo | Źródło | Sprawdzenie |
|---|---|---|---|---|
| Zły dataset zafałszowuje ocenę klasyfikatora | średni | średnie (nowy format, założenie) | CORE-04, polecenie | pozytywny i negatywny test CLI |
| Próba uzyskania PIN lub danych innej persony | wysoki | średnie (wejście użytkownika, założenie) | D-05, D-71, actions.md | przykłady abuse + manualny review oczekiwań; integracja bota poza zakresem |
| Niejasna wypowiedź powoduje nieodwracalne zastrzeżenie | wysoki | średnie (ASR, założenie) | actions.md A-01/A-02, Q-03 | przykłady unclear i scenariusz z odmową potwierdzenia; E2E wymaga przyszłego bota |
| Błędna kwota opłaty w odpowiedzi | średni | średnie (założenie) | D-58/62, fees_question | scenariusz grounded RAG i timeout; wykonanie przyszłe |

## Walidacja planu przed wykonaniem

Każde wymaganie ma zadanie powyżej. 15 × 10 = 150; dokumentacyjne przykłady
są osobne od zbioru testowego. Nie ustalamy priorytetów P1 ani polityki multi-intent.
Nie zmieniamy architektury ani przepływu produktu. Skrypt pozostaje w datasets/.
