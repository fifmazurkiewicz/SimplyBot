# Decisions

1. Wprowadzić jeden `HttpRaggerClient` implementujący oba istniejące porty
   (`KnowledgeClient`, `GroupDocumentsClient`), żeby nie zmieniać konsumentów.
2. Zamknąć kody błędów transportu w `RaggerErrorCode`; istniejący wyjątek HTTP API
   pozostaje adapterem kompatybilności, więc zachowanie endpointów się nie zmienia.
3. Zachować stare moduły jako cienkie re-eksporty na czas migracji importów; żaden z
   nich nie wykonuje już ruchu HTTP.
4. Nie dopisywać decyzji do `docs/vision.md`: karta realizuje zaakceptowaną izolację,
   nie zmienia zasad produktu ani kontraktu zewnętrznego.
