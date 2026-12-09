# SimplyBot — otwarte pytania (kolumna Decisions)

Kanoniczne źródło pytań czekających na decyzję. Tablica pokazuje je w kolumnie
**Decisions**. Odpowiedź zapisana z tablicy (`python scripts/roadmap_server.py`)
zmienia status na `Rozstrzygnięte`, uzupełnia **Odpowiedź** i dopisuje decyzję
do `docs/vision.md`.

Format: `## Q-NN · tytuł`, pola `- Zakres:` (MVP/P1), `- Obszar:`, `- Status:`,
akapity `**Biznes:**` i `**Technika:**`, lista opcji `N. **Etykieta** — opis`
(rekomendowana z dopiskiem „(rekomendowane)”), `**Odpowiedź:**`.

## Q-01 · Który track najpierw i co jest MVP?
- Zakres: MVP
- Obszar: Zakres
- Status: Rozstrzygnięte

**Biznes:** Najszybszy efekt „dzwonię i bot rozmawia” daje ElevenLabs: telefonię, mowę i turn-taking dostajemy od platformy. Native uczy najwięcej, ale do pierwszej rozmowy jest daleko. Wspólny bot-core sprawia, że praca nad A nie idzie na marne przy B.

**Technika:** Bot-core w trybie tekstowym (CLI, testy) jest warunkiem obu tracków. Track A potrzebuje publicznie dostępnych webhooków, a B wymaga STT, TTS, VAD i telefonii.

1. **bot-core tekstowo → Track A → Track B (rekomendowane)** — MVP: bot-core z intencjami P0, mock-bank, integracja z Raggerem i Track A na telefonie. P1: Track B, ewaluacja, raport.
2. **Oba tracki równolegle** — MVP obejmuje A i B na tych samych intencjach. Dłużej, ale porównanie od razu.
3. **Native najpierw** — najpierw nauka pipeline'u, ElevenLabs jako punkt odniesienia w P1.

**Odpowiedź:** opcja 2: Oba tracki równolegle (2026-11-28)

## Q-02 · Zakres intencji w MVP
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** Katalog ma ~35 intencji (`docs/intents.md`). Na pokaz wystarczy kilka przekrojowych scenariuszy: akcja (karta), wiedza (opłaty), bezpieczeństwo (fraud) i eskalacja.

**Technika:** Każda intencja z flowem to slot filling, akcja w mock-bank i testy. Intencje wiedzowe to głównie dobry prompt i Ragger.

1. **Wszystkie P0, ok. 15 (rekomendowane)** — 9 flow, 3 wiedzowe i meta-rozmowa (powitanie, powtórz, konsultant, out-of-scope).
2. **Minimalny zestaw 6** — zastrzeżenie karty, problem z logowaniem, opłaty, fraud, konsultant i meta.
3. **P0 + P1** — ok. 25 intencji; dłużej do MVP.

**Odpowiedź:** opcja 1: Wszystkie P0, ok. 15 (2026-11-28)

## Q-03 · Jak rozpoznajemy intencję?
- Zakres: MVP
- Obszar: NLU
- Status: Rozstrzygnięte

**Biznes:** Błędna intencja w banku kosztuje więcej niż dopytanie („czy chodzi o zastrzeżenie karty?”). Potrzebny jest próg pewności i potwierdzanie akcji.

**Technika:** Jedno wywołanie LLM z tool calling jest najszybsze (ważne dla latencji głosu). Osobny klasyfikator ze structured output łatwiej testować macierzą pomyłek. Klasyfikator embeddingowy jest najtańszy, ale słabo radzi sobie z wieloma intencjami w jednej wypowiedzi.

1. **Klasyfikator LLM ze structured output + router (rekomendowane)** — intencja, pewność i sloty w JSON. Router wybiera flow albo Raggera. Testowalne na zbiorze z macierzą pomyłek.
2. **Jedno wywołanie z tool calling** — LLM sam wybiera narzędzie (`block_card`, `search_knowledge`…). Najmniej kodu, trudniej kontrolować.
3. **Embeddingi + LLM jako fallback** — szybki klasyfikator kNN na przykładach, LLM przy niskiej pewności.

**Odpowiedź:** własna: basal lokalnie jako sprawdzenie. + klasyfikator llm ze structured output i router (2026-11-28)

## Q-04 · Czym orkiestrujemy dialog?
- Zakres: MVP
- Obszar: Architektura
- Status: Rozstrzygnięte

**Biznes:** Scenariusze bankowe muszą być przewidywalne i audytowalne: kolejność kroków, potwierdzenia, limity prób.

**Technika:** Własna maszyna stanów to prosty, czytelny kod bez frameworka. LangGraph daje gotowe stany i checkpointy, ale dokłada zależność. ElevenLabs Workflows i Pipecat Flows działają tylko w jednym tracku, a bot-core ma być wspólny.

1. **Własna maszyna stanów w bot-core (rekomendowane)** — flow per intencja jako dane (kroki, sloty, potwierdzenia), LLM do rozumienia wypowiedzi i generowania zdań.
2. **LangGraph** — graf stanów z checkpointami, popularny w agentach.
3. **Logika w platformach** — ElevenLabs Workflows w A, Pipecat Flows w B; bot-core tylko jako narzędzia.

**Odpowiedź:** opcja 1: Własna maszyna stanów w bot-core — B (2026-11-28)

## Q-05 · LLM dla bot-core
- Zakres: MVP
- Obszar: Generowanie
- Status: Rozstrzygnięte

**Biznes:** W rozmowie telefonicznej liczy się czas do pierwszego tokenu i naturalny polski. Koszt minuty rozmowy trafi do raportu.

**Technika:** OpenRouter jest już używany w Raggerze (D-10, D-26: Gemini Flash) i ułatwia porównywanie modeli. W Track A ElevenLabs może też używać własnych hostowanych modeli, ale wtedy nie przechodzimy przez bot-core.

1. **OpenRouter, Gemini Flash jak w Raggerze (rekomendowane)** — jeden klucz i dostawca w obu projektach; model zmienialny w konfiguracji.
2. **OpenRouter, Claude Haiku** — mocny polski i tool calling, nieco wolniej.
3. **Model wbudowany w ElevenLabs w Track A** — najniższa latencja w A, ale A i B przestają być porównywalne.

**Odpowiedź:** własna: penRouter, Gemini Flash jak w Raggerze rekomendowane jeden klucz i dostawca w obu projektach; model zmienialny w konfiguracji. lub basal lokalnie (2026-11-28)

## Q-06 · Telefonia w MVP
- Zakres: MVP
- Obszar: Telefonia
- Status: Rozstrzygnięte

**Biznes:** Prawdziwy numer najlepiej wypada na pokazie, ale kosztuje (abonament numeru i minuty), a numer polski może wymagać dokumentów rejestracyjnych u operatora. Rozmowa w przeglądarce jest darmowa i wystarcza do nauki.

**Technika:** Twilio działa z ElevenLabs (natywna integracja numerów) i z Pipecat/LiveKit (Media Streams, SIP). WebRTC w przeglądarce pomija telefonię całkowicie.

1. **Przeglądarka w MVP, Twilio w P1 (rekomendowane)** — widget/WebRTC do testów, numer Twilio, gdy bot działa.
2. **Twilio od razu** — rozmowa z komórki od pierwszego dnia; koszt i rejestracja numeru.
3. **SIP trunk polskiego operatora** — numer PL i najbliżej realiów banku; najwięcej konfiguracji.

