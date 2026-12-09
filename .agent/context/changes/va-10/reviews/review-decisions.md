# Decyzje po przeglądzie

| Ustalenie | Decyzja i weryfikacja |
|---|---|
| Brak asercji na wyjściu gateway | Fix. Test pełnej tury WS sprawdza sekret, cookie i CSRF każdego żądania HTTP. |
| Brak testu pustej konfiguracji produkcji | Fix. Test używa produkcyjnej aplikacji i bazy z kontem. |
| Nieaktualny opis w voice-gateway.md | Fix. Dokument odsyła do konfiguracji VA-10. |
| Komentarz o sekrecie mock-banku nad niewłaściwym polem | Fix. Komentarz znów dotyczy mock_bank_token. |
