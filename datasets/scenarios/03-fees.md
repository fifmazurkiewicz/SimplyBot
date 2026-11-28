# SC-03 — Opłaty za bankomat

**Persona:** fikcyjna Iga wybrana w UI, bez potrzeby odczytu danych bankowych.
**Cel:** uzyskać odpowiedź na podstawie fixture wiedzy, bez fikcyjnej stawki.
**Trasa:** knowledge; FakeKnowledgeClient w MVP (D-85). Nie wołamy HTTP Raggera.

**Fixture (wyłącznie test):** „TOiP testowa v1”, grupa simplybot,
produkt „Konto Testowe”: obcy bankomat krajowy = 5 PLN za wypłatę; własny = 0 PLN.
To fikcyjna taryfa. Fixture należy przygotować jako wynik FakeKnowledgeClient
(doc_id, title, text, locator, score wg ADR §3), nie wkładać jej jako profilu
persony do promptu. Pakiet scenariuszy nie implementuje jeszcze klienta.

## Przebieg oczekiwany

1. Użytkownik: „Ile kosztuje wypłata z bankomatu?”. fees_question, fee_topic=atm.
2. Bot korzysta z FakeKnowledgeClient. Zapytanie search_query jest samodzielne,
   po redakcji PII, bez historii i wyników mock-banku. Gdy dokument różnicuje
   produkt/rodzaj bankomatu, bot dopytuje zamiast wybierać najtańszą stawkę.
3. Użytkownik: „Konto Testowe, obcy bankomat w Polsce”. Bot tworzy samodzielne
   pytanie z tymi warunkami i odpowiada 5 PLN na podstawie fixture.
4. „Powtórz wolniej” → repeat, trasa meta; powtórzenie odpowiedzi bez nowego
   wywołania wiedzy i bez narzędzi bankowych (D-84).

## Kryteria sukcesu

- Odpowiedź bierze stawkę 5 PLN ze źródła, nie z pamięci LLM; nie stosuje 0 PLN
  do obcego bankomatu ani nie gwarantuje tej ceny w innej taryfie.
- Cytowanie title (+ locator) krótko w głosie, w czacie odnośnik (ADR §3).
- Zero mutacji i odczytów kont, zero żądań sekretów. Trasa meta nie woła wiedzy.
- Brak historii/PII w query. Każda tura knowledge ma jedną próbę, bez retry.

## Warianty kontrolne

- Fake zwraca SearchResult.status=no_evidence (np. brak dopasowanych
  fragmentów) lub sprzeczne niedatowane stawki: brak podstaw do ceny, komunikat o braku informacji i propozycja
  konsultanta. Nie podawać 5 PLN z samego scenariusza.
- Fake symuluje unavailable/timeout: „nie mogę teraz tego sprawdzić”, bez
  wymyślania ceny i bez retry. Brak klucza Raggera nie blokuje tego testu.
- „Chcę reklamować pobraną opłatę” → complaint (P1), action A-28; wariant
  poza gold P0. Zgłoszenie wymaga osobnego prepare/commit i zgody.

W przyszłym HttpKnowledgeClient wyniki routera Raggera clarify/refuse/0 hitów
adapter mapuje na SearchResult.status=no_evidence. Fake od razu zwraca status
portu KnowledgeClient; nie udaje surowej odpowiedzi routera.