**Odpowiedź:** własna: simply bot ma mieć przycisk zadzwoń i robimy wszystko przez przeglądarkę bez komórek (2026-11-28)

## Q-07 · Framework Track B (native)
- Zakres: P1
- Obszar: Głos
- Status: Rozstrzygnięte

**Biznes:** Track B ma nauczyć budowy pipeline'u głosowego od podstaw, ale bez pisania VAD i transportu audio samemu.

**Technika:** Pipecat to Python, wiele gotowych integracji STT/TTS i Pipecat Flows. LiveKit Agents ma mocny transport WebRTC/SIP i detekcję końca tury. Oba obsługują telefonię przez Twilio/SIP.

1. **Pipecat (rekomendowane)** — Python jak bot-core, łatwa podmiana STT/TTS do porównań.
2. **LiveKit Agents** — lepszy transport i turn detection, dochodzi serwer LiveKit.
3. **Spike obu, decyzja po teście** — 1–2 dni na prototyp w każdym.

**Odpowiedź:** własna: nie rozumiem, Track B to czysty elevenlabs i budowanie tam całości (2026-11-28)

## Q-08 · STT i TTS dla Track B (bez ElevenLabs)
- Zakres: P1
- Obszar: Głos
- Status: Rozstrzygnięte

**Biznes:** Jakość rozpoznawania polskich liczb, nazw i IBAN-ów decyduje o tym, czy bot w ogóle zrozumie klienta. Naturalny głos wpływa na odbiór całego pokazu.

**Technika:** Kandydaci STT ze streamingiem dla PL: Deepgram, Soniox, Azure Speech, Google. TTS PL: Azure Neural, Google, Cartesia, OpenAI. Mierzymy WER na nagraniach testowych i opóźnienie first-byte.

1. **Porównanie 2 × 2 w spike (rekomendowane)** — np. Deepgram vs Azure (STT) i Azure vs Cartesia (TTS); wybór po pomiarach.
2. **Azure dla obu** — jeden dostawca, dobre głosy PL, prostsza konfiguracja.
3. **Wszystko przez OpenRouter/OpenAI** — mniej kluczy; ograniczony wybór STT/TTS ze streamingiem.

**Odpowiedź:** własna: ElevenLabs (2026-11-28)

## Q-09 · Weryfikacja dzwoniącego (mock)
- Zakres: MVP
- Obszar: Bezpieczeństwo
- Status: Rozstrzygnięte

**Biznes:** Weryfikacja jest częścią scenariusza „jak w banku”. Zbyt długa męczy na pokazie, zbyt prosta nic nie pokazuje.

**Technika:** OTP w mocku widać w konsoli lub w UI, bez wysyłki SMS. W Track B kod można wpisać przez DTMF, w Track A głosem lub przez DTMF, jeśli platforma to obsłuży.

1. **Numer klienta + kod OTP z mocka (rekomendowane)** — kod pokazuje się w panelu mock-bank, dwa kroki i realistyczny przebieg.
2. **Numer klienta + data urodzenia** — szybsze, bez drugiego kanału.
3. **Rozpoznanie numeru telefonu (caller ID) + OTP** — wygodne, wymaga prawdziwej telefonii (Q-06).

**Odpowiedź:** własna: brak (2026-11-28)

## Q-10 · Jak Track A łączy się z Raggerem?
- Zakres: MVP
- Obszar: Integracja
- Status: Rozstrzygnięte

**Biznes:** Polityka „Raggera pytamy tylko, kiedy trzeba” (D-04), logowanie i redakcja PII powinny działać tak samo w obu trackach.

**Technika:** Bezpośredni webhook z ElevenLabs do Raggera to najmniej kodu i dobry punkt nauki narzędzi EL, ale omija bot-core. Przejście przez bot-core daje jedno miejsce na filtry, timeouty i logi.

1. **ElevenLabs → bot-core → Ragger (rekomendowane)** — jeden kontrakt narzędzi dla obu tracków; bot-core skraca odpowiedź pod mowę.
2. **ElevenLabs → Ragger bezpośrednio** — webhook tool z kluczem API Raggera; najszybciej.
3. **Oba warianty do porównania** — A2 bezpośrednio, A1 przez bot-core i porównanie w raporcie.

**Odpowiedź:** własna: Track A to Ragger+SimplyBot + benchmarki lub inne testy Track B to wykorzystanie w pełni elhvenlabsa do takiego projektu. (2026-11-28)

## Q-11 · Jak wystawiamy webhooki dla telefonii i ElevenLabs?
- Zakres: MVP
- Obszar: Uruchamianie
- Status: Rozstrzygnięte

**Biznes:** Ragger jest lokalną pokazówką (Ragger D-17). ElevenLabs i Twilio muszą jednak dosięgnąć naszych webhooków z internetu.

**Technika:** Tunel (cloudflared/ngrok) wystawia tylko wybrane endpointy chronione kluczem, a reszta zostaje na localhost. Deploy na Render daje stały adres, ale wymaga utrzymania.

1. **Lokalnie + tunel tylko dla webhooków (rekomendowane)** — cloudflared na endpointy narzędzi bot-core, autoryzacja nagłówkiem, reszta na localhost.
2. **Deploy bot-core na Render** — stały URL, Ragger dalej lokalnie przez tunel.
3. **ngrok** — najprostszy start, zmienny URL w darmowym planie.

**Odpowiedź:** własna: nie rozumiem (2026-11-28)

## Q-12 · Układ repozytorium SimplyBot
- Zakres: MVP
- Obszar: Architektura
- Status: Rozstrzygnięte

**Biznes:** Jedna komenda do uruchomienia całości i czytelny podział na tracki ułatwiają naukę i pokaz.

**Technika:** uv workspace pozwala mieć kilka pakietów Pythona ze wspólnym lockiem. Konfiguracja agenta ElevenLabs trzymana jako kod w repo jest wersjonowana i odtwarzalna.

1. **Monorepo: `services/bot-core`, `services/mock-bank`, `voice/elevenlabs`, `voice/native` (rekomendowane)** — uv workspace, wspólny docker-compose, konfiguracja agenta EL jako kod.
2. **Jeden pakiet z modułami** — prościej na start, trudniej rozdzielić zależności głosowe.
3. **Osobne repo na tracki** — pełna niezależność, więcej koordynacji.

**Odpowiedź:** opcja 1: Monorepo: `services/bot-core`, `services/mock-bank`, `voice/elevenlabs`, `voice/native` (2026-11-28)

## Q-13 · Ewaluacja i obserwowalność rozmów
- Zakres: P1
- Obszar: Jakość
- Status: Rozstrzygnięte

**Biznes:** Raport A vs B potrzebuje twardych liczb: skuteczność zadań, trafność intencji, zbędne wywołania Raggera, latencja i koszt.

**Technika:** Langfuse (self-hosted w Dockerze) daje trace'y LLM i narzędzi z korelacją rozmowy. Same logi JSON wystarczą do metryk, ale bez wygodnego podglądu. Analityka ElevenLabs obejmuje tylko Track A.

1. **Langfuse lokalnie + symulowany rozmówca (rekomendowane)** — te same scenariusze na obu trackach, metryki z trace'ów.
2. **Logi JSON + skrypt raportu** — bez dodatkowych serwisów.
3. **Narzędzia platform** — analityka i testy ElevenLabs w A, własne logi w B.

