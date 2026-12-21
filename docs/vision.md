# SimplyBot — wizja, kontekst i wstępna architektura

## Kontekst zadania

SimplyBot to ćwiczenie do nauki narzędzi voicebotowych. Budujemy **bota
telefonicznego dla banku** (po polsku), który rozpoznaje, po co klient dzwoni,
załatwia proste sprawy (np. zastrzeżenie karty), odpowiada na pytania z wiedzy
banku (opłaty, regulaminy) i przekazuje rozmowę konsultantowi, gdy trzeba.

Architektura: **własny stos** — bot-core (intencje, flowy, polityki) + Ragger
(wiedza) + mock-bank + benchmarki; ElevenLabs wyłącznie jako STT/TTS, rozmowa
przez przycisk „Zadzwoń” w przeglądarce (D-23, D-24).

**Skąd startujemy:** stary prototyp czatu RAG (FastAPI + langchain 0.0.x +
Qdrant + stary SDK ElevenLabs + Streamlit) został usunięty w MIG-03 (ostatni
commit z drzewem: `50bea29`; zob. `docs/development.md`). Przebudowa idzie na
branchu `rebuild/bank-voicebot`. Wiedzę (RAG) przejmuje osobny serwis
**Ragger** (`~/dev/Ragger`). Z prototypu zachowaliśmy ideę „szukać w wiedzy czy
dopytać” i kształt endpointu pod narzędzie wiedzy.

**Charakter:** projekt do nauki i pokazówka, nie produkt dla prawdziwego banku.
Dane klientów są fikcyjne (mock core-banking).

## Wstępna architektura

Obowiązujące granice, kontrakty i budżet latencji:
[ADR 0001](adr/0001-granice-kontrakty-latencja.md). Diagramy:
`docs/architecture/overview.html`, `voice.html`.

```
                      przeglądarka: UI SimplyBot (czat + „Zadzwoń”)
                                        │
                      voice gateway (WS audio) + ElevenLabs STT/TTS
                      turn-taking, barge-in, frazy wypełniające
                                        │ tekst tury
                                        ▼
   bot-core (FastAPI) — intencje, flowy, polityki, PII, eskalacja
        │ /search (grupa „simplybot”)            │ /v1/tools/* (prepare/commit)
        ▼                                        ▼
   Ragger (osobne repo)                     mock-bank (FastAPI + SQLite)
   fragmenty z cytatami                     persony, karty, konta, audit_log
```

### Granice odpowiedzialności

| Komponent | Odpowiada za | Nie odpowiada za |
|---|---|---|
| Warstwa głosu (voice gateway) | Mowa ↔ tekst, turn-taking, przerywanie, frazy wypełniające | Decyzje biznesowe |
| bot-core | Intencje, scenariusze, potwierdzenia akcji, polityki, kiedy pytać Raggera | Wyszukiwanie w dokumentach, synteza mowy |
| Ragger | Fragmenty z dokumentów z cytatami (`/search`) | Kontekst rozmowy, akcje bankowe |
| mock-core-banking | Dane i akcje na fikcyjnych kontach | Logika dialogu |

### Przykładowe przepływy

**„Zgubiłem kartę”** (flow, bez RAG): intencja `card_lost_stolen` → karty
persony wybranej w „dzwonię jako” (bez weryfikacji, D-15/D-28) → wybór karty →
potwierdzenie → `block_card` w mock-bank
→ potwierdzenie głosem → propozycja zamówienia nowej karty.

**„Ile kosztuje wypłata z bankomatu za granicą?”** (wiedza): intencja
`fees_question` → bot mówi „chwileczkę, sprawdzam” → `/search` w
Raggerze (grupa „simplybot”, D-62) → krótka odpowiedź bez markdown, kwota w formie do odczytu
→ „czy mogę pomóc w czymś jeszcze?”.

**„Ktoś dzwonił z banku i kazał zainstalować aplikację”**: intencja
`fraud_report` → natychmiastowa eskalacja do konsultanta z podsumowaniem.

### Wymagania niefunkcjonalne (cele)

- Latencja odpowiedzi głosowej: bez celu w MVP, mierzona per etap i
  porównywana w raporcie (D-35); twarde timeouty w ADR 0001 §5. Wolne kroki
  (RAG) maskują frazy wypełniające.
- Bezpieczeństwo: bot nigdy nie pyta o hasło, PIN, CVV ani pełny numer karty
  (D-05). Rozmowy tylko w przeglądarce, bez telefonii i DTMF (D-14).
- Prywatność: transkrypty i logi z redakcją PII, dane klientów wyłącznie fikcyjne.
- Mierzalność: bot przechodzi scenariusze z symulowanym
  rozmówcą.

## Kluczowe decyzje

Kanoniczny rejestr decyzji. Tablica roadmapy tylko go wyświetla. Statusy:
`Przyjęta` (z ewentualnym dopiskiem w nawiasie) · `Doprecyzowana przez D-xx` ·
`Zastąpiona przez D-xx` · `Do benchmarku` · `Do potwierdzenia` · `Odrzucona`.

