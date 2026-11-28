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
| D-09 | Zakres | Który track najpierw i co jest MVP? → Oba tracki równolegle: MVP obejmuje A i B na tych samych intencjach. Dłużej, ale porównanie od razu. | Zastąpiona przez D-43 | 2026-11-28 | Odpowiedź na Q-01 |
| D-10 | Dialog | Zakres intencji w MVP → Wszystkie P0, ok. 15: 9 flow, 3 wiedzowe i meta-rozmowa (powitanie, powtórz, konsultant, out-of-scope). | Przyjęta | 2026-11-28 | Odpowiedź na Q-02 |
| D-11 | NLU | Jak rozpoznajemy intencję? → Własna odpowiedź: basal lokalnie jako sprawdzenie. + klasyfikator llm ze structured output i router | Przyjęta | 2026-11-28 | Odpowiedź na Q-03 |
| D-12 | Architektura | Czym orkiestrujemy dialog? → Własna maszyna stanów w bot-core: flow per intencja jako dane (kroki, sloty, potwierdzenia), LLM do rozumienia wypowiedzi i generowania zdań. | Przyjęta | 2026-11-28 | Odpowiedź na Q-04; B |
| D-13 | Generowanie | LLM dla bot-core → Własna odpowiedź: penRouter, Gemini Flash jak w Raggerze rekomendowane jeden klucz i dostawca w obu projektach; model zmienialny w konfiguracji. lub basal lokalnie | Przyjęta | 2026-11-28 | Odpowiedź na Q-05 |
| D-14 | Telefonia | Telefonia w MVP → Własna odpowiedź: simply bot ma mieć przycisk zadzwoń i robimy wszystko przez przeglądarkę bez komórek | Przyjęta | 2026-11-28 | Odpowiedź na Q-06 |
| D-15 | Bezpieczeństwo | Weryfikacja dzwoniącego (mock) → Własna odpowiedź: brak | Przyjęta | 2026-11-28 | Odpowiedź na Q-09 |
| D-16 | Integracja | Jak Track A łączy się z Raggerem? → Własna odpowiedź: Track A to Ragger+SimplyBot + benchmarki lub inne testy Track B to wykorzystanie w pełni elhvenlabsa do takiego projektu. | Zastąpiona przez D-23/D-25 | 2026-11-28 | Odpowiedź na Q-10 |
| D-17 | Uruchamianie | Jak wystawiamy webhooki dla telefonii i ElevenLabs? → Własna odpowiedź: nie rozumiem | Zastąpiona przez D-23/D-25 | 2026-11-28 | Odpowiedź na Q-11 |
| D-18 | Architektura | Układ repozytorium SimplyBot → Monorepo: `services/bot-core`, `services/mock-bank`, `voice/elevenlabs`, `voice/native`: uv workspace, wspólny docker-compose, konfiguracja agenta EL jako kod. | Przyjęta | 2026-11-28 | Odpowiedź na Q-12 |
| D-19 | NLU | Router zapytań w SimplyBot a router w Raggerze → Własna odpowiedź: SimplyBot ma wysyłać zapytanie, grupę lub grupy z których chce uzyskać dokumenty. A potem przetwarza informacje pozyskane z Raggera | Przyjęta | 2026-11-28 | Odpowiedź na Q-14 |
| D-20 | Głos | Framework Track B (native) → Własna odpowiedź: nie rozumiem, Track B to czysty elevenlabs i budowanie tam całości | Zastąpiona przez D-23/D-25 | 2026-11-28 | Odpowiedź na Q-07 |
| D-21 | Głos | STT i TTS dla Track B (bez ElevenLabs) → Własna odpowiedź: ElevenLabs | Zastąpiona przez D-23/D-25 | 2026-11-28 | Odpowiedź na Q-08 |
| D-22 | Jakość | Ewaluacja i obserwowalność rozmów → Langfuse lokalnie + symulowany rozmówca: te same scenariusze na obu trackach, metryki z trace'ów. | Przyjęta | 2026-11-28 | Odpowiedź na Q-13 |
| D-23 | Tracki | **Doprecyzowanie D-03:** Track A = własny stos (SimplyBot bot-core + Ragger + benchmarki, ElevenLabs tylko jako STT/TTS); Track B = wszystko zbudowane w ElevenLabs Agents, bez naszych serwisów. Zastępuje D-16, D-20, D-21 | Przyjęta | 2026-11-28 | Doprecyzowanie właściciela |
| D-24 | Głos | Track A: rozmowa przez przycisk „Zadzwoń” w przeglądarce; mowa przez API ElevenLabs (STT + TTS), logika, RAG i routing nasze | Przyjęta | 2026-11-28 | Porównanie A/B dotyczy logiki, nie głosu |
| D-25 | Track B | Wszystko, co da się wyklikać w ElevenLabs: Knowledge Base z dokumentami (RAG EL), prompt, workflows, system tools, data collection, ewaluacja; akcje bankowe symulowane w EL (code tools lub prompt). Brak webhooków do naszych serwisów, więc nie potrzeba tunelu (zamyka Q-11) | Przyjęta | 2026-11-28 | Doprecyzowanie właściciela |
| D-26 | NLU | Basal i klasyfikator LLM liczą intencję równolegle; w MVP obie decyzje trafiają do logów i ewaluacji, a rolę każdego ustalamy po pomiarach. Rozmiar Basal (1.5B / 4.5B / 11B) wybiera benchmark na Macu | Przyjęta | 2026-11-28 | Doprecyzowanie D-11 |
| D-27 | Generowanie | **Korekta D-13:** Basal nie generuje tekstu (zwraca tylko decyzje), więc odpowiedzi bot-core generuje Gemini Flash przez OpenRouter; Basal tylko do decyzji (intencja, routing, sprawdzenia) | Przyjęta | 2026-11-28 | Wynika z dokumentacji Basal |
| D-28 | Bezpieczeństwo | Bez weryfikacji dzwoniącego (D-15): w UI wybór „dzwonię jako” spośród fikcyjnych klientów mock-banku, a flowy działają na tym kliencie. D-05 (nigdy PIN/hasło) obowiązuje dalej | Przyjęta | 2026-11-28 | Doprecyzowanie D-15 |
| D-29 | Integracja | SimplyBot wysyła do Raggera zapytanie i grupę/grupy dokumentów, a odpowiedź przetwarza sam; Ragger stosuje własny router (zastępuje pomysł z `query_class`) | Przyjęta | 2026-11-28 | Doprecyzowanie D-19 |
| D-30 | NLU | Zamiast lokalnego Basal (nie odpalamy na Macu): **Jev przez OpenRouter Decisions API** (`typesafe/jev-1.14`, `choice` z prawdopodobieństwami) liczy intencję równolegle z klasyfikatorem LLM (zmienia D-26) | Zastąpiona przez Q-15 | 2026-11-28 | Ta sama warstwa decyzyjna co w Raggerze (Ragger D-37); jakość dla PL do zmierzenia |
| D-31 | Basal | Na start budujemy bez Basal (warstwa decyzyjna przez API, Jev w OpenRouterze). Basal lokalnie sprawdzimy później jako osobny eksperyment: porównanie z Jev na tych samych przypadkach (trafność, latencja na Macu, obciążenie) | Przyjęta | 2026-11-28 | Decyzja właściciela |
| D-32 | NLU | Który model decyzyjny liczy intencję równolegle z LLM? → `nace-ai/drex-max`, jak w Raggerze: jeden model decyzyjny w obu projektach, jedna integracja. | Przyjęta | 2026-11-28 | Odpowiedź na Q-15 |
| D-33 | Dialog | Jak zaczyna się rozmowa? → Własna odpowiedź: bot pyta w czym może pomóc | Przyjęta | 2026-11-28 | Odpowiedź na Q-16 |
| D-34 | Dane | Ilu fikcyjnych klientów w mock-banku? → Generator wielu losowych klientów: realistyczniej, trudniej o powtarzalne scenariusze. | Przyjęta | 2026-11-28 | Odpowiedź na Q-17 |
| D-35 | Głos | Cel latencji w Track A → Bez celu w MVP: mierzymy i porównujemy z Track B w raporcie. | Przyjęta | 2026-11-28 | Odpowiedź na Q-18 |
| D-36 | Głos | Przerywanie bota (barge-in) w MVP? → Tak, w MVP: inaczej porównanie z Track B jest nieuczciwe. | Przyjęta | 2026-11-28 | Odpowiedź na Q-19 |
| D-37 | Dialog | Co się dzieje przy eskalacji do konsultanta? → Własna odpowiedź: zakończenie rozmowy i zalogowanie do washboardu rozmów dla admina | Przyjęta | 2026-11-28 | Odpowiedź na Q-20 |
| D-38 | NLU | Kiedy bot pyta Raggera? → Własna odpowiedź: na razie wszystkie | Przyjęta | 2026-11-28 | Odpowiedź na Q-21 |
| D-39 | Integracja | Raggerowe `/answer` czy `/search` dla bota? → `/search` + odpowiedź w bot-core: jeden styl bota, więcej logiki u nas. | Przyjęta | 2026-11-28 | Odpowiedź na Q-22 |
| D-40 | NLU | LLM i Drex Max różnią się co do intencji — kto wygrywa? → Własna odpowiedź: na razie llm | Przyjęta | 2026-11-28 | Odpowiedź na Q-23 |
| D-41 | Track B | Dokumenty w Knowledge Base ElevenLabs (Track B) → Ręczne wgrywanie w panelu ElevenLabs: zgodnie z „wyklikać”, ryzyko rozjazdu dokumentów. | Przyjęta | 2026-11-28 | Odpowiedź na Q-24 |
| D-42 | Ewaluacja | Ile scenariuszy w ewaluacji A vs B? → Własna odpowiedź: brak informacji, na razie zajmujemy się trackiem a | Przyjęta | 2026-11-28 | Odpowiedź na Q-25 |
| D-43 | Priorytet | **Najpierw Track A.** Track B (ElevenLabs) zaczynamy po MVP Track A; plan ewaluacji A vs B ustalimy później. Zmienia D-09 („oba równolegle”) | Przyjęta | 2026-11-28 | Odpowiedź na Q-25 |
| D-44 | Ragger w bot-core | Bot-core woła Raggera `/search` przy każdej wypowiedzi (na razie wszystkie) i sam generuje odpowiedź własnym promptem; `/answer` Raggera nie jest używane przez bota | Przyjęta | 2026-11-28 | Odpowiedzi na Q-21, Q-22 i Ragger Q-30; zakres „wszystkie” w Q-26 |
| D-45 | Ustawienia bota | SimplyBot ma stronę ustawień: głos ElevenLabs, tempo mowy, sposób generowania odpowiedzi i własny prompt (szczegóły w Q-28) | Przyjęta | 2026-11-28 | Odpowiedź na Ragger Q-30 |
| D-46 | Eskalacja | Eskalacja kończy rozmowę i zapisuje ją w dashboardzie rozmów dla admina (powód, podsumowanie, transkrypt) | Przyjęta | 2026-11-28 | Odpowiedź na Q-20 |
| D-47 | Intencja | Przy rozbieżności decyduje klasyfikator LLM; Drex Max tylko w logach i porównaniu | Przyjęta | 2026-11-28 | Odpowiedź na Q-23 |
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
| D-72 | Nagrania | Nagrania audio i transkrypty bez retencji (zostają, dopóki nie usuniesz); odtwarzanie w podglądzie rozmowy | Przyjęta | 2026-11-28 | Odpowiedź na Q-39 |
| D-73 | Kanały | Rozmowy tekstowe i głosowe to osobne rozmowy, oznaczone kanałem w podglądzie | Przyjęta | 2026-11-28 | Odpowiedź na Q-40 |
| D-74 | Akcje | 30 akcji startowych w `docs/actions.md` (9 w P0: zastrzeżenie i blokada karty, saldo, ostatnie transakcje, odblokowanie dostępu, link resetu hasła, oszustwo, podejrzana transakcja, konsultant); potwierdzenie przed każdą zmianą stanu | Do potwierdzenia | 2026-11-28 | Odpowiedź na Q-37; lista do Twojej weryfikacji |
| D-75 | Akcje na SQL | Akcje wykonuje mock-bank (FastAPI + SQLite) przez **gotowe narzędzia z parametryzowanymi zapytaniami**; LLM nigdy nie pisze SQL, tylko wybiera narzędzie i parametry. Bot-core sprawdza właściciela obiektu (persona) i potwierdzenie przed wywołaniem; każda akcja trafia do `audit_log` z identyfikatorem rozmowy. Schemat tabel w `docs/actions.md`. Track B: dane w code tools, bez naszej bazy | Przyjęta | 2026-11-28 | Akceptacja właściciela |