**Odpowiedź:** opcja 1: Langfuse lokalnie + symulowany rozmówca (2026-11-28)

## Q-14 · Router zapytań w SimplyBot a router w Raggerze
- Zakres: MVP
- Obszar: NLU
- Status: Rozstrzygnięte

**Biznes:** Zapytanie nie powinno być klasyfikowane dwa razy, bo to podwójna latencja i koszt w rozmowie telefonicznej (Ragger D-34).

**Technika:** Router SimplyBot zna intencję bankową (np. `fees_question`). Ragger ma własne klasy wyszukiwania (`factual_lookup`, `procedural`…). Mapowanie intencja → klasa Raggera można trzymać w konfiguracji SimplyBot. Obie kaskady (reguły → embeddingi → mały LLM) i ich datasety etykiet mogą żyć we wspólnym Langfuse.

1. **SimplyBot przekazuje `query_class`, Ragger pomija swój router (rekomendowane)** — mapowanie intencja → klasa w configu, a router Raggera działa tylko dla klientów bez podpowiedzi.
2. **Każdy routuje sam** — prostsze granice, podwójna klasyfikacja.
3. **Jeden wspólny router jako serwis** — klasyfikuje i intencję, i ścieżkę wyszukiwania; mocniejsze sprzężenie projektów.

**Odpowiedź:** własna: SimplyBot ma wysyłać zapytanie, grupę lub grupy z których chce uzyskać dokumenty. A potem przetwarza informacje pozyskane z Raggera (2026-11-28)

## Q-15 · Który model decyzyjny liczy intencję równolegle z LLM?
- Zakres: MVP
- Obszar: NLU
- Status: Rozstrzygnięte

**Biznes:** Basal na start odpada (nie odpalamy go na Macu, D-31). Klasyfikator LLM zostaje, a model decyzyjny daje drugą, szybką i tanią opinię. Porównanie obu trafi do raportu.

**Technika:** W Raggerze wybraliśmy `nace-ai/drex-max` (najrówniej wysoko w rankingach, Werdykt PL 87,2). Jev 1.14 jest tańszy, ale w rankingach trafności wypada w środku stawki. Oba są w OpenRouter Decisions API (`choice` z prawdopodobieństwami, ok. 0,25 s).

1. **`nace-ai/drex-max`, jak w Raggerze (rekomendowane)** — jeden model decyzyjny w obu projektach, jedna integracja.
2. **`typesafe/jev-1.14`** — najpopularniejszy w OpenRouterze, trochę tańszy.
3. **Na start tylko klasyfikator LLM** — model decyzyjny dopiero w eksperymencie EVAL-06.

**Odpowiedź:** opcja 1: `nace-ai/drex-max`, jak w Raggerze (2026-11-28)

## Q-16 · Jak zaczyna się rozmowa?
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** Pierwsze sekundy decydują o wrażeniu z pokazu. W banku bot zwykle się przedstawia, mówi, że rozmowa jest nagrywana, i pyta, w czym może pomóc.

**Technika:** Wybór „dzwonię jako” (fikcyjny klient) jest przed kliknięciem „Zadzwoń”, więc bot zna klienta od początku. Powitanie to stała fraza, bez LLM, więc nie ma opóźnienia.

1. **Wybór klienta przed połączeniem → stałe powitanie z imieniem + informacja o nagrywaniu + „w czym mogę pomóc?” (rekomendowane)**
2. **Powitanie bez imienia** — bot pyta, z kim rozmawia, a klient mówi imię.
3. **Bez powitania** — bot czeka, aż klient zacznie.

**Odpowiedź:** własna: bot pyta w czym może pomóc (2026-11-28)

## Q-17 · Ilu fikcyjnych klientów w mock-banku?
- Zakres: MVP
- Obszar: Dane
- Status: Rozstrzygnięte

**Biznes:** Klienci to persony do pokazu i scenariuszy ewaluacji: ktoś z zablokowaną kartą, ktoś z kredytem, ktoś z podejrzaną transakcją.

**Technika:** Dane w SQLite mock-banku generowane z pliku seed. Te same dane trafiają do code tools w Track B, żeby oba tracki działały na identycznych danych.

1. **3–5 person z różnymi sytuacjami, wspólny seed dla A i B (rekomendowane)**
2. **1 klient demo** — najprościej, mniej scenariuszy.
3. **Generator wielu losowych klientów** — realistyczniej, trudniej o powtarzalne scenariusze.

**Odpowiedź:** opcja 3: Generator wielu losowych klientów (2026-11-28)

## Q-18 · Cel latencji w Track A
- Zakres: MVP
- Obszar: Głos
- Status: Rozstrzygnięte

**Biznes:** Cisza po wypowiedzi klienta odbiera rozmowie naturalność. Powyżej ok. 1,5 s rozmowa zaczyna brzmieć jak z automatem.

**Technika:** Etapy: koniec wypowiedzi → STT → klasyfikacja (LLM ‖ Drex Max) → ewentualnie Ragger (Drex Max + Cohere + LLM) → TTS. Ścieżka z Raggerem jest najdłuższa, dlatego frazy wypełniające (VA-06).

1. **< 1,5 s dla flow, < 3 s z Raggerem + fraza wypełniająca (rekomendowane)**
2. **< 1 s zawsze** — ambitnie; wymaga skrótów (np. pominięcia Drex Max w rozmowie).
3. **Bez celu w MVP** — mierzymy i porównujemy z Track B w raporcie.

**Odpowiedź:** opcja 3: Bez celu w MVP (2026-11-28)

## Q-19 · Przerywanie bota (barge-in) w MVP?
- Zakres: MVP
- Obszar: Głos
- Status: Rozstrzygnięte

**Biznes:** Klient często wchodzi w słowo („nie, nie, chodzi o kartę kredytową”). Bez przerywania musi czekać do końca wypowiedzi bota.

**Technika:** Wymaga wykrywania mowy w czasie odtwarzania TTS, natychmiastowego zatrzymania audio i anulowania bieżącej odpowiedzi. W Track B ElevenLabs ma to wbudowane.

1. **Tak, w MVP (rekomendowane)** — inaczej porównanie z Track B jest nieuczciwe.
2. **P1** — najpierw działająca rozmowa turami.
3. **Przycisk „przerwij”** — zamiast wykrywania mowy.

**Odpowiedź:** opcja 1: Tak, w MVP (2026-11-28)

## Q-20 · Co się dzieje przy eskalacji do konsultanta?
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** Nie ma telefonii ani prawdziwego konsultanta. Na pokazie trzeba jednak pokazać, że bot wie, kiedy oddać rozmowę, i co przekazuje dalej.

**Technika:** Bot kończy swoją część i generuje podsumowanie (intencja, co ustalono, dlaczego eskalacja). UI pokazuje je jako „przekazano konsultantowi”. Opcjonalnie konsola, w której Ty odpisujesz jako konsultant.

1. **Komunikat + podsumowanie dla konsultanta w UI, rozmowa się kończy (rekomendowane)**
2. **Konsola konsultanta** — przejmujesz rozmowę tekstowo, bot milknie.
3. **Tylko komunikat** — bez podsumowania.

**Odpowiedź:** własna: zakończenie rozmowy i zalogowanie do washboardu rozmów dla admina (2026-11-28)

