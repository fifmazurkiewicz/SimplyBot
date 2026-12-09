# VA-10 · In progress

ADR 0001 §2 i D-94. Gateway przekazuje sekret serwisowy i sesję. Bot-core sprawdza sekret przy odczycie efektywnych ustawień, zakładaniu rozmowy voice oraz operacjach na zapisanym kanale voice. W produkcji brak konfiguracji zamyka ścieżkę głosu. Lokalny tryb tylko z sesją pozostaje dostępny.

Ryzyko wg docs/testing-strategy.md: użycie głosu z pominięciem autoryzacji lub z przeglądarki (wpływ wysoki, prawdopodobieństwo średnie). Regresja czatu lub lokalnego demo (średni/średnie). Weryfikacja HTTP z sesją, CSRF, odmowami i kontrolą kanału. Smoke ElevenLabs po osobnym sygnale.

Implementacja i przegląd zakończone. Test przed implementacją wykazał HTTP 200 zamiast 403. Po zmianach 54 testy PASS (gateway, autoryzacja VA-10, zapis nagrania). Mypy PASS. Koszt 0 USD. Roadmapa pozostaje In progress do smoke live. Komunikaty per warstwa dotyczą VoiceCall.tsx oraz app.py objętych #211.
