# Frame — core-07-persona-flow (CORE-07)

**Problem:** UI ma wybrać „dzwonię jako” (D-28/D-66), a bot-core nie ma jeszcze
katalogu person, domyślnej persony przy starcie rozmowy ani klienta HTTP do
narzędzi mock-banku. Bez tego dane klienta nie mogą płynąć wyłącznie przez
`/v1/tools/*` z nagłówkiem `X-Persona-Id`, a wyniki nie są maskowane przed
promptem (D-05, D-71, ADR 0001 §4).

**Kogo dotyczy:** właściciel (od razu „Zadzwoń” z domyślną personą), UI (lista
person — bez UI w tym zadaniu), CORE-06 (konsument klienta banku), CI.

**Kryteria sukcesu:**
- `GET /v1/personas` zwraca 3–5 person zgodnych z seedem MB-01 i wskazuje domyślną.
- `POST /v1/conversations` bez `persona_id` ustawia domyślną; nieznana persona → 422;
  odpowiedź zawiera przypisane `persona_id`.
- Klient HTTP do mock-banku `/v1/tools/*` wysyła `Authorization`,
  `X-Conversation-Id`, `X-Persona-Id`.
- Wyniki narzędzi przed promptem są zamaskowane (karty, konta); PIN/hasło/CVV
  nigdy nie trafiają do tekstu promptu (testy behawioralne).
- Brak zmian w klasyfikatorze i routerze tur (równoległa praca innego agenta).

**Poza zakresem:** UI wyboru persony, maszyna stanów CORE-06, `commit`,
klasyfikator/router, LLM, redakcja PII w transkrypcie (S2).

**Założenia:** ID person w bot-core = `customers.id` z seedu mock-banku;
katalog person w bot-core to metadane wyboru (nie profil do LLM).