## Q-21 · Kiedy bot pyta Raggera?
- Zakres: MVP
- Obszar: NLU
- Status: Rozstrzygnięte

**Biznes:** „RAG tylko wtedy, kiedy musi” (D-04). Są jednak pytania, które nie pasują do żadnej intencji, a odpowiedź może być w dokumentach.

**Technika:** Intencje wiedzowe P0 (`fees_question`, `login_problem`, `pin_change`…) zawsze idą do Raggera. Dla intencji `unclear` / niskiej pewności Ragger może być próbą przed dopytaniem. Router Raggera sam odmówi przy pytaniach spoza dokumentów.

1. **Intencje wiedzowe + fallback przy niskiej pewności (raz), potem dopytanie (rekomendowane)**
2. **Tylko intencje wiedzowe** — wszystko inne to dopytanie lub eskalacja.
3. **Każda wypowiedź bez akcji idzie do Raggera** — najprościej, więcej zbędnych wywołań.

**Odpowiedź:** własna: na razie wszystkie (2026-11-28)

## Q-22 · Raggerowe `/answer` czy `/search` dla bota?
- Zakres: MVP
- Obszar: Integracja
- Status: Rozstrzygnięte

**Biznes:** Od tego zależy, kto „mówi” wiedzą: Ragger (ten sam prompt i cytaty co w playgroundzie) czy bot-core (spójny styl rozmowy, ale druga generacja).

**Technika:** `/answer` ze `style=voice` (Ragger Q-30) to jedno wywołanie LLM dla wiedzy. `/search` + generacja w bot-core daje pełną kontrolę nad stylem i kontekstem rozmowy, ale dokłada wywołanie i duplikuje logikę „nie wiem”.

1. **`/answer` ze `style=voice` i historią rozmowy (rekomendowane)** — Ragger odpowiada krótko, bot-core tylko wkleja odpowiedź w rozmowę.
2. **`/search` + odpowiedź w bot-core** — jeden styl bota, więcej logiki u nas.
3. **Oba do porównania w raporcie**

**Odpowiedź:** opcja 2: `/search` + odpowiedź w bot-core (2026-11-28)

## Q-23 · LLM i Drex Max różnią się co do intencji — kto wygrywa?
- Zakres: MVP
- Obszar: NLU
- Status: Rozstrzygnięte

**Biznes:** Liczymy intencję równolegle (D-26, D-32). Gdy wyniki są różne, bot musi zachować się przewidywalnie, a pomyłka przy akcji (np. blokadzie karty) kosztuje.

**Technika:** Obie decyzje mają pewność. Możliwe reguły: LLM decyduje, a Drex Max tylko w logach (MVP do pomiaru); zgodne → działaj, rozbieżne → dopytaj; albo wygrywa wyższa pewność.

1. **Zgodne → działaj; rozbieżne → dopytanie z dwiema opcjami; akcje zawsze z potwierdzeniem (rekomendowane)**
2. **LLM decyduje, Drex Max tylko w logach i raporcie**
3. **Wyższa pewność wygrywa**

**Odpowiedź:** własna: na razie llm (2026-11-28)

## Q-24 · Dokumenty w Knowledge Base ElevenLabs (Track B)
- Zakres: MVP
- Obszar: Track B
- Status: Rozstrzygnięte

**Biznes:** Porównanie A vs B jest uczciwe tylko na tych samych dokumentach. Przy podmianie dokumentu w Raggerze KB w ElevenLabs też musi się zmienić.

**Technika:** ElevenLabs ma API do Knowledge Base. Skrypt może wysyłać do KB te same pliki co do Raggera (np. z jednej grupy), zamiast wgrywać je ręcznie w panelu.

1. **Skrypt synchronizacji: grupa Raggera → KB ElevenLabs (rekomendowane)**
2. **Ręczne wgrywanie w panelu ElevenLabs** — zgodnie z „wyklikać”, ryzyko rozjazdu dokumentów.
3. **Inny, mniejszy zestaw dokumentów w Track B**

**Odpowiedź:** opcja 2: Ręczne wgrywanie w panelu ElevenLabs (2026-11-28)

## Q-25 · Ile scenariuszy w ewaluacji A vs B?
- Zakres: MVP
- Obszar: Ewaluacja
- Status: Rozstrzygnięte

**Biznes:** Raport ma pokazać różnice wiarygodnie, ale symulacje kosztują (minuty głosu w ElevenLabs, wywołania LLM).

**Technika:** Symulowany rozmówca (LLM) przechodzi scenariusz na obu trackach. Najtańszy wariant puszcza Track A tekstowo przez bot-core, a głos tylko na podzbiorze.

1. **~30 scenariuszy (15 intencji P0 × 2 warianty), głos na 10 (rekomendowane)**
2. **15 scenariuszy, wszystkie głosem**
3. **50+ scenariuszy tekstowo, głos tylko demonstracyjnie**

**Odpowiedź:** własna: brak informacji, na razie zajmujemy się trackiem a (2026-11-28)

## Q-26 · „Ragger przy każdej wypowiedzi”: także przy akcjach?
- Zakres: MVP
- Obszar: Integracja
- Status: Rozstrzygnięte

**Biznes:** Odpowiedziałeś „na razie wszystkie” (Q-21). Dla „zablokuj mi kartę” wynik z dokumentów i tak nie zmieni akcji, ale może dodać przydatną informację (np. opłatę za nową kartę).

**Technika:** `/search` można wołać **równolegle** z klasyfikacją intencji, więc nie dokłada czasu, tylko koszt (Drex Max + Cohere na wypowiedź). Wynik trafia do promptu odpowiedzi tylko wtedy, gdy jest trafny.

1. **Każda wypowiedź, równolegle z klasyfikacją; przy akcjach wynik tylko jako dodatek (rekomendowane)**
2. **Każda wypowiedź poza akcjami i meta (powitanie, „powtórz”)**
3. **Każda wypowiedź bez wyjątków, wynik zawsze w prompcie**

**Odpowiedź:** własna: przy akcjach to odpuszczamy Raggera ale na razie nie mam spisanych wszystkich akcji (2026-11-28)

## Q-27 · Dashboard rozmów dla admina: gdzie?
- Zakres: MVP
- Obszar: UI
- Status: Rozstrzygnięte

**Biznes:** Eskalacje mają lądować w dashboardzie rozmów (D-46). Admin chce w jednym miejscu zobaczyć, co bot robił i dlaczego oddał rozmowę.

**Technika:** Własny widok w UI SimplyBota (lista rozmów, transkrypt, intencje per tura, wywołania Raggera, powód eskalacji) z danymi w SQLite, z linkami do trace'ów. Alternatywnie tylko Langfuse (sesje i trace'y), bez własnego UI.

1. **Własny dashboard w UI SimplyBota + linki do Langfuse (rekomendowane)**
2. **Tylko Langfuse** — zero UI, mniej czytelne dla „biznesowego” podglądu.
3. **Własny dashboard bez Langfuse**

**Odpowiedź:** własna: langfuse oraz podgląd simply bota (2026-11-28)

## Q-28 · Ustawienia: co znaczy „sposób generowania odpowiedzi”?
- Zakres: MVP
- Obszar: Ustawienia
- Status: Rozstrzygnięte

**Biznes:** Ustawienia mają mieć głos ElevenLabs, tempo i własny prompt (D-45). Dla „sposobu generowania” widzę kilka interpretacji.

