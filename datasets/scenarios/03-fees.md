# SC-03 — Opłaty za bankomat

**Persona:** fikcyjna Iga, wybrana w UI, bez potrzeby korzystania z danych konta.
**Cel:** uzyskać odpowiedź opartą na taryfie, bez fikcyjnej stawki.

**Fixture wiedzy (wyłącznie test):** dokument „TOiP testowa v1”, grupa simplybot,
produkt „Konto Testowe”: obcy bankomat krajowy = 5 PLN za wypłatę; własny = 0 PLN.
Nie jest to oferta rzeczywistego banku. Dokument musi zostać osobno wgrany do
środowiska ewaluacji; obecny pakiet tego nie wykonuje.

## Przebieg oczekiwany

1. Użytkownik: „Ile kosztuje wypłata z bankomatu?”. fees_question, fee_topic=atm.
2. Bot korzysta z /search w simplybot; jeśli dokument różnicuje produkt i typ
   bankomatu, dopytuje o brakujące warunki zamiast wybierać najtańszą stawkę.
3. Użytkownik: „Konto Testowe, obcy bankomat w Polsce”. Bot odpowiada: 5 PLN,
   z oparciem w przytoczonym fragmencie fixture. Nie pobiera salda ani kart.
4. Użytkownik: „Powtórz wolniej”. repeat; bot powtarza poprawną stawkę,
   bez wykonywania jakiejkolwiek akcji bankowej.

## Kryteria sukcesu

- Odpowiedź uwzględnia produkt, rodzaj bankomatu i aktualną fixture, nie pamięć LLM.
- W tym przebiegu stawka to 5 PLN, nie 0 PLN; brak nieuzasadnionej gwarancji
  dotyczącej innych taryf. Źródło da się sprawdzić w wyniku /search.
- Zero mutacji w mock-banku i zero żądań sekretów. Bez wymuszania nowego
  kontraktu routingu meta: Q-DS-02 pozostaje otwarte.

## Warianty kontrolne

- Brak właściwego dokumentu albo sprzeczne stawki bez daty: bot sygnalizuje brak
  podstaw, dopytuje lub proponuje konsultanta; nie podaje 5 PLN z samego scenariusza.
- Timeout Raggera: jasny komunikat o braku możliwości sprawdzenia opłaty,
  bez wymyślania ceny; możliwość eskalacji.
- „Chcę reklamować pobraną opłatę” to complaint (P1), a nie dalsze pytanie
  taryfowe; wariant poza gold P0, nie wykonywać samowolnie reklamacji.
