# SimplyBot — wizja, kontekst i wstępna architektura

## Kontekst zadania

SimplyBot to ćwiczenie do nauki narzędzi voicebotowych. Budujemy **bota
telefonicznego dla banku** (po polsku), który rozpoznaje, po co klient dzwoni,
załatwia proste sprawy (np. zastrzeżenie karty), odpowiada na pytania z wiedzy
banku (opłaty, regulaminy) i przekazuje rozmowę konsultantowi, gdy trzeba.

Ten sam bot powstaje **dwa razy**, żeby porównać podejścia:

- **Track A — ElevenLabs Agents:** platforma zapewnia mowę (STT, TTS),
  turn-taking i telefonię. My dostarczamy prompt, narzędzia (webhooki) i
  ewentualnie własny LLM.
- **Track B — Native:** własny pipeline głosowy bez ElevenLabs (framework
  open-source, osobne STT, TTS i telefonia). Pełna kontrola, więcej pracy.

Wynikiem jest raport porównawczy: jakość, latencja, koszt minuty, kontrola,
vendor lock-in i czas budowy.

**Skąd startujemy:** repo SimplyBot zawiera stary prototyp czatu RAG (FastAPI +
langchain 0.0.x + Qdrant + stary SDK ElevenLabs + Streamlit). Przebudowujemy je
na branchu `rebuild/bank-voicebot`. Wiedzę (RAG) przejmuje osobny serwis
**Ragger** (`~/dev/Ragger`). Z obecnego kodu zostaje idea „szukać w wiedzy czy
dopytać” (`summarize_conversation`) i kształt endpointu pod narzędzie
(`/get_more_information`).

**Charakter:** projekt do nauki i pokazówka, nie produkt dla prawdziwego banku.
Dane klientów są fikcyjne (mock core-banking).

## Wstępna architektura

```
                         ┌──────────────── rozmowa telefoniczna / przeglądarka ────────────────┐
                         ▼                                                                     ▼
       Track A: ElevenLabs Agent                                         Track B: Native pipeline
  STT + LLM + TTS + turn-taking + telefonia                 telefonia → VAD → STT → [bot-core] → TTS
  narzędzia = webhooki do bot-core                          barge-in, frazy wypełniające, DTMF
  (wariant A3: bot-core jako custom LLM)                    (framework do decyzji, Q-07)
                         │                                                                     │
                         └──────────────────────────────┬──────────────────────────────────────┘
                                                        ▼
                         bot-core (FastAPI, Python) — mózg bota, wspólny dla obu tracków
                         ├─ rozpoznanie intencji + slot filling
                         ├─ polityka: flow deterministyczny (akcje) vs wiedza (Ragger) vs eskalacja
                         ├─ weryfikacja dzwoniącego (mock OTP), guardrails, redakcja PII
                         ├─ endpointy narzędzi dla EL (webhooki) + /v1/chat/completions (custom LLM)
                         └─ log decyzji i transkryptów do ewaluacji
                              │ tool: search_knowledge                 │ tools: verify_caller, block_card, …
                              ▼                                        ▼
                         Ragger (osobne repo)                     mock-core-banking (FastAPI + SQLite)
                         /search, /answer (SSE), klucz API        fikcyjni klienci, karty, transakcje, OTP
```

### Granice odpowiedzialności

| Komponent | Odpowiada za | Nie odpowiada za |
|---|---|---|
| Warstwa głosu (A lub B) | Mowa ↔ tekst, turn-taking, przerywanie, telefonia, DTMF | Decyzje biznesowe |
| bot-core | Intencje, scenariusze, autoryzacja, polityki, kiedy pytać Raggera | Wyszukiwanie w dokumentach, synteza mowy |
| Ragger | Fragmenty i odpowiedzi z dokumentów z cytatami | Kontekst rozmowy, akcje bankowe |
| mock-core-banking | Dane i akcje na fikcyjnych kontach | Logika dialogu |

### Przykładowe przepływy

**„Zgubiłem kartę”** (flow, bez RAG): intencja `card_lost_stolen` → weryfikacja
(numer klienta + OTP) → wybór karty → potwierdzenie → `block_card` w mock-bank
→ potwierdzenie głosem → propozycja zamówienia nowej karty.