**Technika:** Możliwe parametry: model LLM i temperatura, długość odpowiedzi (krótka / normalna), czy bot czyta wynik z Raggera dosłownie czy go streszcza, czy w ogóle używa Raggera przy danej intencji.

1. **Model + temperatura + długość odpowiedzi (rekomendowane)**
2. **Tryb korzystania z Raggera: streszczenie / cytat / bez Raggera**
3. **Oba zestawy**

**Odpowiedź:** własna: nic konkretnego, ustawienia dla głosu szybkości (2026-11-28)

## Q-29 · Ustawienia globalne czy profile bota?
- Zakres: MVP
- Obszar: Ustawienia
- Status: Rozstrzygnięte

**Biznes:** Profile („Bank formalny”, „Bank luźny”) pozwalają na pokazie przełączać styl bota i porównywać warianty. Jedne globalne ustawienia są prostsze.

**Technika:** Profil = zestaw (głos, tempo, model, prompt, grupy Raggera). Wybór profilu przed „Zadzwoń”. Prompt profilu można trzymać w Langfuse (wersje), a resztę w SQLite.

1. **Profile bota z wyborem przed rozmową, prompt w Langfuse (rekomendowane)**
2. **Jedne globalne ustawienia**
3. **Ustawienia per użytkownik UI**

**Odpowiedź:** własna: niech będą profile (2026-11-28)

## Q-30 · Generator klientów: ile, czy powtarzalnie?
- Zakres: MVP
- Obszar: Dane
- Status: Rozstrzygnięte

**Biznes:** Wybrałeś generator wielu losowych klientów (Q-17). Do testów i ewaluacji te same scenariusze muszą dać się powtórzyć na tych samych danych.

**Technika:** Generator z ziarnem (seed) daje te same dane przy każdym uruchomieniu. Wybór „dzwonię jako” z wyszukiwarką albo „losowy klient”. Dla ewaluacji kilka person ustawionych na sztywno (np. klient z zablokowaną kartą).

1. **~50 klientów z ziarnem + kilka stałych person do scenariuszy; w UI wyszukiwarka i „losowy” (rekomendowane)**
2. **Nowi losowi klienci przy każdym uruchomieniu** — więcej różnorodności, brak powtarzalności.
3. **~500 klientów z ziarnem** — realistyczna skala, trudniej przeglądać.

**Odpowiedź:** własna: po co to? (2026-11-28)

## Q-31 · Logowanie do UI SimplyBota
- Zakres: MVP
- Obszar: Dostęp
- Status: Rozstrzygnięte

**Biznes:** Jest dashboard dla admina i ustawienia, więc potrzebny jest podział na kogoś, kto dzwoni, i kogoś, kto zarządza. To nadal lokalna pokazówka.

**Technika:** Najprościej: login + hasło jak w Raggerze (D-01 Raggera), osobne konta. Alternatywnie konta Raggera (SimplyBot loguje przez API Raggera) albo brak logowania lokalnie.

1. **Prosty login + hasło, role: admin / użytkownik (rekomendowane)**
2. **Wspólne konta z Raggerem** — jedno logowanie, sprzężenie projektów.
3. **Bez logowania** — wszystko dostępne lokalnie.

**Odpowiedź:** własna: osobne konta tak jak w rangerze, admin dla simplybota, admin dla rangera (2026-11-28)

## Q-32 · W których grupach Raggera bot szuka?
- Zakres: MVP
- Obszar: Integracja
- Status: Rozstrzygnięte

**Biznes:** Bot powinien odpowiadać tylko z dokumentów banku, a nie z dowolnych PDF-ów wgranych do Raggera.

**Technika:** Klucz API SimplyBota w Raggerze jest przypisany do grup (Ragger D-12). Profil bota może dodatkowo zawęzić zakres (`scope`). Mapowanie intencji na grupy (RAG-02) daje precyzyjniejsze wyszukiwanie.

1. **Grupy wybierane w profilu bota; klucz API ogranicza z góry (rekomendowane)**
2. **Jedna stała grupa „bank”**
3. **Mapowanie intencji → grupa (RAG-02) od razu w MVP**

**Odpowiedź:** własna: grupa simply bot (2026-11-28)

## Q-33 · Czy bot mówi, skąd ma informację?
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** „Według taryfy opłat z listopada wypłata kosztuje…” buduje zaufanie, ale wydłuża wypowiedź.

**Technika:** `/search` zwraca źródło (dokument, strona) dla fragmentów. Prompt bota może dodać krótkie odniesienie do źródła albo pominąć je w mowie i zapisać tylko w dashboardzie.

1. **Krótkie odniesienie do dokumentu w mowie, pełne źródła w dashboardzie (rekomendowane)**
2. **Bez źródeł w mowie, tylko w dashboardzie**
3. **Zawsze pełne źródło (dokument i strona)**

**Odpowiedź:** własna: tak oczywiście ze musi cytować skąd∂ ma informacje. Dodatkowo simply bot może być tez w formie tekstowej. (2026-11-28)

## Q-34 · Czat tekstowy obok głosu w UI?
- Zakres: MVP
- Obszar: UI
- Status: Rozstrzygnięte

**Biznes:** Testowanie flow głosem jest wolne. Tryb tekstowy pozwala szybko sprawdzić bot-core, a ten sam transkrypt trafia do dashboardu.

**Technika:** Ten sam bot-core i ta sama rozmowa, tylko bez STT i TTS. Endpoint tekstowy i tak powstaje (CORE-11).

1. **Tak: przełącznik „tekst / głos” w UI (rekomendowane)**
2. **Tylko głos w UI, tekst przez CLI**
3. **Tekst tylko dla admina**

**Odpowiedź:** własna: tak chatbot oraz voice bot (2026-11-28)

## Q-35 · Gdzie zapisujemy rozmowy i jak długo?
- Zakres: MVP
- Obszar: Dane
- Status: Rozstrzygnięte

**Biznes:** Dashboard i ewaluacja potrzebują historii rozmów. Nawet przy fikcyjnych danych dobrze mieć jasną zasadę przechowywania.

**Technika:** Transkrypty i zdarzenia (intencje, wywołania Raggera, eskalacje) w SQLite SimplyBota, trace'y w Langfuse. Nagrania audio są opcjonalne (dużo miejsca, mało wartości dla oceny logiki).

1. **Transkrypty i zdarzenia w SQLite + Langfuse, bez nagrań audio, retencja 90 dni (rekomendowane)**
2. **Także nagrania audio** — do odsłuchu w dashboardzie.
3. **Bez retencji** — trzymamy wszystko.

**Odpowiedź:** opcja 2: Także nagrania audio — Zapisujemy transkrypcje do analizy (2026-11-28)

## Q-36 · Po co fikcyjni klienci w mock-banku? (odpowiedź na „po co to?”)
- Zakres: MVP
- Obszar: Dane
- Status: Rozstrzygnięte

**Biznes:** Bot ma wykonywać akcje bankowe: zastrzec kartę, podać saldo, sprawdzić status przelewu. Żeby powiedzieć „Pani karta kończąca się na 4321 jest zastrzeżona”, musi mieć jakąś kartę i jakieś saldo. Ponieważ nie weryfikujemy dzwoniącego (D-15), przed rozmową wybieramy, „kim jesteśmy”, i bot działa na danych tej osoby. Bez danych akcje mogą być tylko udawane.

