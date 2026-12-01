# Review decisions — f3-voice-settings (PR #187)

Przegląd: niezależny agent-recenzent (świeży kontekst), 2026-12-01. Brak ustaleń blokujących.

| ID | Ustalenie | Decyzja | Uzasadnienie / trigger |
|---|---|---|---|
| REV-01 | Użytkownik może ustawić dowolny `voice_id` dostępny dla klucza org (np. sklonowane głosy, droższe głosy) | Open — decyzja właściciela | Do decyzji: allowlista głosów zarządzana przez admina vs akceptacja ryzyka. Wrócić przed udostępnieniem kont spoza zespołu. |
| REV-02 | GET zwracał nieaktualny `profile_id` po usunięciu profilu → load+save = 422 | Fix | GET zwraca `null` dla profilu spoza katalogu; test load+save |
| REV-03 | Nieznany `profile_id` w gateway: 422→404, kod `conversation_unavailable` nieudokumentowany | Fix | Test asercji kodu błędu + opis w `docs/installation.md` |
| REV-04 | Rozmowa bez profilu bierze głos profilu domyślnego zamiast env | Fix (docs) | Zamierzone; opisane w `docs/installation.md` |
| REV-05 | Brak testu: nieznany jawny `profile_id` na `POST /v1/conversations` → 422 | Fix | Dodany test |
