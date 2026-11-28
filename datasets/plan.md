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
