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
- Status: Otwarte

**Biznes:** Pierwsze sekundy decydują o wrażeniu z pokazu. W banku bot zwykle się przedstawia, mówi, że rozmowa jest nagrywana, i pyta, w czym może pomóc.

**Technika:** Wybór „dzwonię jako” (fikcyjny klient) jest przed kliknięciem „Zadzwoń”, więc bot zna klienta od początku. Powitanie to stała fraza, bez LLM, więc nie ma opóźnienia.

1. **Wybór klienta przed połączeniem → stałe powitanie z imieniem + informacja o nagrywaniu + „w czym mogę pomóc?” (rekomendowane)**
2. **Powitanie bez imienia** — bot pyta, z kim rozmawia, a klient mówi imię.
3. **Bez powitania** — bot czeka, aż klient zacznie.

**Odpowiedź:** —

## Q-17 · Ilu fikcyjnych klientów w mock-banku?
- Zakres: MVP
- Obszar: Dane
- Status: Otwarte

**Biznes:** Klienci to persony do pokazu i scenariuszy ewaluacji: ktoś z zablokowaną kartą, ktoś z kredytem, ktoś z podejrzaną transakcją.

**Technika:** Dane w SQLite mock-banku generowane z pliku seed. Te same dane trafiają do code tools w Track B, żeby oba tracki działały na identycznych danych.

1. **3–5 person z różnymi sytuacjami, wspólny seed dla A i B (rekomendowane)**
2. **1 klient demo** — najprościej, mniej scenariuszy.
3. **Generator wielu losowych klientów** — realistyczniej, trudniej o powtarzalne scenariusze.

**Odpowiedź:** —

## Q-18 · Cel latencji w Track A
- Zakres: MVP
- Obszar: Głos
- Status: Otwarte

**Biznes:** Cisza po wypowiedzi klienta odbiera rozmowie naturalność. Powyżej ok. 1,5 s rozmowa zaczyna brzmieć jak z automatem.

**Technika:** Etapy: koniec wypowiedzi → STT → klasyfikacja (LLM ‖ Drex Max) → ewentualnie Ragger (Drex Max + Cohere + LLM) → TTS. Ścieżka z Raggerem jest najdłuższa, dlatego frazy wypełniające (VA-06).

1. **< 1,5 s dla flow, < 3 s z Raggerem + fraza wypełniająca (rekomendowane)**
2. **< 1 s zawsze** — ambitnie; wymaga skrótów (np. pominięcia Drex Max w rozmowie).
3. **Bez celu w MVP** — mierzymy i porównujemy z Track B w raporcie.

**Odpowiedź:** —

## Q-19 · Przerywanie bota (barge-in) w MVP?
- Zakres: MVP
- Obszar: Głos
- Status: Otwarte

**Biznes:** Klient często wchodzi w słowo („nie, nie, chodzi o kartę kredytową”). Bez przerywania musi czekać do końca wypowiedzi bota.

**Technika:** Wymaga wykrywania mowy w czasie odtwarzania TTS, natychmiastowego zatrzymania audio i anulowania bieżącej odpowiedzi. W Track B ElevenLabs ma to wbudowane.

1. **Tak, w MVP (rekomendowane)** — inaczej porównanie z Track B jest nieuczciwe.
2. **P1** — najpierw działająca rozmowa turami.
3. **Przycisk „przerwij”** — zamiast wykrywania mowy.

**Odpowiedź:** —

## Q-20 · Co się dzieje przy eskalacji do konsultanta?
- Zakres: MVP
- Obszar: Dialog
- Status: Otwarte

**Biznes:** Nie ma telefonii ani prawdziwego konsultanta. Na pokazie trzeba jednak pokazać, że bot wie, kiedy oddać rozmowę, i co przekazuje dalej.

**Technika:** Bot kończy swoją część i generuje podsumowanie (intencja, co ustalono, dlaczego eskalacja). UI pokazuje je jako „przekazano konsultantowi”. Opcjonalnie konsola, w której Ty odpisujesz jako konsultant.

1. **Komunikat + podsumowanie dla konsultanta w UI, rozmowa się kończy (rekomendowane)**
2. **Konsola konsultanta** — przejmujesz rozmowę tekstowo, bot milknie.
3. **Tylko komunikat** — bez podsumowania.

**Odpowiedź:** —

## Q-21 · Kiedy bot pyta Raggera?
- Zakres: MVP
- Obszar: NLU
- Status: Otwarte