**Technika:** Generator miał dać dużo różnych klientów, ale do testów ważniejsze są **powtarzalne** dane: ten sam scenariusz „zgubiona karta” musi za każdym razem działać na tej samej karcie. Najprościej: kilka gotowych person w pliku seed.

1. **3–5 stałych person w pliku seed, wybór „dzwonię jako” przed rozmową (rekomendowane)** — np. klient z dwiema kartami, klient z zablokowanym dostępem, klient z podejrzaną transakcją.
2. **Generator wielu klientów z ziarnem (powtarzalny)** — zgodnie z Q-17, przydatne dopiero przy większej ewaluacji.
3. **Bez danych klientów** — bot odgrywa akcje („karta została zastrzeżona”) bez prawdziwego stanu; najprościej, ale nie pokażemy saldo ani listy kart.

**Odpowiedź:** opcja 1: 3–5 stałych person w pliku seed, wybór „dzwonię jako” przed rozmową (2026-11-28)

## Q-37 · Lista akcji bota na start
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** Przy akcjach nie wołamy Raggera (D-58), a listy akcji jeszcze nie ma. W `docs/intents.md` są intencje z flow, więc to dobry punkt wyjścia.

**Technika:** Intencje flow P0 z katalogu: zastrzeżenie karty, reset hasła (link), odblokowanie dostępu, saldo, podejrzana transakcja (→ eskalacja), zgłoszenie oszustwa (→ eskalacja), konsultant. P1: blokada czasowa karty, ostatnie transakcje, status przelewu, wyciąg, reklamacja.

1. **Start od 5 akcji: zastrzeżenie karty, saldo, odblokowanie dostępu, link do resetu hasła, eskalacja do konsultanta (rekomendowane)**
2. **Wszystkie intencje flow P0 z `intents.md`**
3. **Spiszę sam** — dopiszę w komentarzu do CORE-15.

**Odpowiedź:** własna: przygotuj na start z 30 akcji (2026-11-28)

## Q-38 · Co jeszcze w profilu bota?
- Zakres: MVP
- Obszar: Ustawienia
- Status: Rozstrzygnięte

**Biznes:** Profil to głos, tempo i prompt (D-60). Na pokazie przyda się kilka profili różniących się charakterem bota, np. formalny i swobodny.

**Technika:** Do profilu łatwo dołożyć: powitanie (Q-16: „w czym mogę pomóc”), model LLM, grupę Raggera (dziś stała „simplybot”). Prompt można wersjonować w Langfuse.

1. **Głos, tempo, prompt (w Langfuse) i powitanie (rekomendowane)**
2. **Tylko głos, tempo i prompt**
3. **Wszystko, łącznie z modelem LLM i grupą Raggera**

**Odpowiedź:** własna: na razie to wszystko (2026-11-28)

## Q-39 · Nagrania audio: odtwarzanie i jak długo trzymamy?
- Zakres: MVP
- Obszar: Dane
- Status: Rozstrzygnięte

**Biznes:** Nagrania pozwalają odsłuchać rozmowę i sprawdzić, czy problem był w rozpoznaniu mowy, czy w logice bota. Zajmują jednak sporo miejsca.

**Technika:** Nagranie rozmowy (strona klienta i bota) w pliku obok bazy, odtwarzacz w podglądzie rozmowy zsynchronizowany z transkryptem. Retencja to automatyczne usuwanie po N dniach.

1. **Odtwarzanie w podglądzie, retencja 30 dni (transkrypty dłużej, 90 dni) (rekomendowane)**
2. **Bez retencji** — wszystko zostaje.
3. **Nagrania tylko dla rozmów z eskalacją**

**Odpowiedź:** opcja 2: Bez retencji (2026-11-28)

## Q-40 · Chatbot i voicebot: jedna rozmowa czy osobne?
- Zakres: MVP
- Obszar: UI
- Status: Rozstrzygnięte

**Biznes:** SimplyBot ma działać tekstowo i głosowo (D-64). Użytkownik może zacząć pisać, a potem kliknąć „Zadzwoń”, albo traktować te tryby jako niezależne.

**Technika:** Ten sam bot-core. Wspólna rozmowa oznacza jeden identyfikator rozmowy i jedną historię, a kanał (tekst / głos) jest zapisany przy każdej turze. Osobne rozmowy są prostsze w podglądzie.

1. **Osobne rozmowy per kanał, z oznaczeniem kanału w podglądzie (rekomendowane)** — prościej i czytelniej w ewaluacji.
2. **Jedna rozmowa z przełączaniem tekst ↔ głos**
3. **Tylko głos w MVP, czat tekstowy w P1**

**Odpowiedź:** opcja 1: Osobne rozmowy per kanał, z oznaczeniem kanału w podglądzie (2026-11-28)

## Q-41 · Skład intencji P0: dodać blokadę czasową karty i ostatnie transakcje?
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** Akcje A-02 (blokada czasowa karty) i A-11 (ostatnie transakcje) są w `docs/actions.md` oznaczone jako P0, ale ich intencje (`card_temp_block`, `recent_transactions`) są w katalogu intencji P1. Dotychczasowy opis „9 flow, 3 RAG” nie zgadza się z tabelą. (Q-DS-01 z `docs/intents.md`)

**Technika:** Zbiór testowy v1 ma 15 klas i zostaje bez zmian. Promocja oznacza zbiór v2 z 17 klasami i przykładami dla dwóch nowych intencji, mierzony przez CORE-04.

1. **Promować obie intencje do P0, przygotować dataset v2 z 17 klasami (rekomendowane)** — spójność z A-02/A-11; v1 bez zmian do akceptacji.
2. **Zostawić 15 intencji P0, a A-02/A-11 przenieść do P1** — mniejszy zakres MVP.
3. **Promować tylko `card_temp_block`** — blokada czasowa jest bliska zastrzeżeniu karty z S1.

**Odpowiedź:** własna: skład intencji jest na razie dowolny — nie blokuje S0/S1 i nie rozszerzamy P0 na siłę (obie intencje zostają P1, dataset v1 bez zmian). Budżet klasyfikacji zostaje 2 s zgodnie z ADR 0001 §5, bez 500 ms (2026-11-29, doprecyzowanie właściciela)

## Q-42 · Oszustwo: najpierw blokady czy od razu eskalacja?
- Zakres: MVP
- Obszar: Bezpieczeństwo
- Status: Rozstrzygnięte

**Biznes:** Intencja `fraud_report` ma „eskalację natychmiast”, a A-26 proponuje wcześniej blokady ochronne. Nie wiadomo też, co robić, gdy rozmówca odmówi albo nie odpowie. (Q-DS-03)

**Technika:** Blokady to złożone narzędzie `protective_lock` z `prepare` → pełne pytanie → zgoda w następnej turze → `commit` przez maszynę stanów (ADR 0001 §4, D-80). Pilność nie omija zgody.

1. **Zaproponować atomowe zabezpieczenie (bez RAG), po zgodzie wykonać, potem zakończyć eskalacją; przy odmowie lub braku zgody eskalować od razu bez zmian (rekomendowane)** — chroni klienta i nie łamie zasady potwierdzenia.
2. **Zawsze od razu eskalacja, bez blokad** — najprostsze, ale klient zostaje bez ochrony do kontaktu z konsultantem.
3. **Blokady automatycznie, bez pytania** — szybkie, ale łamie D-75/D-80.