| ID | Obszar | Decyzja | Status | Data | Uzasadnienie / uwagi |
|---|---|---|---|---|---|
| D-01 | Repo | Przebudowujemy istniejące repo SimplyBot (branch `rebuild/bank-voicebot`), bez nowego repo | Przyjęta | 2026-11-28 | Wybór właściciela |
| D-02 | Architektura | bot-core i RAG to osobne serwisy; wiedzę dostarcza Ragger przez API (`/search`, `/answer` ze streamingiem, klucz API) | Przyjęta (bot używa tylko `/search`, D-39) | 2026-11-28 | Jasny kontrakt, Ragger reużywalny |
| D-04 | Dialog | Intencje transakcyjne idą deterministycznym flowem; Raggera bot woła tylko przy intencjach wiedzowych | Doprecyzowana przez D-58 i D-84 | 2026-11-28 | „RAG tylko wtedy, kiedy musi” |
| D-05 | Bezpieczeństwo | Bot nigdy nie pyta o hasło, PIN, CVV ani pełny numer karty; „zmiana hasła” = link/instrukcja po weryfikacji | Przyjęta (bez weryfikacji dzwoniącego, D-15/D-28: link na zamaskowany kontakt persony) | 2026-11-28 | Standard bankowy, ochrona przed vishingiem |
| D-06 | Dane | Mock core-banking z fikcyjnymi klientami, kartami i transakcjami | Przyjęta | 2026-11-28 | Brak prawdziwych danych osobowych |
| D-07 | Standard | agent-toolkit jako proces tworzenia i utrzymania (roadmapa, review, testy wg ryzyka, CI) | Przyjęta | 2026-11-28 | Standard właściciela |
| D-08 | Wynik | Raport ewaluacji na wspólnych scenariuszach | Przyjęta | 2026-11-28 | Cel ćwiczenia |
| D-10 | Dialog | Zakres intencji w MVP → Wszystkie P0, ok. 15: 9 flow, 3 wiedzowe i meta-rozmowa (powitanie, powtórz, konsultant, out-of-scope). | Przyjęta | 2026-11-28 | Odpowiedź na Q-02 |
| D-11 | NLU | Jak rozpoznajemy intencję? → Własna odpowiedź: basal lokalnie jako sprawdzenie. + klasyfikator llm ze structured output i router | Przyjęta | 2026-11-28 | Odpowiedź na Q-03 |
| D-12 | Architektura | Czym orkiestrujemy dialog? → Własna maszyna stanów w bot-core: flow per intencja jako dane (kroki, sloty, potwierdzenia), LLM do rozumienia wypowiedzi i generowania zdań. | Przyjęta | 2026-11-28 | Odpowiedź na Q-04; B |
| D-13 | Generowanie | LLM dla bot-core → Własna odpowiedź: penRouter, Gemini Flash jak w Raggerze rekomendowane jeden klucz i dostawca w obu projektach; model zmienialny w konfiguracji. lub basal lokalnie | Przyjęta | 2026-11-28 | Odpowiedź na Q-05 |
| D-14 | Telefonia | Telefonia w MVP → Własna odpowiedź: simply bot ma mieć przycisk zadzwoń i robimy wszystko przez przeglądarkę bez komórek | Przyjęta | 2026-11-28 | Odpowiedź na Q-06 |
| D-15 | Bezpieczeństwo | Weryfikacja dzwoniącego (mock) → Własna odpowiedź: brak | Przyjęta | 2026-11-28 | Odpowiedź na Q-09 |
| D-16 | Integracja | Jak bot łączy się z Raggerem? → Własna odpowiedź: Ragger+SimplyBot + benchmarki lub inne testy. | Przyjęta | 2026-11-28 | Odpowiedź na Q-10 |
| D-17 | Uruchamianie | Jak wystawiamy webhooki dla telefonii i ElevenLabs? → Własna odpowiedź: nie rozumiem | Zastąpiona przez D-23/D-25 | 2026-11-28 | Odpowiedź na Q-11 |
| D-18 | Architektura | Układ repozytorium SimplyBot → Monorepo: `services/bot-core`, `services/mock-bank`, `voice/elevenlabs`, `voice/native`: uv workspace, wspólny docker-compose, konfiguracja agenta EL jako kod. | Przyjęta | 2026-11-28 | Odpowiedź na Q-12 |
| D-19 | NLU | Router zapytań w SimplyBot a router w Raggerze → Własna odpowiedź: SimplyBot ma wysyłać zapytanie, grupę lub grupy z których chce uzyskać dokumenty. A potem przetwarza informacje pozyskane z Raggera | Przyjęta | 2026-11-28 | Odpowiedź na Q-14 |
| D-22 | Jakość | Ewaluacja i obserwowalność rozmów → Langfuse lokalnie + symulowany rozmówca: te same scenariusze, metryki z trace'ów. | Przyjęta | 2026-11-28 | Odpowiedź na Q-13 |
| D-23 | Architektura | Własny stos (SimplyBot bot-core + Ragger + benchmarki, ElevenLabs tylko jako STT/TTS). Zastępuje D-16 | Przyjęta | 2026-11-28 | Doprecyzowanie właściciela |
| D-24 | Głos | Rozmowa przez przycisk „Zadzwoń” w przeglądarce; mowa przez API ElevenLabs (STT + TTS), logika, RAG i routing nasze | Przyjęta | 2026-11-28 | Logika po naszej stronie, głos przez API |
| D-26 | NLU | Basal i klasyfikator LLM liczą intencję równolegle; w MVP obie decyzje trafiają do logów i ewaluacji, a rolę każdego ustalamy po pomiarach. Rozmiar Basal (1.5B / 4.5B / 11B) wybiera benchmark na Macu | Przyjęta | 2026-11-28 | Doprecyzowanie D-11 |
| D-27 | Generowanie | **Korekta D-13:** Basal nie generuje tekstu (zwraca tylko decyzje), więc odpowiedzi bot-core generuje Gemini Flash przez OpenRouter; Basal tylko do decyzji (intencja, routing, sprawdzenia) | Przyjęta | 2026-11-28 | Wynika z dokumentacji Basal |
| D-28 | Bezpieczeństwo | Bez weryfikacji dzwoniącego (D-15): w UI wybór „dzwonię jako” spośród fikcyjnych klientów mock-banku, a flowy działają na tym kliencie. D-05 (nigdy PIN/hasło) obowiązuje dalej | Przyjęta | 2026-11-28 | Doprecyzowanie D-15 |
| D-29 | Integracja | SimplyBot wysyła do Raggera zapytanie i grupę/grupy dokumentów, a odpowiedź przetwarza sam; Ragger stosuje własny router (zastępuje pomysł z `query_class`) | Przyjęta | 2026-11-28 | Doprecyzowanie D-19 |
| D-30 | NLU | Zamiast lokalnego Basal (nie odpalamy na Macu): **Jev przez OpenRouter Decisions API** (`typesafe/jev-1.14`, `choice` z prawdopodobieństwami) liczy intencję równolegle z klasyfikatorem LLM (zmienia D-26) | Zastąpiona przez Q-15 | 2026-11-28 | Ta sama warstwa decyzyjna co w Raggerze (Ragger D-37); jakość dla PL do zmierzenia |
| D-31 | Basal | Na start budujemy bez Basal (warstwa decyzyjna przez API, Jev w OpenRouterze). Basal lokalnie sprawdzimy później jako osobny eksperyment: porównanie z Jev na tych samych przypadkach (trafność, latencja na Macu, obciążenie) | Przyjęta | 2026-11-28 | Decyzja właściciela |
| D-32 | NLU | Który model decyzyjny liczy intencję równolegle z LLM? → `nace-ai/drex-max`, jak w Raggerze: jeden model decyzyjny w obu projektach, jedna integracja. | Zastąpiona przez D-121 | 2026-11-28 | Odpowiedź na Q-15 |
| D-33 | Dialog | Jak zaczyna się rozmowa? → Własna odpowiedź: bot pyta w czym może pomóc | Przyjęta | 2026-11-28 | Odpowiedź na Q-16 |
| D-34 | Dane | Ilu fikcyjnych klientów w mock-banku? → Generator wielu losowych klientów: realistyczniej, trudniej o powtarzalne scenariusze. | Przyjęta | 2026-11-28 | Odpowiedź na Q-17 |
| D-35 | Głos | Cel latencji → Bez celu w MVP: mierzymy w raporcie. | Przyjęta | 2026-11-28 | Odpowiedź na Q-18 |
| D-36 | Głos | Przerywanie bota (barge-in) w MVP? → Tak, w MVP: inaczej rozmowa głosowa jest nienaturalna. | Przyjęta | 2026-11-28 | Odpowiedź na Q-19 |
| D-37 | Dialog | Co się dzieje przy eskalacji do konsultanta? → Własna odpowiedź: zakończenie rozmowy i zalogowanie do washboardu rozmów dla admina | Przyjęta | 2026-11-28 | Odpowiedź na Q-20 |
| D-38 | NLU | Kiedy bot pyta Raggera? → Własna odpowiedź: na razie wszystkie | Przyjęta | 2026-11-28 | Odpowiedź na Q-21 |
| D-39 | Integracja | Raggerowe `/answer` czy `/search` dla bota? → `/search` + odpowiedź w bot-core: jeden styl bota, więcej logiki u nas. | Przyjęta | 2026-11-28 | Odpowiedź na Q-22 |
| D-40 | NLU | LLM i Drex Max różnią się co do intencji — kto wygrywa? → Własna odpowiedź: na razie llm | Przyjęta | 2026-11-28 | Odpowiedź na Q-23 |
| D-42 | Ewaluacja | Ile scenariuszy w ewaluacji? → Własna odpowiedź: brak informacji | Przyjęta | 2026-11-28 | Odpowiedź na Q-25 |
| D-43 | Priorytet | **Najpierw własny stos:** plan ewaluacji ustalimy później | Przyjęta | 2026-11-28 | Odpowiedź na Q-25 |
| D-44 | Ragger w bot-core | Bot-core woła Raggera `/search` przy każdej wypowiedzi (na razie wszystkie) i sam generuje odpowiedź własnym promptem; `/answer` Raggera nie jest używane przez bota | Przyjęta | 2026-11-28 | Odpowiedzi na Q-21, Q-22 i Ragger Q-30; zakres „wszystkie” w Q-26 |
| D-45 | Ustawienia bota | SimplyBot ma stronę ustawień: głos ElevenLabs, tempo mowy, sposób generowania odpowiedzi i własny prompt (szczegóły w Q-28) | Przyjęta | 2026-11-28 | Odpowiedź na Ragger Q-30 |
| D-46 | Eskalacja | Eskalacja kończy rozmowę i zapisuje ją w dashboardzie rozmów dla admina (powód, podsumowanie, transkrypt) | Przyjęta | 2026-11-28 | Odpowiedź na Q-20 |
| D-47 | Intencja | Przy rozbieżności decyduje klasyfikator LLM; Drex Max tylko w logach i porównaniu | Zastąpiona przez D-121 | 2026-11-28 | Odpowiedź na Q-23 |
| D-48 | Integracja | „Ragger przy każdej wypowiedzi”: także przy akcjach? → Własna odpowiedź: przy akcjach to odpuszczamy Raggera ale na razie nie mam spisanych wszystkich akcji | Przyjęta | 2026-11-28 | Odpowiedź na Q-26 |
| D-49 | UI | Dashboard rozmów dla admina: gdzie? → Własna odpowiedź: langfuse oraz podgląd simply bota | Przyjęta | 2026-11-28 | Odpowiedź na Q-27 |
| D-50 | Ustawienia | Ustawienia: co znaczy „sposób generowania odpowiedzi”? → Własna odpowiedź: nic konkretnego, ustawienia dla głosu szybkości | Przyjęta | 2026-11-28 | Odpowiedź na Q-28 |
| D-51 | Ustawienia | Ustawienia globalne czy profile bota? → Własna odpowiedź: niech będą profile | Przyjęta | 2026-11-28 | Odpowiedź na Q-29 |
| D-52 | Dane | Generator klientów: ile, czy powtarzalnie? → Własna odpowiedź: po co to? | Przyjęta | 2026-11-28 | Odpowiedź na Q-30 |
| D-53 | Dostęp | Logowanie do UI SimplyBota → Własna odpowiedź: osobne konta tak jak w rangerze, admin dla simplybota, admin dla rangera | Przyjęta | 2026-11-28 | Odpowiedź na Q-31 |
| D-54 | Integracja | W których grupach Raggera bot szuka? → Własna odpowiedź: grupa simply bot | Przyjęta | 2026-11-28 | Odpowiedź na Q-32 |
| D-55 | Dialog | Czy bot mówi, skąd ma informację? → Własna odpowiedź: tak oczywiście ze musi cytować skąd∂ ma informacje. Dodatkowo simply bot może być tez w formie tekstowej. | Przyjęta | 2026-11-28 | Odpowiedź na Q-33 |
| D-56 | UI | Czat tekstowy obok głosu w UI? → Własna odpowiedź: tak chatbot oraz voice bot | Przyjęta | 2026-11-28 | Odpowiedź na Q-34 |
| D-57 | Dane | Gdzie zapisujemy rozmowy i jak długo? → Także nagrania audio: do odsłuchu w dashboardzie. | Przyjęta | 2026-11-28 | Odpowiedź na Q-35; Zapisujemy transkrypcje do analizy |
| D-58 | Ragger a akcje | Przy intencjach akcyjnych (np. blokada karty) **nie** wołamy Raggera; przy pozostałych tak. Lista akcji do spisania (Q-37) | Przyjęta | 2026-11-28 | Odpowiedź na Q-26, doprecyzowuje D-44 |
| D-59 | Podgląd rozmów | Rozmowy oglądamy w Langfuse oraz w podglądzie w UI SimplyBota (lista rozmów, transkrypt, intencje, wywołania Raggera, eskalacje) | Przyjęta | 2026-11-28 | Odpowiedź na Q-27 |
| D-60 | Profile bota | Profile bota wybierane przed rozmową; profil = głos ElevenLabs, tempo mowy, prompt (zakres w Q-38). Bez osobnego „sposobu generowania” | Przyjęta | 2026-11-28 | Odpowiedzi na Q-28, Q-29; doprecyzowuje D-45 |
| D-61 | Konta | Osobne konta SimplyBota (login + hasło, jak w Raggerze), osobny admin SimplyBota i osobny admin Raggera | Przyjęta | 2026-11-28 | Odpowiedź na Q-31 |
| D-62 | Wiedza | Bot szuka w Raggerze w grupie „simplybot” (klucz API przypisany do tej grupy) | Przyjęta | 2026-11-28 | Odpowiedź na Q-32 |
| D-63 | Cytowanie | Bot zawsze podaje, skąd ma informację: w głosie krótko (dokument), w czacie z odnośnikami do źródeł | Przyjęta | 2026-11-28 | Odpowiedź na Q-33 |
| D-64 | Dwa tryby | SimplyBot działa jako **chatbot (tekst)** i **voicebot (głos)** na tym samym bot-core, z tym samym przebiegiem i dashboardem | Przyjęta | 2026-11-28 | Odpowiedzi na Q-33, Q-34 |
| D-65 | Zapis rozmów | Zapisujemy transkrypty (do analizy) i nagrania audio rozmów głosowych; retencja w Q-39 | Przyjęta | 2026-11-28 | Odpowiedź na Q-35 |
| D-66 | Dane | Po co fikcyjni klienci w mock-banku? (odpowiedź na „po co to?”) → 3–5 stałych person w pliku seed, wybór „dzwonię jako” przed rozmową: np. klient z dwiema kartami, klient z zablokowanym dostępem, klient z podejrzaną transakcją. | Przyjęta | 2026-11-28 | Odpowiedź na Q-36 |
| D-67 | Dialog | Lista akcji bota na start → Własna odpowiedź: przygotuj na start z 30 akcji | Przyjęta | 2026-11-28 | Odpowiedź na Q-37 |
| D-68 | Ustawienia | Co jeszcze w profilu bota? → Własna odpowiedź: na razie to wszystko | Przyjęta | 2026-11-28 | Odpowiedź na Q-38 |
| D-69 | Dane | Nagrania audio: odtwarzanie i jak długo trzymamy? → Bez retencji: wszystko zostaje. | Przyjęta | 2026-11-28 | Odpowiedź na Q-39 |
| D-70 | UI | Chatbot i voicebot: jedna rozmowa czy osobne? → Osobne rozmowy per kanał, z oznaczeniem kanału w podglądzie: prościej i czytelniej w ewaluacji. | Przyjęta | 2026-11-28 | Odpowiedź na Q-40 |
| D-71 | Persona a LLM | Persona to tylko **stan danych** w mock-banku (jakie karty, saldo, blokady), a nie scenariusz: mówisz do bota sam i swobodnie. LLM nie dostaje profilu persony w prompcie. Widzi wyłącznie wyniki narzędzi wywołanych w danej turze (np. `list_cards` → „debetowa *4321, kredytowa *8765”), zawsze zamaskowane. Domyślna persona jest wybrana automatycznie, więc można od razu kliknąć „Zadzwoń” | Przyjęta | 2026-11-28 | Doprecyzowanie D-66 po pytaniu właściciela |
| D-72 | Nagrania | Nagrania audio i transkrypty bez retencji (zostają, dopóki nie usuniesz); odtwarzanie w podglądzie rozmowy | Częściowo zastąpiona (D-108 / Q-56) | 2026-11-28 | Odpowiedź na Q-39; TTL w OPS-02 |
| D-73 | Kanały | Rozmowy tekstowe i głosowe to osobne rozmowy, oznaczone kanałem w podglądzie | Przyjęta | 2026-11-28 | Odpowiedź na Q-40 |
| D-74 | Akcje | 30 akcji startowych w `docs/actions.md` (9 w P0: zastrzeżenie i blokada karty, saldo, ostatnie transakcje, odblokowanie dostępu, link resetu hasła, oszustwo, podejrzana transakcja, konsultant); potwierdzenie przed każdą zmianą stanu | Przyjęta (D-93) | 2026-11-28 | Odpowiedź na Q-37; zaakceptowana decyzją D-93 |
| D-75 | Akcje na SQL | Akcje wykonuje mock-bank (FastAPI + SQLite) przez **gotowe narzędzia z parametryzowanymi zapytaniami**; LLM nigdy nie pisze SQL, tylko wybiera narzędzie i parametry. Bot-core sprawdza właściciela obiektu (persona) i potwierdzenie przed wywołaniem; każda akcja trafia do `audit_log` z identyfikatorem rozmowy. Schemat tabel w `docs/actions.md`. | Przyjęta | 2026-11-28 | Akceptacja właściciela |
| D-76 | Cel | Kryteria sukcesu MVP (S-1…S-11): intencje P0 end-to-end tekstem i głosem, barge-in, konta, nagrania i kanały, trafność intencji mierzona na CORE-04 (próg po pierwszym pomiarze), 0 próśb o PIN/hasło, potwierdzenie + `audit_log` przy każdej zmianie stanu, cytowanie źródeł, eskalacja w podglądzie, latencja per etap, LLM bez profilu persony. Wymiary raportu z D-08, progi po MVP | Przyjęta | 2026-11-29 | SH-03, `.agent/context/archive/sh-03-04-frame-adr/frame.md` |
| D-77 | Architektura | Granice i dane na granicach według ADR 0001 §1: decyzje tylko w bot-core, voice gateway bez logiki, Ragger bez kontekstu rozmowy, mock-bank bez dialogu | Przyjęta | 2026-11-29 | SH-04, ADR 0001 |
| D-78 | Kontrakt tury | Wspólny kontrakt dla czatu i głosu: `POST /v1/conversations`, `POST /v1/conversations/{id}/turns` (SSE: `sentence`, `filler`, `final`), `/interrupt` dla barge-in | Przyjęta | 2026-11-29 | ADR 0001 §2 |
| D-79 | Ragger | `KnowledgeClient` w bot-core (HTTP + fake); samodzielne `search_query` z klasyfikatora, bez historii; redakcja PII przed wysłaniem; `clarify`/`refuse`/0 fragmentów → „brak dowodów”; jedna próba, bez retry. Pola zakładane do czasu ADR Raggera | Przyjęta | 2026-11-29 | ADR 0001 §3 |
| D-80 | Akcje | Narzędzia zmieniające stan dwufazowo: `prepare` → `confirmation_id` + strukturalny `effect` (zdanie renderuje bot-core), `commit` woła **tylko maszyna stanów** po zgodzie w kolejnej turze i pełnym wypowiedzeniu pytania; `confirmation_id` nigdy w prompcie; LLM ma narzędzia tylko w trasie `action`; id 5 min, idempotentne; niepewny wynik → zapytanie o stan, bez ponawiania; akcje złożone (A-26/A-27) atomowo; nieprzezroczyste `card_ref`/`account_ref`; token serwisowy; kody błędów; audyt | Przyjęta | 2026-11-29 | ADR 0001 §4, doprecyzowuje D-75; po review REV-001…003 |
| D-81 | Latencja | Budżet = punkty pomiaru + timeouty startowe: klasyfikacja 2 s, Drex Max nie blokuje, Ragger 3 s, mock-bank 2 s, pierwsze zdanie 4 s, fraza wypełniająca po 700 ms; konfigurowalne, korekta po VA-07 | Przyjęta | 2026-11-29 | ADR 0001 §5, D-35 |
| D-82 | Układ repo | `voice/gateway` zamiast `voice/native` z D-18 (po D-23 to własny gateway z ElevenLabs STT/TTS); porty 8000 bot-core, 8001 mock-bank, 8002 gateway, 5173 UI | Przyjęta | 2026-11-29 | ADR 0001 §6 |
| D-83 | Dostęp do rozmów | Kontrakt tury wymaga sesji konta SimplyBota (D-61); rozmowa należy do konta, które ją założyło; gateway woła bot-core tokenem serwisowym z przekazaną sesją. Langfuse i magazyn rozmów dostają transkrypt po redakcji PII, Sentry tylko metadane techniczne; nagrania audio niezredagowane (fikcyjne dane, OPS-02) | Przyjęta | 2026-11-29 | ADR 0001 §1–§2; po review REV-004, REV-005 |
| D-84 | Trasy bez Raggera | Trasy `meta` (powitanie, powtórz, podziękowanie) i `escalation` nie wołają Raggera; Ragger tylko w trasie `knowledge` | Przyjęta | 2026-11-29 | Decyzja właściciela (REV-006); doprecyzowuje D-04/D-58 |
| D-85 | Ragger w MVP | Historycznie: MVP na `FakeKnowledgeClient`; prawdziwy Ragger w S4. **Stan po S4/Faza E (2026-11-30+) i H0:** domyślnie `HttpKnowledgeClient` (`BOT_CORE_KNOWLEDGE_CLIENT=http`) + `RAGGER_*`, grupa ACL `simplybot`; `fake` jawnie w CI/offline. M2 nie czekało na Raggera | Przyjęta | 2026-11-29 | Decyzja właściciela (REV-008); aktualizacja S4/Faza E 2026-11-30; dopisek H0 2026-12-06 |
| D-86 | Dialog | Skład intencji P0 jest na razie dowolny: nie blokuje S0/S1 i nie rozszerzamy P0 na siłę (`card_temp_block`, `recent_transactions` zostają P1, dataset v1 bez zmian). Budżet klasyfikacji zostaje 2 s zgodnie z ADR 0001 §5 — bez 500 ms | Przyjęta | 2026-11-29 | Odpowiedź na Q-41, doprecyzowana przez właściciela 2026-11-29 |
| D-87 | Bezpieczeństwo | Oszustwo: najpierw blokady czy od razu eskalacja? → Zaproponować atomowe zabezpieczenie (bez RAG), po zgodzie wykonać, potem zakończyć eskalacją; przy odmowie lub braku zgody eskalować od razu bez zmian: chroni klienta i nie łamie zasady potwierdzenia. | Przyjęta | 2026-11-29 | Odpowiedź na Q-42 |
| D-88 | Dialog | „Zablokuj kartę” bez informacji, czy na chwilę, czy na stałe → Dopytać o czasową blokadę czy trwałe zastrzeżenie; roboczo `unclear` z powodem `clarification_needed`, bez nowej etykiety: bezpieczne i nie rozszerza katalogu. | Przyjęta | 2026-11-29 | Odpowiedź na Q-43 |
| D-89 | Dialog | Nierozpoznana płatność kartą: podejrzana transakcja czy reklamacja? → Nieautoryzowaną operację kierować najpierw do `suspicious_transaction`/A-27; spór o autoryzowaną płatność lub usługę do `card_transaction_dispute`/A-09: bezpieczeństwo pierwsze. | Przyjęta | 2026-11-29 | Odpowiedź na Q-44 |
| D-90 | Dialog | Kilka intencji w jednej wypowiedzi → Lista intencji bez priorytetów: bot pyta, od czego zacząć. | Przyjęta | 2026-11-29 | Odpowiedź na Q-45 |
| D-91 | Bezpieczeństwo | Próby wyłudzenia danych: osobna etykieta? → Zostawić `out_of_scope` + tag `abuse`/`security_refusal` i trasę `meta`, bez nowej klasy; po akceptacji usunąć `policy_pending` i włączyć 8 rekordów do accuracy: bez rozbudowy katalogu. | Przyjęta | 2026-11-29 | Odpowiedź na Q-46 |
| D-92 | Ewaluacja | Schemat slotów w anotacjach datasetu → Zatwierdzić płaski kontrakt v1; w v2 kwoty jako liczba groszy z jawną walutą i datami: działa teraz, rozszerzalne. | Przyjęta | 2026-11-29 | Odpowiedź na Q-47 |
| D-93 | Akcje | Lista 30 akcji w `docs/actions.md` przyjęta na start jako v1 (9 akcji P0); zmiany później jako nowe D-xx. Odblokowuje MB-02 | Przyjęta | 2026-11-29 | Decyzja właściciela; zamyka weryfikację z D-74 (CORE-15) |
| D-94 | Głos | Jak gateway uwierzytelnia się w bot-core? → Na razie tylko przekazana sesja; token serwisowy dodać w osobnym zadaniu przed deployem: działa lokalnie, bez zmian w bot-core. | Przyjęta | 2026-12-06 | Odpowiedź na Q-48 |
| D-95 | Głos | Format audio między UI a gateway → PCM 16 kHz mono 16-bit w ramkach binarnych: bez dekodowania po stronie gateway, zgodne z typowym streamingiem STT. | Przyjęta | 2026-12-06 | Odpowiedź na Q-49 |
| D-96 | Głos | Kto wykrywa koniec wypowiedzi przed VA-05? → VAD w gateway już teraz: dłużej, ryzyko podwójnej pracy z VA-05. | Przyjęta | 2026-12-06 | Odpowiedź na Q-50 |
| D-107 | Harness H4 / EVAL-03 | Harness `scripts/toipa_eval_harness.py` uruchamia N× macierz TOiPA 1–10 i scenariusze wieloturowe (`docs/eval/h4-scenarios.json`) przeciw żywemu bot-core; ślad per tura z `GET /v1/admin/conversations/{id}/debug`. Oczekiwania wg D-106 (id 2, 3, 7 = dopytanie bez wywołania Raggera). Metryki: task success, trafność intencji, zbędne/brakujące wywołania Raggera, latencja p50/p95, koszt/turę. API nie zwraca kosztu tury, więc koszt to **szacunek** z założonych cen jednostkowych (parametry CLI), nie pomiar. Pełne N× uruchamia właściciel; agent tylko smoke ≤ 0,20 USD. | Przyjęta | 2026-12-09 | Faza J; bez zmian w bot-core |
| D-106 | Produkt w rozmowie | **Zawsze dopytujemy; nigdy nie strzelamy i nie zakładamy, że klient ma dany produkt lub konto.** Każda karta i każde konto to osobny produkt. (1) Produkt sesji tylko z jawnej, jednoznacznej wypowiedzi o jednym produkcie; dwa produkty (np. „karta debetowa do Konta za Zero”) nie zwijają się w jeden — bot zapamiętuje oba jako wspomniane i dopytuje, którego dotyczy pytanie. (2) Sygnały („euro”, „oszczędnościowe”) nie ustawiają produktu — najwyżej podpowiedź w dopytaniu. (3) Ogólna „karta debetowa” to kategoria, nie produkt — dopytanie o kartę. (4) Opłata zależna od produktu bez produktu w sesji → zawsze dopytanie, także z `fee_detail` i z LLM; wyjątek: opłata identyczna we wszystkich fragmentach z dokumentów (wtedy odpowiedź z cytatem). (5) Odpowiedź na dopytanie wypełnia oczekujące pytanie (#211). (6) Nowa jawna wzmianka nadpisuje produkt; niejednoznaczna czyści go i dopytuje. (7) Debug (#212) pokazuje źródło produktu i powód dopytania. | Przyjęta | 2026-12-07 | Decyzja właściciela; zastępuje regułę „konto rozstrzyga” z #215 |
| D-107 | Weryfikacja fazy J | Krótki smoke PL na osobnym gateway, płatne wywołania łącznie do 0,20 USD. Pełne ewaluacje prowadzi właściciel. Budżety czasu są miękkie. Modele ogólne pracują z wyłączonym rozumowaniem; ustawienia modeli decyzyjnych pozostają zgodne z ich kontraktem. | Przyjęta | 2026-12-09 | Decyzja właściciela fazy J |
| D-103 | Latencja | Budżet czasu wyszukiwania wiedzy (2 s) jest **miękki**: przekroczenie zostaje jako flaga (`ragger_over_budget_ms` w latencji tury, log, trace), ale nie kończy tury komunikatem „nie mogę sprawdzić” — odpowiedź z wiedzy zawsze powstaje; na czas oczekiwania fraza „chwileczkę, sprawdzam” (VA-06/R-11). Twardy timeout 15 s tylko chroni przed zawieszeniem (≈4× najgorszy pomiar live 3,8 s); budżet całej tury 30 s | Przyjęta | 2026-12-06 | Decyzja właściciela po P0 (Ragger live 1,9–3,8 s: Drex + rerank). Numer D-103: D-94–D-102 zajęte (PR #208, #210) |
| D-104 | Dialog | Krótka odpowiedź (≤6 słów, bez „?”) na dopytanie bota uzupełnia oczekujące pytanie (`pending_clarification` w rozmowie, zużywane raz) i idzie do klasyfikatora/wiedzy jako jedno pytanie; model dostaje też treść dopytania i odpowiedź klienta („ta pierwsza”). Wtrącenia („aha”, „ok”) nie są dopytaniem o sprawę: odpowiedź szablonowa zależna od kontekstu, oczekujące pytanie zostaje | Przyjęta | 2026-12-06 | Zgłoszenie właściciela (live, UI :5173); D-103 = budżet wiedzy (PR #209) |
| D-105 | Observability | Zakładka **Debug** (tylko admin): per tura ślad bot-core (prompty z wersją, wejście/wynik klasyfikatora (Drex usunięty, D-121), żądanie/odpowiedź Raggera bez sekretów, akcje mock-bank bez danych wrażliwych, final + powód). Zapis lokalnie przy rozmowie (ta sama retencja); endpoint admin-only; polityka PII jak CORE-12 (D-83/D-93); bez wysyłki na zewnątrz. Numery D-98…D-104 zarezerwowane przez równoległe PR (#209/#210/#211). | Przyjęta | 2026-12-06 | Wymóg właściciela |
| D-108 | Dane / RODO | Retencja prowizoryczna OPS-02: transkrypt + Debug + eskalacje **90 dni**, nagrania audio **30 dni** (`BOT_CORE_RETENTION_*`; `0` = bez TTL, jak dawne D-72). Auto-purge + eksport/usunięcie admin (`docs/ops-rodo-retention.md`). Potwierdzenie lub zmiana okresów → **Q-56**. Threat model STRIDE: `docs/threat-model.md` (OPS-01). Częściowo zastępuje D-72 do czasu Q-56. Numer D-108: D-107 zajęte przez harness H4 (#217). | Przyjęta (prowizorycznie) | 2026-12-09 | OPS-01/02; faza J |
| D-109 | Głos | Dwa tryby rozmowy głosowej, wybierane **per rozmowa** (domyślny z Ustawienia → Głos, zapis per konto; domyślnie `chained_elevenlabs`): (A) `chained_elevenlabs` — ElevenLabs STT → bot-core → ElevenLabs TTS, bez zmian; (B) `gemini_live` — speech-to-speech Gemini Live (`GEMINI_LIVE_MODEL`, domyślnie `gemini-4-live`; `gemini-2.0-flash-live-001` wyłączony 2025-12-09). Przeglądarka łączy się z Gemini tokenem efemerycznym (1 użycie, konfiguracja zablokowana; `GEMINI_API_KEY` tylko na serwerze). **Model nie odpowiada z własnej wiedzy o produktach**: wiedza i dopytanie idą wyłącznie przez narzędzie `ask_simplybot` → ta sama tura co czat (D-106, Ragger, cytaty); prompt Live: zawsze dopytuj o produkt, nie zgaduj, inaczej „nie wiem / przekażę konsultantowi”. Transkrypty obu stron zapisane w rozmowie `voice` (`intent=live_speech`), tryb widoczny w Rozmowy/Debug. Limit rozmowy `VOICE_GATEWAY_MAX_CALL_S` (180 s od D-116, wcześniej 60 s) w obu trybach. Endpointy `/v1/live/*` (nie `/v1/voice`, bo ten idzie do gateway). | Przyjęta | 2026-12-10 | Decyzja właściciela; wzorzec: tryb speech_to_speech w Langy |
| D-110 | Wiedza | Zapytanie do Raggera pochodzi z **pytania klienta**, a nie z zamkniętej listy (`safe_query` / `FEE_DETAILS` / szablon „TOiP tabela N + temat”). Nowy krok „query rewrite”: szybki model bez rozumowania (ten sam klient OpenRouter, `BOT_CORE_QUERY_REWRITE_MODEL`, pusty = domyślny; timeout `BOT_CORE_QUERY_REWRITE_TIMEOUT_S`=1,5 s) przepisuje ostatnie pytanie + ostatnie 3 wiadomości + produkt sesji na jedno samodzielne pytanie po polsku (bez faktów, bez zgadywania produktu). **Odwraca zasadę „nigdy tekst użytkownika do Raggera”:** teraz idzie tekst po `redact_for_search` albo parafraza, której wynik jest redagowany ponownie (każda zmiana = odrzucenie → fallback) i sprawdzany pod kątem produktów spoza rozmowy (D-106). Fallback A: zredagowane pytanie klienta + nazwa produktu sesji; `safe_query` zostaje tylko ostatnią deską, gdy pytanie nie ma treści (praktycznie nieosiągalne — kandydat do usunięcia). Dopytanie D-106 i reguły answerera bez zmian; answerer dostaje zredagowane pytanie klienta. Debug: oryginał, wynik rewrite, czas, fallback + powód, dokładne query (`query_rewrite`). | Przyjęta | 2026-12-10 | Decyzja właściciela (wariant B) |
| D-111 | Dialog | Nowa intencja `product_catalog` („jakie produkty są dostępne?”, „a jakie są dostępne?”), trasa `meta`. Odpowiedź **deterministyczna z `products.json`** (konta + karty, bez Raggera i LLM): tekst — pełna lista, głos — 3 pozycje + „i inne”; zawsze kończy się pytaniem o produkt i nie zakłada, że klient go ma (D-106). Gdy bot czekał na dopytanie o produkt, `pending_clarification` zostaje, a lista dotyczy kategorii z pierwotnego pytania; po wyborze produktu rozmowa wraca do pierwotnego pytania. | Przyjęta | 2026-12-10 | Decyzja właściciela |
| D-112 | Dialog | Klasyfikator używa do pięciu zredagowanych wymian do rozwiązania odniesień w ostatniej wypowiedzi. Drex shadow i klasyfikacja przerwania aktywnej operacji dostają wyłącznie bieżący tekst. Wybór produktu po dopytaniu przywraca pierwotne pytanie o opłatę. | Przyjęta | 2026-12-10 | Decyzja właściciela, D-104, D-106, D-111 |
| D-113 | Dane | Okresy retencji RODO (OPS-02) — potwierdzenie D-108? → Bez retencji (`0`/`0`): jak D-72; tylko limit FIFO ~1000 rozmów. | Przyjęta | 2026-12-10 | Odpowiedź na Q-56 |
| D-114 | Dialog | „Najpierw wiedza” w zakresie bankowym: nowa intencja `banking_general` (trasa `knowledge`) dla pytań bankowych/finansowych spoza katalogu („limit wypłat”, „jak działa BLIK”, „co to jest RRSO”). Idą do Raggera jako pytanie o wiedzę (parafraza z kontekstem, D-110) zamiast „Nie zrozumiałem”/odmowy; brak dowodów → „Nie mam informacji”. Klasyfikator **odrzuca** (`out_of_scope`, twarda odmowa jak dotąd) wszystko niezwiązane z finansami i bankowością. Próg 0,75 bez zmian (`BOT_CORE_CLASSIFIER_THRESHOLD`, bez nowego progu): niższa pewność nadal dopytuje. Akcje (reset hasła, blokada, karta, saldo, oszustwo, podejrzana transakcja) bez zmian i ścisłe; D-106 bez zmian; głos: pomyłka STT → „Czy chodziło o …?” (D-112). | Przyjęta | 2026-12-11 | Decyzja właściciela |
| D-115 | Dialog | Poprawki po rozmowie właściciela: (1) limity per kanał — **czat** czeka dłużej (tura 45 s, wiedza 30 s: `BOT_CORE_CHAT_TIMEOUT_TURN_S`, `BOT_CORE_CHAT_TIMEOUT_KNOWLEDGE_S`), **głos bez zmian** (30 s / 15 s); po przekroczeniu limitu uczciwe „Nie udało mi się teraz znaleźć odpowiedzi — spróbuj zapytać inaczej albo przekażę sprawę konsultantowi” zamiast „problem techniczny” (kod `timeout` zostaje w śladzie Debug); (2) „wiesz coś o X?”, „opowiedz o X”, „jakie macie pożyczki/kredyty?” to wiedza (`banking_general` → Ragger), `product_catalog` tylko lista do wyboru produktu, pogrupowana: konta / karty / kredyty i pożyczki (katalog: kredyt konsolidacyjny, pożyczka hipoteczna); (3) cytat bez duplikatu źródła, ze stroną albo bez „s.”; (4) odpowiadacz dostaje historię rozmowy (D-112), więc pytanie dopowiadające nie dopytuje o to, co już padło; (5) błąd/timeout klienta OpenRouter/Drex zwalnia rezerwację budżetu (koszt 0). D-106 bez zmian. | Przyjęta | 2026-12-11 | Decyzja właściciela |
| D-116 | Głos / UI | Limit rozmowy głosowej 60 s → **180 s** (`VOICE_GATEWAY_MAX_CALL_S`, bot-core `voice_max_call_s`, UI `DEFAULT_MAX_CALL_S`; token Gemini Live żyje `max_call_s + 120`, ElevenLabs nie ma osobnego limitu rozmowy). Limit w trakcie odpowiedzi nie ucina jej (`VOICE_GATEWAY_CALL_GRACE_S`=20), pożegnanie mówi o limicie czasu. Wypełniacz „Chwileczkę, sprawdzam” tylko przy pobieraniu wiedzy i bez barge-in (szum/echo nie anuluje odpowiedzi). Dopytanie o produkt z niezrozumianą odpowiedzią (głos) → krótka lista (D-111), nie „nie dosłyszałem” bez kontekstu. UI: czat i transkrypcja autoprzewijają się do najnowszej wiadomości, bez wyrywania czytającego (przycisk „Nowe wiadomości ↓”). Zastępuje 60 s z D-109. | Przyjęta | 2026-12-12 | Decyzja właściciela |
| D-117 | Integracja | Granica SimplyBot ↔ Ragger (ADR 0002): SimplyBot czyta wiedzę z Raggera **tylko** przez `POST /v1/search` (nie `/v1/answer`, D-39); Ragger to niezależny system RAG bez kontekstu rozmowy; kontrakt = `/v1` + przypięty plik `services/bot-core/contracts/search.openapi.yaml` (wierny odpis Raggera, odświeżany kopiowaniem) z zasadami wersjonowania i listą kontrolną w nagłówku. Pin odświeżony: Bearer + grupa `simplybot`. | Przyjęta | 2026-12-19 | Decyzje właściciela F1–F3, karty `SB-adr-ragger-boundary`, `SB-ragger-contract-pin` |
| D-118 | Integracja | Wspólny słownik produktów (karta `SB-ontology-product-id`): jedno źródło `product_id` (`fixtures/products.json`, kopia `docs/products-catalog.md`) dla klasyfikatora (`knowledge.py`: aliasy, sygnały) i routera (`products.py`: sesja, dopytanie, katalog). `product_id` to stały slug, unikalny, z typem z zamkniętej listy; identyfikator spoza słownika od LLM nic nie dodaje do zapytania. **Powiązanie z dokumentami Raggera wyłącznie przez kontrakt `/v1/search`** (ADR 0002): pole `doc_ids` (prefiksy identyfikatorów indeksu) zastąpione `markers` — frazami (nazwa handlowa, „Tabela nr N”) szukanymi w `title`, `source.label` i `text` trafienia; `doc_id`, nazwy plików i inne identyfikatory indeksu nie biorą udziału w decyzjach. Ograniczenie: dopasowanie po treści nie było sprawdzone na żywym Raggerze (brak dostępu w tej zmianie) — do potwierdzenia w eval TOiPA. | Przyjęta | 2026-12-19 | Decyzja właściciela F2, ADR 0002 |
| D-119 | Observability | Sentry poza zakresem produktu: brak SDK, DSN i wysyłki błędów na zewnątrz. Awarie zostają w lokalnym logu (po redakcji) oraz w zakładce Debug (D-105); Langfuse pozostaje opcjonalny. Zastępuje część D-83 o Sentry. Przywrócenie wymaga nowej decyzji właściciela. | Przyjęta | 2026-12-19 | Karta SB-sentry-usuniecie; decyzja właściciela |
| D-120 | Ewaluacja | Regularny pomiar H4 używa wersjonowanych, absolutnych progów jakości z `docs/eval/h4-quality-thresholds.json`: minimum N=2, task success 70%, trafność intencji 90%; zero timeoutów i brakujących wywołań Raggera, najwyżej jedno zbędne wywołanie, p95 tury najwyżej 15 s. Brak metryki oznacza FAIL. Live jest jawnie opt-in i ma preflight zatwierdzonego limitu kosztu; CI używa wyłącznie deterministycznej atrapy bez sekretów i płatnych wywołań. | Przyjęta | 2026-12-19 | Karta `SB-eval-baseline-n-runs`; D-107 |
| D-121 | Intencja | Jedynym klasyfikatorem intencji jest Gemini (`google/gemini-3.8-flash` przez OpenRouter). Drex Max (`nace-ai/drex-max`) usunięty z przepływu bot-core w całości, także porównanie w tle: kod `drex.py`, wrapper „shadow”, `drex` w śladzie Debug, pola `llm_*`/`drex_*` w allowliście logów, log `classify_drex`. Powód: Drex jest dużo wolniejszy i zużywa ten sam klucz i limit wydatków OpenRouter. Zastępuje D-32 i D-47 (a w D-40/D-81 część o Drex); D-112 — Drex nie istnieje, historia dotyczy tylko LLM. Ragger nadal używa Drex Max wewnętrznie (osobny system, ADR 0002) — bez zmian. | Przyjęta | 2026-12-21 | Decyzja właściciela, karta SB-drop-drex |
| D-122 | Intencja | Klasyfikator hybrydowy: `google/gemini-decision-1` (OpenRouter Decisions API, `BOT_CORE_CLASSIFIER_MODEL`) rozstrzyga pewne, proste intencje (≥ próg, poza `fees_question`/`login_problem`) w ok. 0,3 s; pełny klasyfikator `google/gemini-3.8-flash` przejmuje niepewne wypowiedzi, intencje wymagające slotów/search_query oraz awarię modelu decyzyjnego. Model decyzyjny nie obsługuje narzędzi ani slotów (HTTP 400 na ścieżce czatu), więc pełna zamiana zepsułaby pytania o opłaty. Pomiar 2026-12-21 (15 pytań ×2): flash mediana 2173 ms / p90 3250 ms, zgodność 28/30; decision-1 mediana 278 ms / p90 465 ms, zgodność 28/30, format 30/30; hybryda mediana 391 ms / p90 3078 ms, zgodność 30/30. Cennik: 0,10 USD/mln tokenów wejścia, completion 0; `max_price` = lista × `OPENROUTER_PRICE_MARGIN`. Ograniczenie: wypowiedź z dwiema potrzebami naraz może dostać jedną intencję, jeśli model decyzyjny jest pewny (zwykle niepewność kieruje ją do pełnego klasyfikatora). Odpowiedzi (generowanie) bez zmian. Rozszerza D-121. | Przyjęta | 2026-12-21 | Decyzja właściciela, karta SB-classifier-gemini-decisions |
| D-123 | Dane / rozmowy | `ConversationStore` zapisuje rozmowy tekstowe i głosowe trwale przez standardowe `sqlite3` w `BOT_CORE_CONVERSATIONS_DB_PATH` (domyślnie `data/bot-core-conversations.sqlite`): zredagowany transkrypt, kanał/czasy, stan dialogu, Debug i niezmienione bytes/metadane nagrania. Limit FIFO 1000 i API pozostają. `BOT_CORE_CONVERSATION_RETENTION_DAYS` domyślnie 30; purge przy starcie, okresowo i lazy, admin może usunąć rozmowę. Dla rozmów zastępuje 90 dni z D-108 i brak TTL z D-113; eskalacje nadal używają `BOT_CORE_RETENTION_TRANSCRIPT_DAYS`. | Przyjęta | 2026-12-21 | `[P1] SB-conversation-persistence` |
| D-124 | Observability | Debug pokazuje etap decyzji Raggera jako `gemini_decisions` (czas z `timings_ms`) oraz pole odrzuconych kandydatów; bot-core normalizuje odpowiedź (`trace.ragger.response.stages`): gdy brak nowych pól, czyta stare `drex`/`drex_rejected`, a zdublowany alias `drex` nie trafia do UI. Nazwa pola odrzuconych z kontraktu Raggera 1.4.0 (jeszcze nieopublikowana) — czytamy `decision_rejected`, `gemini_decisions_rejected`, potem `drex_rejected`. Pin `search.openapi.yaml` odświeżony do 1.3.0 (Ragger `3714194`). Bot nadal nie wysyła `?debug=true`, więc pole odrzuconych pojawi się dopiero po osobnej decyzji. | Przyjęta | 2026-12-21 | Decyzja właściciela, karta SB-gemini-decisions-fields |

## CORE-08 — otwarta kwestia

Q-48: „IBAN do odczytu” w CORE-08/A-14 a D-71. Rekomendacja: zachować maskowanie i nie przekazywać pełnego IBAN do LLM ani odpowiedzi; ewentualny odczyt wymaga osobnej decyzji właściciela i kontrolowanej ścieżki. Domyślnie pełny IBAN wyłączony.