**Biznes:** „RAG tylko wtedy, kiedy musi” (D-04). Są jednak pytania, które nie pasują do żadnej intencji, a odpowiedź może być w dokumentach.

**Technika:** Intencje wiedzowe P0 (`fees_question`, `login_problem`, `pin_change`…) zawsze idą do Raggera. Dla intencji `unclear` / niskiej pewności Ragger może być próbą przed dopytaniem. Router Raggera sam odmówi przy pytaniach spoza dokumentów.

1. **Intencje wiedzowe + fallback przy niskiej pewności (raz), potem dopytanie (rekomendowane)**
2. **Tylko intencje wiedzowe** — wszystko inne to dopytanie lub eskalacja.
3. **Każda wypowiedź bez akcji idzie do Raggera** — najprościej, więcej zbędnych wywołań.

**Odpowiedź:** —

## Q-22 · Raggerowe `/answer` czy `/search` dla bota?
- Zakres: MVP
- Obszar: Integracja
- Status: Otwarte

**Biznes:** Od tego zależy, kto „mówi” wiedzą: Ragger (ten sam prompt i cytaty co w playgroundzie) czy bot-core (spójny styl rozmowy, ale druga generacja).

**Technika:** `/answer` ze `style=voice` (Ragger Q-30) to jedno wywołanie LLM dla wiedzy. `/search` + generacja w bot-core daje pełną kontrolę nad stylem i kontekstem rozmowy, ale dokłada wywołanie i duplikuje logikę „nie wiem”.

1. **`/answer` ze `style=voice` i historią rozmowy (rekomendowane)** — Ragger odpowiada krótko, bot-core tylko wkleja odpowiedź w rozmowę.
2. **`/search` + odpowiedź w bot-core** — jeden styl bota, więcej logiki u nas.
3. **Oba do porównania w raporcie**

**Odpowiedź:** —

## Q-23 · LLM i Drex Max różnią się co do intencji — kto wygrywa?
- Zakres: MVP
- Obszar: NLU
- Status: Otwarte

**Biznes:** Liczymy intencję równolegle (D-26, D-32). Gdy wyniki są różne, bot musi zachować się przewidywalnie, a pomyłka przy akcji (np. blokadzie karty) kosztuje.

**Technika:** Obie decyzje mają pewność. Możliwe reguły: LLM decyduje, a Drex Max tylko w logach (MVP do pomiaru); zgodne → działaj, rozbieżne → dopytaj; albo wygrywa wyższa pewność.

1. **Zgodne → działaj; rozbieżne → dopytanie z dwiema opcjami; akcje zawsze z potwierdzeniem (rekomendowane)**
2. **LLM decyduje, Drex Max tylko w logach i raporcie**
3. **Wyższa pewność wygrywa**

**Odpowiedź:** —

## Q-24 · Dokumenty w Knowledge Base ElevenLabs (Track B)
- Zakres: MVP
- Obszar: Track B
- Status: Otwarte

**Biznes:** Porównanie A vs B jest uczciwe tylko na tych samych dokumentach. Przy podmianie dokumentu w Raggerze KB w ElevenLabs też musi się zmienić.

**Technika:** ElevenLabs ma API do Knowledge Base. Skrypt może wysyłać do KB te same pliki co do Raggera (np. z jednej grupy), zamiast wgrywać je ręcznie w panelu.

1. **Skrypt synchronizacji: grupa Raggera → KB ElevenLabs (rekomendowane)**
2. **Ręczne wgrywanie w panelu ElevenLabs** — zgodnie z „wyklikać”, ryzyko rozjazdu dokumentów.
3. **Inny, mniejszy zestaw dokumentów w Track B**

**Odpowiedź:** —

## Q-25 · Ile scenariuszy w ewaluacji A vs B?
- Zakres: MVP
- Obszar: Ewaluacja
- Status: Otwarte

**Biznes:** Raport ma pokazać różnice wiarygodnie, ale symulacje kosztują (minuty głosu w ElevenLabs, wywołania LLM).

**Technika:** Symulowany rozmówca (LLM) przechodzi scenariusz na obu trackach. Najtańszy wariant puszcza Track A tekstowo przez bot-core, a głos tylko na podzbiorze.

1. **~30 scenariuszy (15 intencji P0 × 2 warianty), głos na 10 (rekomendowane)**
2. **15 scenariuszy, wszystkie głosem**
3. **50+ scenariuszy tekstowo, głos tylko demonstracyjnie**

**Odpowiedź:** —