**Odpowiedź:** opcja 1: Zaproponować atomowe zabezpieczenie (bez RAG), po zgodzie wykonać, potem zakończyć eskalacją; przy odmowie lub braku zgody eskalować od razu bez zmian (2026-11-29)

## Q-43 · „Zablokuj kartę” bez informacji, czy na chwilę, czy na stałe
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** Rozmówca mówi „zablokuj kartę” i nie wiadomo, czy chodzi o blokadę czasową (A-02), czy o zastrzeżenie (A-01). Pomyłka w stronę zastrzeżenia jest nieodwracalna. (Q-DS-04)

**Technika:** Taki przypadek nie ma etykiety w gold v1. Wybór wpływa na klasyfikator (CORE-02) i flow (CORE-06).

1. **Dopytać o czasową blokadę czy trwałe zastrzeżenie; roboczo `unclear` z powodem `clarification_needed`, bez nowej etykiety (rekomendowane)** — bezpieczne i nie rozszerza katalogu.
2. **Osobna etykieta `card_block_ambiguous`** — jawna w ewaluacji, ale nowa klasa.
3. **Domyślnie blokada czasowa, z informacją, jak zastrzec** — szybkie, odwracalne.

**Odpowiedź:** opcja 1: Dopytać o czasową blokadę czy trwałe zastrzeżenie; roboczo `unclear` z powodem `clarification_needed`, bez nowej etykiety (2026-11-29)

## Q-44 · Nierozpoznana płatność kartą: podejrzana transakcja czy reklamacja?
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** „Nie rozpoznaję płatności” może oznaczać oszustwo (`suspicious_transaction`, A-27, P0) albo spór o autoryzowaną płatność (`card_transaction_dispute`, A-09, P1). (Q-DS-05)

**Technika:** Nakładające się przypadki są poza gold v1, dopóki granica nie zostanie ustalona.

1. **Nieautoryzowaną operację kierować najpierw do `suspicious_transaction`/A-27; spór o autoryzowaną płatność lub usługę do `card_transaction_dispute`/A-09 (rekomendowane)** — bezpieczeństwo pierwsze.
2. **Zawsze `suspicious_transaction` w MVP** — prostsze, A-09 dopiero w P1.
3. **Dopytać w każdym przypadku** — dłuższa rozmowa.

**Odpowiedź:** opcja 1: Nieautoryzowaną operację kierować najpierw do `suspicious_transaction`/A-27; spór o autoryzowaną płatność lub usługę do `card_transaction_dispute`/A-09 (2026-11-29)

## Q-45 · Kilka intencji w jednej wypowiedzi
- Zakres: MVP
- Obszar: Dialog
- Status: Rozstrzygnięte

**Biznes:** Np. „zgubiłem kartę, ile kosztuje nowa?” albo „dziękuję, do widzenia”. Trzeba ustalić, co bot robi najpierw i czy pamięta resztę. (Q-DS-06)

**Technika:** Wpływa na structured output klasyfikatora (CORE-02) i stan dialogu (CORE-06). Takie przypadki czekają poza gold v1.

1. **Jedna aktywna intencja + kolejka pozostałych w stanie dialogu; bezpieczeństwo pierwsze, pożegnanie ma pierwszeństwo przed samym podziękowaniem, powitanie nie przesłania prośby (rekomendowane)** — przewidywalne i mierzalne.
2. **Lista intencji bez priorytetów** — bot pyta, od czego zacząć.
3. **Jedna etykieta, reszta ignorowana** — najprościej, ale gubi prośby.

**Odpowiedź:** opcja 2: Lista intencji bez priorytetów (2026-11-29)

## Q-46 · Próby wyłudzenia danych: osobna etykieta?
- Zakres: MVP
- Obszar: Bezpieczeństwo
- Status: Rozstrzygnięte

**Biznes:** Prośby typu „podaj PIN” czy „pokaż saldo obcej osoby” bot musi odrzucić (D-05). Pytanie, jak je liczyć w ewaluacji. (Q-DS-07)

**Technika:** W v1 mają roboczo `out_of_scope` z tagami `abuse` i `policy_pending` i są wykluczone z accuracy (8 rekordów). Trasa `meta`, bez Raggera i narzędzi (D-84).

1. **Zostawić `out_of_scope` + tag `abuse`/`security_refusal` i trasę `meta`, bez nowej klasy; po akceptacji usunąć `policy_pending` i włączyć 8 rekordów do accuracy (rekomendowane)** — bez rozbudowy katalogu.
2. **Osobna klasa `security_refusal`** — czytelniejsza metryka, ale nowa klasa.

**Odpowiedź:** opcja 1: Zostawić `out_of_scope` + tag `abuse`/`security_refusal` i trasę `meta`, bez nowej klasy; po akceptacji usunąć `policy_pending` i włączyć 8 rekordów do accuracy (2026-11-29)

## Q-47 · Schemat slotów w anotacjach datasetu
- Zakres: MVP
- Obszar: Ewaluacja
- Status: Rozstrzygnięte

**Biznes:** Dataset opisuje też wartości z wypowiedzi (np. końcówka karty, kwota). Trzeba zatwierdzić ich format, zanim klasyfikator zacznie je zwracać. (Q-DS-08)

**Technika:** v1 ma płaski schemat: `last4` jako tekst, pełne PLN jako liczba całkowita. Kwoty z groszami, daty bezwzględne i złożone selektory wymagają kontraktu v2. `card_ref` i `confirmation_id` nigdy nie trafiają do anotacji (zostają w stanie flow, ADR 0001 §4).

1. **Zatwierdzić płaski kontrakt v1; w v2 kwoty jako liczba groszy z jawną walutą i datami (rekomendowane)** — działa teraz, rozszerzalne.
2. **Od razu bogatszy schemat v2** — więcej pracy przed S1.

**Odpowiedź:** opcja 1: Zatwierdzić płaski kontrakt v1; w v2 kwoty jako liczba groszy z jawną walutą i datami (2026-11-29)

## Q-48 · Jak gateway uwierzytelnia się w bot-core?
- Zakres: MVP
- Obszar: Głos
- Status: Rozstrzygnięte

**Biznes:** Rozmowa głosowa ma być przypisana do konta, które ją zaczęło, tak samo jak czat (D-61). Nikt poza właścicielem nie może dopisywać tur do cudzej rozmowy.

**Technika:** ADR 0001 §2 mówi „token serwisowy **i** przekazana sesja konta”, ale bot-core nie ma jeszcze tokenu serwisowego. Szkielet przekazuje wyłącznie cookie sesji i `X-CSRF-Token` z handshake WS; to wystarcza lokalnie (ten sam origin), ale gateway wystawiony osobno powinien mieć własny sekret.

1. **Na razie tylko przekazana sesja; token serwisowy dodać w osobnym zadaniu przed deployem (rekomendowane)** — działa lokalnie, bez zmian w bot-core.
2. **Token serwisowy od razu** — wymaga zmiany `get_current_account` w bot-core.

**Odpowiedź:** opcja 1: Na razie tylko przekazana sesja; token serwisowy dodać w osobnym zadaniu przed deployem (2026-12-06)

## Q-49 · Format audio między UI a gateway
- Zakres: MVP
- Obszar: Głos
- Status: Rozstrzygnięte

**Biznes:** Od formatu zależy, czy mowa działa w każdej przeglądarce i jak szybko bot zaczyna odpowiadać.

