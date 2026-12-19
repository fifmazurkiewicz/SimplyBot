# Decisions

1. **TOiPA #5 → `answer`.** D-114 kieruje pytania bankowe do całej wiedzy Raggera,
   nie wyłącznie do jednego pliku TOiPA. Cytowana odpowiedź z dokumentu oprocentowania
   jest poprawna; oczekiwanie `abstain` było nieaktualne.
2. **TOiPA #7 dopytuje przed search.** `currency_conversion` zależy od produktu tak
   jak `outside_eea`, więc bot nie potrzebuje Raggera, by podjąć decyzję o dopytaniu.
3. **#8, M2, M4 = Ragger/retrieval boundary.** Bot poprawnie klasyfikuje, zachowuje
   produkt i wywołuje Raggera. Atrapy z właściwymi hitami przechodzą. Bez zmiany
   kontraktu/rankingu Raggera nie hardcodujemy stawki ani nie generujemy odpowiedzi bez dowodu.
4. **Zakres wyłączony:** M6/BLIK i praca nad przelewem zagranicznym pozostają u Claude’a.
5. Nie wykonujemy drugiego płatnego runu; wykorzystano 0,161 USD szacunku z limitu 0,30 USD.