**„Ile kosztuje wypłata z bankomatu za granicą?”** (wiedza): intencja
`fees_question` → bot mówi „chwileczkę, sprawdzam” → `search_knowledge` w
Raggerze z filtrami → krótka odpowiedź bez markdown, kwota w formie do odczytu
→ „czy mogę pomóc w czymś jeszcze?”.

**„Ktoś dzwonił z banku i kazał zainstalować aplikację”**: intencja
`fraud_report` → natychmiastowa eskalacja do konsultanta z podsumowaniem.

### Wymagania niefunkcjonalne (cele)

- Latencja odpowiedzi głosowej: cel < 1 s od końca wypowiedzi do pierwszego
  dźwięku. Wolne narzędzia (RAG) maskują frazy wypełniające.
- Bezpieczeństwo: bot nigdy nie pyta o hasło, PIN, CVV ani pełny numer karty.
  Wrażliwe dane w trackach B przez DTMF.
- Prywatność: transkrypty i logi z redakcją PII, dane klientów wyłącznie fikcyjne.
- Mierzalność: każdy track przechodzi te same scenariusze z symulowanym
  rozmówcą.

## Kluczowe decyzje

Kanoniczny rejestr decyzji. Tablica roadmapy tylko go wyświetla. Statusy:
`Przyjęta` · `Do benchmarku` · `Do potwierdzenia` · `Odrzucona`.

| ID | Obszar | Decyzja | Status | Data | Uzasadnienie / uwagi |
|---|---|---|---|---|---|
| D-01 | Repo | Przebudowujemy istniejące repo SimplyBot (branch `rebuild/bank-voicebot`), bez nowego repo | Przyjęta | 2026-11-28 | Wybór właściciela |
| D-02 | Architektura | bot-core i RAG to osobne serwisy; wiedzę dostarcza Ragger przez API (`/search`, `/answer` ze streamingiem, klucz API) | Przyjęta | 2026-11-28 | Jasny kontrakt, Ragger reużywalny |
| D-03 | Tracki | Dwa tracki na wspólnym bot-core: A — ElevenLabs Agents, B — Native bez ElevenLabs | Przyjęta | 2026-11-28 | Cel edukacyjny: porównanie |
| D-04 | Dialog | Intencje transakcyjne idą deterministycznym flowem; Raggera bot woła tylko przy intencjach wiedzowych | Przyjęta | 2026-11-28 | „RAG tylko wtedy, kiedy musi” |
| D-05 | Bezpieczeństwo | Bot nigdy nie pyta o hasło, PIN, CVV ani pełny numer karty; „zmiana hasła” = link/instrukcja po weryfikacji | Przyjęta | 2026-11-28 | Standard bankowy, ochrona przed vishingiem |
| D-06 | Dane | Mock core-banking z fikcyjnymi klientami, kartami i transakcjami | Przyjęta | 2026-11-28 | Brak prawdziwych danych osobowych |
| D-07 | Standard | agent-toolkit jako proces tworzenia i utrzymania (roadmapa, review, testy wg ryzyka, CI) | Przyjęta | 2026-11-28 | Standard właściciela |
| D-08 | Wynik | Raport porównawczy A vs B na tych samych scenariuszach | Przyjęta | 2026-11-28 | Cel ćwiczenia |
| D-09 | Zakres | Który track najpierw i co jest MVP? → Oba tracki równolegle: MVP obejmuje A i B na tych samych intencjach. Dłużej, ale porównanie od razu. | Przyjęta | 2026-11-28 | Odpowiedź na Q-01 |
| D-10 | Dialog | Zakres intencji w MVP → Wszystkie P0, ok. 15: 9 flow, 3 wiedzowe i meta-rozmowa (powitanie, powtórz, konsultant, out-of-scope). | Przyjęta | 2026-11-28 | Odpowiedź na Q-02 |
| D-11 | NLU | Jak rozpoznajemy intencję? → Własna odpowiedź: basal lokalnie jako sprawdzenie. + klasyfikator llm ze structured output i router | Przyjęta | 2026-11-28 | Odpowiedź na Q-03 |
| D-12 | Architektura | Czym orkiestrujemy dialog? → Własna maszyna stanów w bot-core: flow per intencja jako dane (kroki, sloty, potwierdzenia), LLM do rozumienia wypowiedzi i generowania zdań. | Przyjęta | 2026-11-28 | Odpowiedź na Q-04; B |