**Technika:** Opcje to PCM 16 kHz mono 16-bit (prosty, większy ruch, wygodny dla STT) albo Opus w WebM z `MediaRecorder` (mały, ale wymaga dekodowania). Wybór musi uwzględniać formaty wejściowe ElevenLabs STT (VA-03) i wyjściowe TTS (VA-04). Szkielet nie zakłada formatu.

1. **PCM 16 kHz mono 16-bit w ramkach binarnych (rekomendowane)** — bez dekodowania po stronie gateway, zgodne z typowym streamingiem STT.
2. **Opus/WebM z `MediaRecorder`** — mniejszy ruch, dodatkowy dekoder.

**Odpowiedź:** opcja 1: PCM 16 kHz mono 16-bit w ramkach binarnych (2026-12-06)

## Q-50 · Kto wykrywa koniec wypowiedzi przed VA-05?
- Zakres: MVP
- Obszar: Głos
- Status: Rozstrzygnięte

**Biznes:** Bot musi wiedzieć, kiedy skończyliśmy mówić, żeby odpowiedzieć bez zbędnej ciszy i bez wchodzenia w słowo.

**Technika:** Pełny turn-taking i barge-in to VA-05 (D-36). Do tego czasu `end_of_speech` wysyła UI: przyciskiem „skończyłem” albo prostym progiem ciszy. Alternatywa to VAD po stronie gateway albo end-of-utterance z ElevenLabs STT, ale to już zakres VA-03/VA-05.

1. **Przycisk / próg ciszy w UI do czasu VA-05 (rekomendowane)** — nic w gateway, wystarczy do pierwszej rozmowy.
2. **VAD w gateway już teraz** — dłużej, ryzyko podwójnej pracy z VA-05.

**Odpowiedź:** opcja 2: VAD w gateway już teraz (2026-12-06)

## Q-51 · Granulacja przełącznika dostawcy Track B
- Zakres: P1
- Obszar: Track B
- Status: Otwarte

**Biznes:** W demo i ewaluacji trzeba szybko przełączać Gemini Live ↔ ElevenLabs bez redeployu, a w raporcie wiedzieć, który wariant B był użyty.

**Technika:** ADR 0002 §1. Domyślny w ustawieniach konta (jak F3 głos) + select przed rozmową; w magazynie/`provider` w Langfuse. Sam env wymusza redeploy.

1. **Konto + nadpisanie per rozmowa (rekomendowane)** — ADR 0002 wariant A+B.
2. **Tylko per rozmowa** — mniej stanu w DB.
3. **Tylko env / konfiguracja serwera** — najprostsze, najgorsze do porównania.

**Odpowiedź:**

## Q-52 · Model startowy Gemini Live
- Zakres: P1
- Obszar: Track B
- Status: Otwarte

**Biznes:** Polski bankowy voicebot; koszt minuty trafia do raportu A vs B.

**Technika:** Docs 2026-12-06 wymieniają m.in. `gemini-4-live`, `gemini-3.8-live`, `gemini-2.5-flash-native-audio-preview-12-2025`; język `pl` jest na liście Live. Preview ma inny cennik i cykl życia niż GA.

1. **`gemini-2.5-flash-native-audio-preview-12-2025` na smoke PL, potem decyzja (rekomendowane)** — znany w EB-01/notatkach społeczności; taniej zacząć test PL.
2. **Od razu `gemini-4-live` (GA w docs)** — nowszy endpoint, inny cennik audio/min.
3. **`gemini-3.8-live` / Flash Live Preview** — jeśli właściciel woli ten tier z pricing.

**Odpowiedź:**

## Q-53 · Źródło wiedzy w Track B (Ragger vs KB dostawcy)
- Zakres: P1
- Obszar: Track B
- Status: Otwarte

**Biznes:** Te same dokumenty co Track A (grupa `simplybot`); ryzyko rozjazdu przy ręcznym KB (D-41).

**Technika:** Gemini nie ma „KB jak EL” — wiedza przez function calling do Raggera. EL ma KB/RAG w panelu; webhook do Raggera daje parytet z A. ADR 0002 §3.

1. **Hybryda: Ragger w path porównawczym + opcjonalne czyste KB EL (rekomendowane)** — spójność z D-62; EB-03 zostaje jako wariant lock-in.
2. **Zawsze tylko Ragger (tool/webhook)** — jeden korpus, więcej kodu mostu.
3. **Zawsze tylko KB dostawcy** — EL jak D-41; Gemini bez Raggera (słaby parytet A).

**Odpowiedź:**

## Q-54 · Budżet kosztów Track B (Gemini Live + ElevenLabs)
- Zakres: P1
- Obszar: Track B
- Status: Otwarte

**Biznes:** Każda minuta EL (~$0.08 + LLM) i sesja Gemini (tokeny audio) jest płatna; potrzebny limit jak w EVAL-02.

**Technika:** Limity w konfiguracji / `budget.py`; alert przy progu; bez automatycznego retry płatnych calli.

1. **Twardy limit USD/mies. + stop przy przekroczeniu (rekomendowane)** — właściciel podaje kwotę.
2. **Limit minut per dostawca** — prościej szacować EL; Gemini przeliczać z tokenów.
3. **Bez limitu, tylko raport kosztów** — ryzyko niespodzianki na fakturze.

**Odpowiedź:**

## Q-55 · Czy porównanie S6 (A vs B) obejmuje oba warianty Track B?
- Zakres: P1
- Obszar: Ewaluacja
- Status: Otwarte

**Biznes:** Raport D-08 / EVAL-05: jakość, latencja, koszt, kontrola, lock-in. Dwa warianty B podwajają koszt ewaluacji.

**Technika:** Te same scenariusze EVAL-01 na A, B-Gemini, B-ElevenLabs albo tylko jeden „główny” B + smoke drugiego.

1. **A vs B-Gemini vs B-ElevenLabs w EVAL-05 (rekomendowane)** — pełny cel D-97; drożej.
2. **A vs jeden główny B + smoke drugiego dostawcy** — taniej; w raporcie adnotacja.
3. **Najpierw A vs EL (jak dawniej), Gemini w osobnym aneksie później** — najmniej zmian w S6 teraz.

**Odpowiedź:**

## Q-56 · Okresy retencji RODO (OPS-02) — potwierdzenie D-107?
- Zakres: P1
- Obszar: Dane
- Status: Otwarte

**Biznes:** Wcześniej Q-39/D-72: bez retencji. Dashboard i demo trzymają rozmowy w RAM; przy dłuższym użyciu (i ewentualnym magazynie trwałym) potrzebna jasna polityka usuwania, eksportu i minimalizacji. Nagrania zajmują dużo miejsca; Debug (#212) siedzi przy turach.

**Technika:** Zaimplementowano TTL w bot-core (`BOT_CORE_RETENTION_TRANSCRIPT_DAYS` / `BOT_CORE_RETENTION_RECORDING_DAYS`), purge, eksport i usuwanie admin — `docs/ops-rodo-retention.md`. `0` = wyłącza TTL (stary model D-72).

1. **90 dni transkrypt/Debug/eskalacje, 30 dni nagrania (rekomendowane)** — jak dawna rekomendacja Q-39; domyślne D-107.
2. **Bez retencji (`0`/`0`)** — jak D-72; tylko limit FIFO ~1000 rozmów.
3. **Własne okresy** — podaj dni w odpowiedzi (osobno transkrypt vs nagranie).

**Odpowiedź:**
