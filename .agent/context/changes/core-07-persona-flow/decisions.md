# Decyzje — core-07-persona-flow

| ID | Decyzja | Rationale |
|---|---|---|
| C-01 | Katalog person w `bot_core/persona/` (fixture JSON = seed MB-01), nie nowe API mock-banku | Dane bankowe tylko przez `/v1/tools/*` (D-71); lista UI to metadane wyboru; unika zależności mock-banku przy `GET /v1/personas` |
| C-02 | Moduły `persona/` i `bank_client/` osobno od `classifier.py` / `turns.py` / routera tur | Równoległa praca innego agenta; minimalny styku: `conversations` create + `main` wiring |
| C-03 | `httpx` jako zależność runtime `bot-core` | Async HTTP do mock-banku; już w workspace; TestClient i tak używa httpx |
| C-04 | `HttpBankClient` + `FakeBankClient`; start bez URL → Fake (jak knowledge) | Lokalny smoke bez mock-banku; testy jednostkowe bez sieci |
| C-05 | `BOT_CORE_MOCK_BANK_TOKEN` (prefix Settings) + dokumentacja, że = `MOCK_BANK_TOKEN` | Spójność z `BOT_CORE_*`; mock-bank czyta własny prefix |
| C-06 | `POST /v1/conversations` zwraca `persona_id` (przypisane, z defaultem) | UI musi wiedzieć, kto jest wybrany bez osobnego stanu |
| C-07 | Maskowanie w `persona/masking.py`: usuwanie kluczy wrażliwych + PAN/IBAN w wartościach string; format karty `*{last4}` | Obrona w głąb (ADR §4); testy R-06 podstawy |
