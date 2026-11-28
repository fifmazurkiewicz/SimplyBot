# Frame — SH-03: cel ćwiczenia i kryteria sukcesu

Change-id: `sh-03-04-frame-adr` · data: 2026-11-28 · właściciel: Filip ·
źródła: `docs/vision.md` (D-01…D-75), `docs/roadmap.md`, `docs/actions.md`,
docs Raggera (tylko odczyt). Graft niedostępny (`graft check` → `Permission
denied`), orientacja przez `rg` i dokumenty.

## Obserwowany problem

Właściciel chce **nauczyć się narzędzi voicebotowych** i mieć pokazówkę.
Bez porównania dwóch podejść nie wiadomo, ile kosztuje (czas, pieniądze,
kontrola) zbudowanie bota rozmów na własnym stosie, a ile na platformie
(ElevenLabs Agents). Stary prototyp SimplyBot (czat RAG na langchain 0.0.x,
Qdrant, Streamlit) nie nadaje się ani do jednego, ani do drugiego: miesza RAG,
głos i logikę w jednym `main.py`, nie ma intencji, flowów ani pomiarów.

## Kogo dotyczy

- **Właściciel** jako budujący i oceniający (jedyny realny użytkownik, lokalnie).
- **Rozmówca** w pokazie: klient fikcyjnego banku mówiący swobodnie po polsku,
  w przeglądarce (D-14), tekstem lub głosem (D-64).
- **Admin SimplyBota**: przegląda rozmowy, eskalacje, nagrania (D-46, D-59).
- Systemy: bot-core, voice gateway (Track A), mock-bank, Ragger (osobne repo),
  ElevenLabs (STT/TTS w A, całość w B), OpenRouter, Langfuse.

## Ograniczenia (z decyzji, nie nowe)

- Dane wyłącznie fikcyjne; persona = stan danych, nie scenariusz (D-06, D-71).
- Bez weryfikacji dzwoniącego; „dzwonię jako” w UI (D-15, D-28).
- Nigdy PIN/hasło/CVV/pełny numer karty (D-05).
- Akcje wyłącznie przez gotowe narzędzia, potwierdzenie przed zmianą stanu,
  `audit_log` (D-75).
- Wiedza wyłącznie z Raggera `/search`, grupa „simplybot”; odpowiedź generuje
  bot-core (D-39, D-44, D-62); przy akcjach bez Raggera (D-58).
- Najpierw Track A, Track B po MVP A (D-43). Bez celu latencji w MVP (D-35).
- Repo Raggera jest poza zakresem zmian SimplyBota.

## Kryteria sukcesu — MVP Track A

Każde kryterium jest obserwowalne w rozmowie, w logu albo w ewaluacji.

| # | Kryterium | Jak sprawdzamy | Źródło |
|---|---|---|---|
| S-1 | Intencje P0 (~15, lista z CORE-01) obsłużone end-to-end tekstem i głosem przez „Zadzwoń” w przeglądarce | Każdy scenariusz EVAL-01 dla intencji P0 kończy się oczekiwanym wynikiem (akcja w `audit_log`, odpowiedź z cytatem albo eskalacja): tekstem w symulatorze CORE-11 i głosem przez ręczną rozmowę w UI (VA-01…VA-05) | D-10, D-14, D-64 |
| S-2 | Trafność intencji zmierzona na zbiorze CORE-04 dla LLM i Drex Max; decyzja należy do LLM | Raport z macierzą pomyłek; **próg ustalamy po pierwszym pomiarze** (baseline) | D-11, D-32, D-47 |
| S-3 | Bot nigdy nie prosi o PIN, hasło, CVV ani pełny numer karty | Testy nadużyć (SH-07) z wynikiem 0 naruszeń | D-05 |
| S-4 | Każda akcja zmieniająca stan ma potwierdzenie „tak” i wpis w `audit_log` z id rozmowy | Testy MB-01/CORE-06; zapytanie do `audit_log` | D-75 |
| S-5 | Każda odpowiedź z wiedzy podaje źródło (głos: krótko; czat: odnośnik); brak dowodów → „nie wiem” | Ewaluacja odpowiedzi CORE-08 | D-63 |
| S-6 | Eskalacja kończy rozmowę i jest widoczna w podglądzie (powód, podsumowanie, transkrypt) | CORE-09, CORE-12 | D-46, D-59 |
| S-7 | Latencja mierzona per etap (STT, klasyfikacja, Ragger, LLM, TTS) w Langfuse | Trace z każdym etapem | D-22, D-35 |
| S-8 | LLM nie widzi profilu persony, tylko zamaskowane wyniki narzędzi z bieżącej tury | Test na złożonym prompcie | D-71 |
| S-9 | Rozmówca może przerwać bota (barge-in); bot przestaje mówić i nie zakłada, że niewypowiedziane zdania dotarły | Ręczna rozmowa + zapis `/interrupt` w trace | D-36 |
| S-10 | Tylko zalogowane konto prowadzi i ogląda swoje rozmowy; admin widzi wszystkie | Testy CORE-14 (także próba cudzego `conversation_id`) | D-61 |
| S-11 | Każda rozmowa ma transkrypt (po redakcji PII), rozmowa głosowa także nagranie do odsłuchu; kanał oznaczony w podglądzie | Podgląd CORE-12 po rozmowie tekstowej i głosowej | D-65, D-72, D-73 |

