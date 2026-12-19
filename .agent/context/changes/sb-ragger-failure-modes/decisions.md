# Decisions

1. Rozróżnić tylko klasy wymagane kartą; inne błędy kontraktu pozostają
   `provider_response`, a błędy wejścia `invalid_request`.
2. Nie ujawniać kodu technicznego klientowi; kod jest wyłącznie w Debug.
3. Zapisać timeout zewnętrznego limitu do Debug przed zwróceniem odpowiedzi.
4. Brak nowej decyzji w `docs/vision.md`: D-115 już ustanawia uczciwy komunikat i kod timeout.
