# ADR 0002 — Granica SimplyBot ↔ Ragger (uzupełnienie ADR 0001 §3)

- **Status:** Przyjęta (decyzja właściciela, 2026-12-19; karty `SB-adr-ragger-boundary`, `SB-ragger-contract-pin`, faza F1)
- **Data:** 2026-12-19
- **Uzupełnia:** `docs/adr/0001-granice-kontrakty-latencja.md` §1 i §3. Nie zmienia
  D-39, D-62, D-77; wpis decyzji: D-117 w `docs/vision.md`.

## Kontekst

Ragger to osobne repo i niezależny system RAG (ma własne UI, własnych klientów i
własny cykl wydań). SimplyBot jest jednym z jego klientów. ADR 0001 opisał
kontrakt bot-core → Ragger, ale nie zapisał wprost, kto za co odpowiada ani jak
zmieniać kontrakt, żeby zmiana w jednym repo nie psuła drugiego.
Plik kontraktu w repo (`services/bot-core/contracts/search.openapi.yaml`) był
przestarzały względem Raggera (X-API-Key zamiast Bearer, grupa `banki-toip`).

## Decyzja

1. **SimplyBot jest klientem Raggera wyłącznie przez `POST /v1/simplybot/search`**
   (od D-146; ten sam kontrakt co `/v1/search`, ale bez drugiego przepisywania
   pytania przez LLM w Raggerze, bo przepisuje je SimplyBot, D-110) przy
   odczycie wiedzy. Nie wołamy `/v1/answer` (D-39): odpowiedź, ton, polityki i
   decyzje „wiedza / akcja / eskalacja” należą do bot-core (D-04, D-77).
   Jedyny dodatkowy kanał to zapis administracyjny: upload PDF do grupy
   `simplybot` (`POST /v1/documents`, ADR 0001 §3) — poza tym kontraktem.
2. **Ragger jest niezależnym systemem RAG.** Nie zna rozmowy, intencji, akcji
   ani mock-banku (ADR 0001 §1). Nie dodajemy do niego logiki SimplyBota;
   rozbieżności zgłaszamy właścicielowi, repo Raggera zmienia jego zespół.
3. **Kontrakt = prefiks `/v1` + przypięty plik** `search.openapi.yaml`
   (schemat żądania, odpowiedzi i błędów dokładnie takie, jak Ragger publikuje
   dziś). Źródłem prawdy jest Ragger; w SimplyBocie plik jest wiernym
   odpisem, odświeżanym kopiowaniem (nie ręczną edycją treści).
4. **Wersjonowanie i zmiany:** zasady zgodności wstecznej i listy kontrolne dla
   obu repozytoriów są w nagłówku przypiętego pliku (jedno miejsce, widoczne
   przy każdej zmianie). W skrócie: dodanie pola, kodu błędu lub wartości enum
   jest zgodne wstecznie, a klient SimplyBota ignoruje nieznane pola;
   usunięcie/zmiana typu/zaostrzenie limitów/zmiana uwierzytelniania wymaga
   `/v2` lub skoordynowanego wydania.
5. **Wymuszanie:** offline test kontraktowy (`test_rag04_contract.py`, w CI bez
   sieci) waliduje żądanie i odpowiedź klienta względem przypiętego pliku.
   Test zakazu `/answer` oraz jeden klient Raggera to osobne karty F1
   (`SB-ragger-client-isolation`), poza tym ADR.

## Konsekwencje

- Zmiana Raggera zgodna wstecznie nie wymaga zmian w SimplyBocie; zmiana
  łamiąca ma jawną procedurę.
- Odświeżenie pinu może ujawnić rozjazd z klientem (np. nowe wymagane pola) —
  łapie go test kontraktowy.
- Pin odpowiada Raggerowi z `origin/main` (d8e7435, plik zmieniony w e2160a5); wcześniejsza kopia z gałęzi `feat/g1-g2-report` była węższa. Różnice są addytywne (m.in. `GET /v1/chunks/{id}`, `pipeline`, nowe pola trace) i nie zmieniają klienta SimplyBota.
- ADR 0001 §3 zdanie „pola zapytania i odpowiedzi są zakładane” jest
  nieaktualne: kontraktem jest przypięty plik.

## Alternatywy odrzucone

- **Ragger `/answer`** — D-39 (jeden styl bota).
- **Ręcznie edytowany kontrakt po stronie SimplyBota** — rozjeżdża się ze
  źródłem; dlatego tylko kopiowanie.
- **Wspólny pakiet klienta w obu repo** — sprzęga wydania; na dziś zbędne.

## Diagramy

Odświeżone w tej zmianie (Archify finalize, showcase): `docs/architecture/overview.html` (Ragger: „bot: tylko /v1/search”, odwołanie do ADR 0002) i `docs/architecture/turn-flow.html` (węzeł „Ragger /v1/search · tylko search”). Do przeglądu właściciela (W-1).

## Uzupełnienie: endpoint `/v1/simplybot/search` (D-146, 2026-12-25)

- Ragger 3.2.0 (PR #296, D-145 po stronie Raggera) dodał `POST /v1/simplybot/search`:
  kontrakt, autoryzacja, scope i limity jak `/v1/search`; Ragger nie przepisuje
  pytania przez LLM (ani na wejściu, ani po słabym wyniku, ani z `history`).
  Deterministyczna normalizacja (liczby, jednostki) zostaje.
- `HttpRaggerClient.search` woła tylko ten path (stała `SEARCH_PATH`). Bez flagi i bez
  fallbacku na `/v1/search`: starszy Ragger (< 3.2.0) odpowie 404 → `unavailable`
  (`provider_response`). Upload, dokumenty i grupy bez zmian.
- `history`: bot-core **nigdy nie wysyłał** `history` do Raggera (żądanie ma tylko `query`,
  `scope`, `top_k`, `pipeline`); historia rozmowy trafia wyłącznie do klasyfikatora,
  przepisywania (D-110) i odpowiadającego. Nic do usunięcia.
- Pin `search.openapi.yaml` odświeżony do 3.2.0 (kopia z `docs/api/search.openapi.yaml`
  Raggera, `62cde8b`); test kontraktowy sprawdza path `/v1/simplybot/search`.