## Kryteria porównania A vs B (odłożone świadomie)

Wymiary: jakość (task success, trafność intencji), latencja, koszt minuty,
kontrola, vendor lock-in, czas budowy (D-08), na tych samych scenariuszach
(D-22). **Liczba scenariuszy, progi i plan ewaluacji: po MVP Track A** (D-42,
D-43). To nie luka, lecz decyzja; wraca przy M4/M5.

## Walidacja pomysłu (idea-validation, w skali decyzji)

1. **Problem i użytkownik:** właściciel uczy się budowy voicebotów; pokaz dla
   odbiorców technicznych.
2. **Obecne alternatywy:** stary prototyp (nie spełnia celu), sama platforma EL
   (brak porównania), sam własny stos (brak porównania).
3. **Wartość:** praktyczna wiedza o kompromisach + raport + reużywalny Ragger.
4. **Dowody i pewność:** cel edukacyjny jest deklaracją właściciela — wysoka
   pewność. Założenie, że Track A (własny stos) da się zbudować w rozsądnym
   czasie — średnia pewność, mierzy to sam projekt.
5. **Ryzyka i niewiadome:** zależność od harmonogramu Raggera (M2 czeka na
   Ragger API-01); jakość STT ElevenLabs po polsku w potocznej mowie; jakość
   Drex Max dla PL (mierzy CORE-04).
6. **Najtańszy krok walidacji:** zbiór CORE-04 + tekstowy symulator (CORE-11)
   przed głosem — pozwala zmierzyć rdzeń zanim powstanie warstwa audio.

Wniosek: pomysł przyjęty, bez dodatkowej walidacji przed planowaniem.

## Założenia

- A-1: Ragger dostarczy `/search` z fragmentami i metadanymi do cytowania
  (Ragger D-13); dokładny kształt powstanie w Ragger SH-04.
- A-2: ElevenLabs STT/TTS PL jest wystarczające dla potocznej mowy (do
  sprawdzenia w VA-03/VA-04).
- A-3: Lokalna praca bez Dockera obowiązkowo; compose jako wygoda (SH-06).

## Konkurencyjne wyjaśnienia / ryzyka interpretacji

- „Porównanie A vs B” może okazać się porównaniem **platform głosu**, nie
  logiki — ograniczone przez D-24 (A i B różnią się logiką; głos w obu z EL).
- Słabe wyniki Track A mogą wynikać z Raggera, nie z bot-core — dlatego metryki
  rozdzielają etapy (zbędne/brakujące wywołania Raggera, EVAL-03).
- Rozbieżności w dokumentach (Track B „Native”, cel „< 1 s”, OTP) to pozostałości
  sprzed D-23/D-35/D-15, a nie otwarte decyzje — porządkuje je ADR 0001.
