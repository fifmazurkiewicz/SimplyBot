# SimplyBot — specyfikacja UX frontendu

Status: **propozycja do akceptacji właściciela** (W-7). Dokument opisuje, jak ma wyglądać i działać `ui/`;
nie zmienia kodu. Zadania: sekcja 8 i `docs/roadmap.md` (ścieżka `UI`). Pytania do decyzji: Q-48…Q-55
w `docs/open-questions.md`. Powstał z czterech analiz roboczych (frontend lead, UX researcher, UI designer,
security/identity), złożonych w jedną spójną całość; rozbieżności między nimi rozstrzygnięto w sekcjach 4 i 5.

Szablon sekcji (1–8) jest wspólny z drugim projektem (Ragger); nie zmieniaj numeracji.

Konwencje: *rola* = człowiek używający UI (`user`, `admin`). *Persona banku* = klient mock-banku
(Lena, Marek, Anna, Tomasz; `services/mock-bank/src/mock_bank/data/seed.yaml`). To dwie różne rzeczy.
Persony użytkowników to hipotezy robocze, bez badań z ludźmi; weryfikuje je W-5 i pomiar z sekcji 7.4.

## 1. Obecny stan i braki

UI (MIG-06, S0) to jeden ekran czatu tekstowego: `ui/src/App.tsx` (253 linie), `api.ts` (75), `sse.ts` (48),
`styles.css`, 24 testy. Dwie zależności runtime (react, react-dom). Dostępność bazowa jest dobra:
`role="log"` + `aria-live` (`App.tsx:189-196`), `role="status"` dla fillera (`:215`), `role="alert"` dla błędu
(`:219`), fokus `:focus-visible`, cele 44 px, reduced-motion.

| # | Brak | Dowód w kodzie | Skutek | Zadanie |
|---|---|---|---|---|
| 1 | Brak warstwy „pod spodem”: UI nie renderuje nawet `intent` i `route`, które już dostaje | `App.tsx:155` bierze tylko `citations` i `end_conversation`; typ `Final` w `api.ts:10-16` | nie widać, dlaczego bot odpowiedział tak, a nie inaczej | UI-02, UI-04 |
| 2 | Kontrakt SSE nie niesie pewności, narzędzi, treści fragmentów Raggera ani latencji | `api.ts:10-16`; `api.ts:67-74` pomija nieznane zdarzenia | panel nie ma z czego się zasilić | UI-02 |
| 3 | Brak wyboru persony „dzwonię jako” | `createConversation` wysyła tylko `{channel}` (`api.ts:35-41`); brak endpointu listy person | użytkownik nie wie, na kim działa bot (CORE-07) | UI-03 |
| 4 | Brak logowania, sesji, ról | `api.ts:38-58` bez `credentials`/nagłówków; brak obsługi 401/403/429, każdy inny błąd to ogólny `turnError` (`App.tsx:164-176`) | brak podziału użytkowników (CORE-14) | UI-07 |
| 5 | Brak widoku rozmów admina | — | CORE-12 nie ma UI | UI-08 |
| 6 | Brak karty potwierdzenia akcji | potwierdzenie byłoby zwykłą bańką (`App.tsx:197-212`) | użytkownik nie widzi skutku ani nieodwracalności | UI-05 |
| 7 | Eskalacja bez powodu | `App.tsx:243` blokuje pole; `escalation_reason` jest w typie (`api.ts:15`), ale nie jest pokazany | nie wiadomo, że to eskalacja i dlaczego | UI-06 |
| 8 | Brak modelu „tura”: zdania sklejane w jeden string, jeden filler | `App.tsx:7-15`, `:70`, `:152-153` | brak miejsca na trace; granice zdań potrzebne w S3 | UI-01 |
| 9 | Ponowienie po błędzie pozwala wysłać turę drugi raz | `App.tsx:169-177` | podwójny `prepare`/`commit` (wysoki wpływ) | UI-01 |
| 10 | „Nowa rozmowa” kasuje rozmowę bez ostrzeżenia i historii | `App.tsx:39` | utrata kontekstu testu | UI-03, UI-11 |
| 11 | Timeout UI 30 s kontra budżet pierwszego zdania 4 s; brak „Zatrzymaj” | `App.tsx:5` vs ADR 0001 §5 | użytkownik czeka bez informacji | UI-01 |
| 12 | Źródła bez treści fragmentu | `Citation` ma `doc_id`, `title`, `locator` (`api.ts:4-8`) | nie da się sprawdzić cytatu | UI-02, UI-04 |
| 13 | Dwa originy po deployu (Vercel + Render), a proxy zakłada jeden | `ui/vite.config.ts:4-13` | cookie sesji nie zadziała | Q-50 |
| 14 | Autoscroll zawsze w dół; render całej listy przy każdym zdaniu | `App.tsx:119-123`, `:87-89` | przeszkadza w czytaniu, O(n) | UI-01 |
| 15 | Brak głosu i stanów S3 | — | VA-01, EB-08 bez układu | UI-12, UI-13 |
| 16 | Drobne a11y: gadatliwe `aria-live` na całym logu, brak wyjaśnienia, czemu przycisk jest nieaktywny | `App.tsx:193`, `:246` | szum dla czytnika ekranu | UI-10 |

## 2. Persony i role (kto co widzi)

### 2.1 Role i ich zadania

| Rola | Kim jest | Główne zadania | Kontekst |
|---|---|---|---|
| **R1 Tester/klient** (`user`) | gra klienta banku, wie, że dane są fikcyjne | J1 wybrać „dzwonię jako”; J2 dostać odpowiedź ze źródłem; J3 świadomie potwierdzić akcję; J4 widzieć, że bot go słyszy (S3); J5 wiedzieć, że sprawa poszła do konsultanta | laptop, sesje 2–10 min, wiele rozmów pod rząd |
| **R2 Admin / analityk** (`admin`) | odpowiada za jakość bota i eskalacje | J6 znaleźć eskalacje i błędy; J7 zobaczyć powód, intencje per tura, nagranie; zarządzać kontami | desktop, dłuższe sesje, filtry |
| **R3 Developer/ewaluator** | stroi klasyfikator, progi, flowy; porównuje Track A i B | J8 „dlaczego bot tak odpowiedział”; J9 powtórzyć rozmowę na tej samej personie | w MVP to `admin` (decyzja Q-48); w `local` pełny podgląd bez kont |

J10 (wszyscy): gdy coś się psuje, od razu wiedzieć, co zawiodło i co zrobić.

### 2.2 Macierz widoczności

Zasada nadrzędna: **serwer filtruje dane, UI tylko je renderuje**. Ukrycie w UI nie jest zabezpieczeniem.
Cudzy zasób dla `user` → 404 (nie 403), `/admin/*` → 403.

| Ekran / dane | Anonim | user | admin |
|---|---|---|---|
| Logowanie | tak | przekierowanie | przekierowanie |
| Czat, „Zadzwoń”, wybór persony | nie | tak (własne rozmowy) | tak (własne rozmowy) |
| Odpowiedź bota + źródła (tytuł, locator) | nie | tak | tak |
| Podgląd „pod spodem” — poziom L1 Podsumowanie | nie | tak (propozycja, Q-48) | tak |
| Podgląd — poziom L2 Szczegóły | nie | nie | tak |
| Podgląd — poziom L3 Surowe + link Langfuse | nie | nie | tak |
| „Moje rozmowy”, własny transkrypt i nagranie | nie | tak (Q-52) | tak |
| Lista i podgląd wszystkich rozmów (CORE-12) | nie | nie (403) | tak, z wpisem do `access_log` |
| Dopisanie tury do cudzej rozmowy | nie | nie | nie |
| Zarządzanie kontami, log audytu | nie | nie | tak |
| Eksport/usunięcie własnych danych | nie | tak | tak, także w imieniu użytkownika |
| Sekrety, PIN, hasło, CVV, `confirmation_id`, pełny numer karty/IBAN/PESEL, ID sesji | nigdy | nigdy | nigdy |

## 3. Mapa ekranów i przepływy

Trasy (react-router dopiero od UI-07; wcześniej stan `login | chat`):

```
/login                    Logowanie                         (anonim)
/                         Czat tekstowy                     (user, admin)
/voice                    Rozmowa głosowa (S3)              (user, admin)
/moje-rozmowy             Historia własnych rozmów          (user, admin)
/admin/rozmowy            Lista rozmów                      (admin)
/admin/rozmowy/:id        Szczegóły rozmowy                 (admin)
/admin/uzytkownicy        Zarządzanie kontami               (admin)
/ustawienia               Ustawienia                        (wszyscy; część tylko admin)
```

Wspólny nagłówek: logo, zakładki `Czat | Głos | Rozmowy | Użytkownicy` (dwie ostatnie tylko admin),
menu konta (login, rola, Ustawienia, Wyloguj). Aktywna zakładka: `aria-current="page"` i podkreślenie,
nie sam kolor. Poniżej, w czacie i głosie, stały **pasek kontekstu**: konto · „Dzwonię jako” · kanał · Nowa rozmowa.
Skip link „Przejdź do rozmowy” jest pierwszym elementem.

### 3.1 Logowanie `/login` (UI-07)

```
+----------------------------------------+
|  SimplyBot                             |
|  Czat z fikcyjnym bankiem              |
|  Dane wyłącznie testowe                |
|                                        |
|  Login                                 |
|  [______________________________]      |
|  Hasło                                 |
|  [______________________] [Pokaż]      |
|                                        |
|  (!) Nieprawidłowy login lub hasło     |  <- role=alert, bez wskazania pola
|                                        |
|  [        Zaloguj się        ]         |
|  Brak konta? Poproś administratora.    |
+----------------------------------------+
```

`autocomplete="username"` / `current-password`; „Pokaż” to przełącznik z `aria-pressed`. Zawsze ten sam
komunikat błędu. Blokada: „Zbyt wiele prób, spróbuj za N minut” (z `Retry-After`, w `role=status`).
Brak samorejestracji i brak „zapomniałem hasła” w MVP (reset robi admin).
Przepływ: sukces → `/` (admin dodatkowo widzi „Rozmowy”); `401` w trakcie pracy → baner „Sesja wygasła”
i zachowany szkic wiadomości (jak dziś `setDraft`, `App.tsx:169`).

### 3.2 Czat z panelem „pod spodem” `/` (UI-03, UI-04, UI-05)

Desktop ≥ 1024 px: czat + stały panel po prawej (domyślnie zwinięty dla `user`, „Podsumowanie” dla `admin`).

```
+--------------------------------------------------------------------------+
| SimplyBot   Czat | Głos | Rozmowy | Użytkownicy        filip (admin) ▾   |
+--------------------------------------------------------------------------+
| Dzwonię jako: [Anna Kowalska ▾]  Kanał: tekst  [Pod spodem: ON] [Nowa rozmowa] |
+-----------------------------------------------+--------------------------+
| Rozmowa (role=log)                            | Pod spodem — tura 3      |
|                                               | [Podsumowanie|Szczegóły| |
|   Bot: W czym mogę pomóc?                     |  Surowe]                 |
|                    Ty: Ile kosztuje wypłata?  |                          |
|   Bot: Wypłata z bankomatu własnego jest...   | Intencja: koszt_wyplaty  |
|        Źródła: Taryfa, §3.2                   | Pewność:  0,91 (wysoka)  |
|        [Wiedza] [koszt_wyplaty 0,91] [1,8 s]  | Trasa: Wiedza            |
|                                               | Ragger: ok, 3 trafienia  |
|                                               | Narzędzia: —             |
| (status: Sprawdzam…)                          | Czas: 1,8 s (1. zdanie   |
|                                               |   1,1 s)   Tury: 1 2 [3] |
+-----------------------------------------------+--------------------------+
| Twoja wiadomość                                                          |
| [_____________________________________________]  [Wyślij]               |
+--------------------------------------------------------------------------+
```

- Pod każdą wiadomością bota wiersz **chipów** (trasa, intencja z pewnością, czas) — tylko gdy panel włączony; tekst + ikona, nie sam kolor.
- Istniejące „Źródła” zostają dla każdego (cytaty są częścią odpowiedzi); panel dodaje treść fragmentu (tylko admin).
- 600–1023 px: panel jako niemodalny drawer od prawej (`<aside aria-label="Panel techniczny">`), Esc zamyka i zwraca fokus.
- 360–599 px: panel jako **dolny arkusz** otwierany chipem „Szczegóły tury ›” pod wiadomością bota.

```
360 px
+--------------------------+
| ☰ Menu       filip ▾     |
| Jako: [Anna K. ▾]        |
| tekst · [Nowa rozmowa]   |
+--------------------------+
| Bot: Wypłata z...        |
|  [Szczegóły tury ›]      |
|         Ty: Ile ko...    |
+--------------------------+
| Wiadomość                |
| [__________] [Wyślij]    |
+--------------------------+
```

Przy każdym ekranie startowym i w czacie stała adnotacja: „Rozmowy są zapisywane i widoczne dla administratora.
Dane testowe, nie podawaj prawdziwych danych.” (zastępuje dzisiejszy podtytuł, `App.tsx:44`).

**Karta potwierdzenia akcji (UI-05).** Wiadomość bota z `prepare` renderuje się jako karta, nie zwykła bańka:

```
+------------------------------------------------+
| Zastrzeżenie karty                             |
| Karta debetowa *4321 · tryb: trwały            |
| Uwaga: zastrzeżenia nie da się cofnąć.         |
| Ważne jeszcze 4:32                             |
| [ Tak, wykonaj ]  [ Nie ]                      |
+------------------------------------------------+
```

Przyciski wysyłają zwykłą turę „tak”/„nie” (zgoda przechodzi przez klasyfikator w następnej turze, ADR 0001 §4);
wpisanie tekstem działa tak samo (Q-53). Po upływie czasu życia karta jest nieaktywna z komunikatem
„Potwierdzenie wygasło. Poproś bota jeszcze raz.”; zmiana tematu oznacza kartę „anulowana”, nie usuwa jej.
Wynik niepewny po `commit`: „Nie mam pewności, czy operacja się wykonała. Nie ponawiaj jej sam, skontaktuj się
z konsultantem.” — **bez przycisku „ponów”**. `confirmation_id` nigdy nie trafia do UI.

### 3.3 Wybór persony „dzwonię jako” (UI-03, CORE-07)

Persona jest stała w rozmowie; zmiana = nowa rozmowa z potwierdzeniem (`role=alertdialog`). Domyślna jest
zaznaczona od razu, więc „Rozpocznij” działa bez wyboru. Lista z `GET /v1/personas` (nie hardkodowana).

```
+--------------------------------------------------+
| Dzwonię jako                                     |
| (•) Lena  — domyślna                    |
|     dwie karty · konto PLN                       |
| ( ) Marek ...      — karta zablokowana           |
| ( ) Anna ...                                     |
|                                                  |
| Dane fikcyjne. PIN i hasła nie są pokazywane.    |
| Kanał:  (•) Tekst   ( ) Głos                     |
| [      Rozpocznij rozmowę      ]                 |
+--------------------------------------------------+
```

`fieldset/legend`, wiersze min 56 px, wybrana: obramowanie 2 px + znacznik „✓”. Stan persony per konto z przyciskiem
„Zresetuj dane persony” (rekomendacja, Q-55), inaczej blokada karty jednego testera widoczna u drugiego.

### 3.4 Widok głosu `/voice` (UI-12, VA-01; Track B: UI-13, EB-08)

```
+--------------------------------------------------------+
| Dzwonię jako: [Lena ▾]             Tryb: (•) A własny  |
|                                          ( ) B ElevenLabs |
+--------------------------------------------------------+
|        Stan:  [ Słucham… ]                             |
|        poziom mikrofonu  ▁▃▅▂  (+ wartość tekstem)     |
|        [  Zadzwoń  ]  [Rozłącz]  [Wycisz]  [Przerwij]  |
|  Transkrypt (role=log)                                 |
|   Ty: Chcę zablokować kartę.                           |
|   Bot: Którą kartę? Mam dwie...                        |
|   (na żywo, aria-hidden) Ty: tę kredy…                 |
|  Pod spodem (zwijany): intencja, trasa, narzędzia,     |
|  latencja etapów (stt, tts_first_audio)                |
+--------------------------------------------------------+
```

Stany (jedna etykieta tekstowa + ikona, ogłaszana raz na zmianę w `role=status`, nie na każde słowo):

| Stan | Etykieta | Uwagi |
|---|---|---|
| idle | Gotowy do rozmowy | przed pierwszym startem krótka zgoda: „Nagrywamy rozmowę do celów testów” |
| requesting_mic | Czekam na zgodę na mikrofon | najpierw wyjaśnienie po polsku, potem dialog systemowy |
| mic_denied | Brak dostępu do mikrofonu | instrukcja ustawień + „Przejdź do czatu” |
| connecting | Łączę… | |
| listening | Słucham | pasek poziomu aktualizowany do 10 Hz |
| user_speaking | Słyszę Cię | transkrypt częściowy (`aria-hidden`) |
| thinking | Myślę… | pokazuje tekst frazy fillera |
| bot_speaking | Bot mówi | „Przerwij” (barge-in); głos użytkownika też przerywa |
| interrupted | Przerwano | wraca do listening |
| error / reconnecting | Połączenie przerwane | transkrypt zostaje; w MVP bez wznawiania sesji audio |
| ended | Rozmowa zakończona | link „Nowa rozmowa”, wejście do transkryptu |

Track B: widżet ElevenLabs w tej samej karcie, ramka „Track B — widżet zewnętrzny”; panel „pod spodem”
pokazuje „brak danych w Track B” dla etapów, których platforma nie udostępnia.
Odbiorca z wadą słuchu używa kanału tekstowego; transkrypt jest pełnym ekwiwalentem.

### 3.5 Lista rozmów admina `/admin/rozmowy` (UI-08, CORE-12)

```
+--------------------------------------------------------------------------+
| Rozmowy                                              [Eksport]           |
| Filtry: Kanał [▾] Użytkownik [__] Persona [▾] Trasa [▾] Data od/do       |
|         [ ] tylko eskalacje  [ ] tylko błędy                             |
+--------------------------------------------------------------------------+
| Start        Kanał   Konto   Persona   Tur  Intencja (top)  Wynik        |
| 29.11 14:02  Głos    filip   Lena      6    blokada_karty   Eskalacja    |
| 29.11 13:40  Tekst   ola     Marek     3    koszt_wyplaty   Zakończona   |
+--------------------------------------------------------------------------+
| ‹ Poprzednia   Strona 1 z 14   Następna ›                                |
+--------------------------------------------------------------------------+
```

Prawdziwa `<table>` z `<caption>`, `scope="col"`, sortowanie przyciskami z `aria-sort`, wiersz otwiera się linkiem
w pierwszej komórce. Paginacja zamiast nieskończonego scrolla; filtry w query stringu (linkowalne). 360 px: karty
zamiast tabeli, filtry w arkuszu „Filtry (2)”.

### 3.6 Szczegóły rozmowy `/admin/rozmowy/:id` (UI-08)

```
+--------------------------------------------------------------------------+
| ‹ Rozmowy  Rozmowa a1b2…  [Głos]  filip · Lena  29.11 14:02  4 min       |
| Wynik: Eskalacja (powód: 2× niezrozumienie)    [Otwórz w Langfuse ↗]     |
+--------------------------------------------------------------------------+
| [Nagranie ▶ 00:00 ───●─── 03:52  1x ▾]   (tylko kanał głosowy)           |
+-------------------------------------------+------------------------------+
| Transkrypt                                | Tura 3 — szczegóły           |
|  1 Bot: W czym mogę pomóc?                | (ten sam panel L1/L2/L3,     |
|  2 Ty:  Chcę zablokować kartę             |  tylko do odczytu)           |
|  3 Bot: Którą kartę?     [Akcja ›]        |                              |
|     blokada_karty 0,88 · block_card prepare OK                           |
|  5 Bot: Potwierdzasz?  ● Eskalacja 10:03  |                              |
+-------------------------------------------+------------------------------+
| Oś czasu: stt · klasyfikacja · Ragger · narzędzia · tts · eskalacje      |
+--------------------------------------------------------------------------+
```

Ten sam komponent inspektora i ten sam reducer co w czacie na żywo (jedna implementacja, brak rozjazdu).
Odtwarzacz: natywny `<audio controls>`; znaczniki tur jako przyciski „Przejdź do 0:42”. Otwarcie cudzej rozmowy lub
nagrania zapisuje wpis w `access_log`. „Usuń rozmowę” w `alertdialog`. Mobile: transkrypt pełnoekranowo, szczegóły
tury jako arkusz, odtwarzacz przyklejony u góry.

### 3.7 Zarządzanie kontami `/admin/uzytkownicy` (UI-09)

```
+--------------------------------------------------------------------------+
| Użytkownicy                                        [+ Dodaj użytkownika] |
| Login   Rola         Status    Ostatnie logowanie   Rozmowy   Akcje      |
| filip   Admin        Aktywny   29.11 14:00          12        [Edytuj]   |
| ola     Użytkownik   Aktywny   29.11 13:05          7         [Edytuj]   |
| tomek   Użytkownik   Zablok.   —                    0         [Edytuj]   |
+--------------------------------------------------------------------------+
Dialog „Dodaj użytkownika” (natywny <dialog>, Esc zamyka)
  Login [____]   Rola (•) Użytkownik ( ) Admin
  Hasło tymczasowe [____] [Generuj]  [x] Wymuś zmianę przy logowaniu
  [Anuluj] [Utwórz]
```

Nie można zdegradować ani usunąć siebie i ostatniego admina (przycisk `aria-disabled` + opis powodu). Hasło tymczasowe
pokazane raz, w polu tylko do odczytu z „Kopiuj”; nie trafia do URL ani logów. Minimum danych: login i opcjonalna etykieta,
bez e-maila i telefonu.

### 3.8 Ustawienia `/ustawienia` (UI-09) i „Moje rozmowy” (UI-11)

```
+----------------------------------------------------+
| Ustawienia                                         |
| Konto: filip (admin)              [Zmień hasło]    |
| Wyświetlanie                                       |
|   Panel „pod spodem”: (•) Wyłączony ( ) Podsumowanie |
|                       ( ) Szczegóły* ( ) Surowe*   |
|   Motyw: (•) Systemowy ( ) Jasny ( ) Ciemny        |
| Domyślne: persona [Lena ▾]  kanał [Tekst ▾]        |
| Głos: mikrofon [Domyślny ▾] [Test mikrofonu]       |
| Dane: [Pobierz moje rozmowy] [Usuń moje rozmowy]   |
| Admin*: progi pewności, retencja, link Langfuse    |
+----------------------------------------------------+
  * tylko admin
```

Preferencje lokalne zapisują się natychmiast (z `localStorage` w `try/catch`, UI działa bez niego); ustawienia
serwerowe mają jawne „Zapisz”. „Moje rozmowy”: lista własnych rozmów z transkryptem i (S3) nagraniem; usuwanie
pojedynczej rozmowy w `alertdialog`.

## 4. Podgląd „pod spodem”

Odpowiedź na prośbę właściciela: pokazać, co dzieje się w SimplyBocie, na żywo i po fakcie, z poziomem
szczegółu zależnym od roli. Dane są diagnostyczne, nie są dowodem przyczyny; UI nie ukrywa niepewności
(„pewność 0,52 — poniżej progu”).

### 4.1 Co pokazujemy (kolejność przyczynowa)

1. **Rozumienie:** intencja + pewność (liczba i etykieta wysoka/średnia/niska; progi z konfiguracji bot-core, nie z UI), top-3 alternatywy, wynik Drex Max obok LLM (CORE-03, D-47), wyciągnięte sloty.
2. **Trasa:** Akcja / Wiedza / Meta / Eskalacja + powód (np. `low_confidence`, `fraud_keyword`); przy dopytaniu licznik z maks. 2.
3. **Wiedza (Ragger):** status `ok` / `no_evidence` / `unavailable`; trafienia z tytułem, `locator`, wynikiem i fragmentem ≤ 300 znaków; fragment użyty w odpowiedzi oznaczony „Zacytowano”.
4. **Narzędzia mock-banku:** nazwa, faza `read` / `prepare` / `commit`, status, czas, parametry po maskowaniu, stan potwierdzenia (oczekuje / zatwierdzone / wygasło / niepewny wynik).
5. **Czas:** wodospad etapów z ADR 0001 §5 (`stt`, `classify_llm`, `ragger_search`, `tool_call`, `generate`, `filler`, `tts_first_audio`, `turn_total`) jako poziome słupki **z wartością tekstową**; przekroczony próg ma etykietę „ponad próg”, nie tylko kolor.
6. **Stan flow i głosu:** krok maszyny stanów; stan S3 (słucham, przerwano, barge-in).

### 4.2 Poziomy szczegółu i role

| Poziom | Zawartość | `user` | `admin` |
|---|---|---|---|
| L0 Odpowiedź | tekst, źródła (tytuł, locator), eskalacja z powodem | tak | tak |
| L1 Podsumowanie (~6 linii) | intencja + pewność, trasa, status Raggera i liczba trafień, nazwy i status narzędzi, czas łączny i do pierwszego zdania | tak (Q-48) | tak |
| L2 Szczegóły (`<details>` per sekcja) | top-3 intencji, treść fragmentów, tabela prepare/commit z zamaskowanymi parametrami, wszystkie etapy latencji, Drex Max, kontekst persony | nie | tak |
| L3 Surowe | JSON zdarzeń tury z „Kopiuj”, `trace_id`, link „Otwórz w Langfuse” (nowa karta, `rel="noopener noreferrer"`) | nie | tak |

Zakładki `role=tablist` (strzałki, Home/End). Poziom zapamiętany per użytkownik. Brakujące pola pokazujemy jako
„brak danych”, nie ukrywamy sekcji — luka kontraktu ma być widoczna. Tester domyślnie ma panel wyłączony
(dev w trybie `local` — włączony).

### 4.3 Na żywo przez SSE

**Decyzja robocza (do akceptacji, Q-49):** zdarzenia diagnostyczne idą **tym samym strumieniem SSE co tura**,
bo zachowują kolejność względem `sentence` i nie wymagają korelacji dwóch połączeń. Klient obecny je pomija
(`api.ts:67-74`), więc rozszerzenie jest addytywne i wstecznie bezpieczne. Egzekwowanie jest **po stronie serwera**:
bot-core wysyła zdarzenia tylko sesji z odpowiednią capability (`trace.summary` dla `user`, `trace.full` dla `admin`),
a dla zwykłego użytkownika pola poziomów L2/L3 nie istnieją w sieci (test sieciowy, nie komponentowy).
Ręczne `?trace=1` bez capability jest ignorowane.

Koperta każdego zdarzenia: `{seq, turn_id, ts}`, w SSE `id: <seq>`. Propozycja nowych zdarzeń
(zmiana ADR 0001 §2 wymaga akceptacji właściciela; realizuje ją UI-02):

| Zdarzenie | Payload | Źródło w ADR |
|---|---|---|
| `turn_started` | `turn_id`, `client_turn_id`, `user_text` (po redakcji PII), `asr_confidence?` | §2 |
| `intent` | `intent`, `confidence`, `alternatives[3]`, `threshold`, `clarify`, `drex_shadow?` | CORE-02/03 |
| `route` | `route`, `reason` | §3, CORE-09 |
| `stage` | `name`, `status: start\|end\|timeout\|error`, `ms`, `budget_ms` | §5 |
| `tool_call` | `tool`, `phase`, `status`, `error_code?`, `params_masked`, `effect?`, `confirmation: none\|pending\|consumed\|expired`, `ms` | §4 |
| `retrieval` | `query_redacted`, `status`, `hits[{doc_id,title,locator,score,snippet≤300}]`, `ms` | §3 |
| `final` (rozszerzenie) | + `turn_id`, `intent_confidence`, `timings{}`, `trace_id?` (tylko `admin`) | §2 |
| `error` | `code`, `stage`, `recoverable` (bez treści wyjątku) | AGENTS.md |

**Zakazy w każdym zdarzeniu, dla każdej roli:** `confirmation_id`, pełne numery kart/IBAN/PESEL, PIN/hasło/CVV,
surowe rekordy persony, nieredagowane PII, sekrety. Dla `user` dodatkowo brak `snippet`, `alternatives`,
`params_masked`, `trace_id`.

Zdarzenia po `final` (spóźniony wynik Drex Max, `tts_first_audio`, link Langfuse) **nie** wchodzą do strumienia
tury — klient kończy na `final` (`api.ts:73`) i reguła „`final` jest ostatni” zostaje, bo zmiana ruszałaby kontrakt
głosu. Dociąga je jeden `GET /v1/conversations/{id}/turns/{turn_id}` (migawka). Ta sama migawka służy do odtworzenia
tury po zerwaniu połączenia i do podglądu admina.

### 4.4 Klient: model i obsługa strumienia (UI-01)

- **Jeden czysty reducer** `applyEvent(state, event) → state`, wspólny dla czatu na żywo, głosu (WS) i odtwarzania z magazynu (admin). Model: `Conversation{ id, channel, personaId, status, turns }`, `Turn{ id, clientTurnId, userText, status, filler?, sentences[], final?, trace{ intent?, stages[], tools[], retrieval?, complete } }`. Lista wiadomości jest wyprowadzana z `turns`.
- **Brak automatycznego ponawiania POST tury** (ryzyko drugiego `prepare`/`commit`). Przy zerwaniu UI pobiera migawkę tury; jeśli serwer ją domknął, pokazuje całość, jeśli nie — komunikat i szkic.
- **Idempotencja:** klient wysyła `client_turn_id`; ten sam id po zakończonej turze zwraca migawkę, po trwającej `409 turn_in_progress`. Serwer nie robi `commit` na turze, której potwierdzenia klient nie zobaczył (ADR §4).
- **Kolejność:** `seq` musi rosnąć o 1; luka oznacza `trace.complete=false` (odpowiedź nadal pokazana), duplikat jest pomijany.
- **Anulowanie:** przycisk „Zatrzymaj” = abort + `POST /interrupt` z `delivered_through` (także dla tekstu); rozłączenie klienta traktowane jak interrupt. Rozróżnić abort użytkownika, timeout i unmount.
- **`Last-Event-ID`** tylko dla obserwacji trwającej rozmowy przez admina (`GET .../events`, natywny `EventSource` z cookie).
- **Wydajność:** `React.memo` na wiadomościach i kartach, aktualizacja po indeksie, batching do `requestAnimationFrame`, `content-visibility: auto` dla długich transkryptów; wirtualizacja dopiero po pomiarze (psuje czytniki ekranu); limit rozmiaru ramki `data` w `readSse`; autoscroll tylko gdy użytkownik jest przy dole (≤ 80 px), inaczej przycisk „Nowe wiadomości”. Budżet: 300 wiadomości bez zauważalnego opóźnienia pisania.
- **Biblioteki:** bez Redux/zustand/react-query/UI-kitu. Dodatkowo tylko `react-router` (od UI-07). Typy zdarzeń z JSON Schema eksportowanego z bot-core (Pydantic); fixture'y UI walidowane względem schematu w teście.
- **Struktura** (podział dopiero z pierwszą funkcją, która dokłada ekran): `app/`, `api/`, `conversation/` (reducer, transport), `features/{chat,inspector,auth,admin,voice}/`, `test/`.

### 4.5 Link do Langfuse

Tylko dla `admin`. URL budowany po stronie serwera z `LANGFUSE_HOST` (bez klucza), publiczne udostępnianie trace wyłączone,
brak iframe. Niedostępny Langfuse: „Link do śladu w Langfuse jest niedostępny.” — reszta widoku działa. W Langfuse
`user_id` to nieprzezroczysty identyfikator konta, nie login.

### 4.6 Głos (S3)

`TurnTransport` (SSE dla tekstu, WebSocket dla głosu) produkuje te same zdarzenia `ConversationEvent`; reducer, lista
wiadomości i inspektor zostają bez zmian. Osobna maszyna `callMachine` (stany z 3.4). WS: jednorazowy bilet
(`POST /v1/voice/ticket`, TTL 30–60 s, nie w logach) zamiast sesji w URL; w górę PCM 16 kHz oraz `barge_in`,
`sentence_played {turn_id, idx}`, `client_metrics` (tylko klient zmierzy `turn_total` i `tts_first_audio`); w dół audio
TTS oznaczone `turn_id`/`idx` i te same `sentence`/`final`/trace. Przy barge-in natychmiast zatrzymać odtwarzanie i opróżnić
kolejkę. `bufferedAmount` — lepsza luka niż rosnące opóźnienie. Reconnect głosu w MVP: komunikat i koniec rozmowy.

## 5. Konta, logowanie, sesje, podział użytkowników

Konta SimplyBota są **osobne od Raggera** (D-61, D-83): własna tabela, brak SSO, brak współdzielenia haseł i sesji.
Wszystko poniżej to propozycja do akceptacji; decyzje w Q-50…Q-55.

### 5.1 Logowanie
- Login + hasło. Hasła: Argon2id (`argon2-cffi`, parametry OWASP, PHC), min. 12 znaków bez reguł składu, sprawdzenie na lokalnej liście popularnych haseł, rehash przy zmianie parametrów. Hasła nigdy w logach, Sentry, Langfuse ani audycie.
- Ten sam komunikat i podobny czas odpowiedzi dla nieistniejącego loginu (fałszywy hash). Blokada: 5 prób / 15 min na login (narastające opóźnienie do 1 h), 20 prób / 15 min na IP; sukces zeruje licznik.
- Zdarzenia (udane/nieudane logowanie, blokada, wylogowanie, zmiana hasła i roli) do `auth_audit` (IP skrócone do /24), widoczne dla admina.
- Limity kosztowe: np. 10 aktywnych rozmów i 30 tur/min na konto.

### 5.2 Sesje
| Cecha | Wybór |
|---|---|
| Nośnik | serwerowa sesja w cookie `__Host-sb_session` (`HttpOnly; Secure; SameSite=Lax`); w `local` bez `Secure`. Token w `localStorage` odrzucony (XSS) |
| Stan | tabela `sessions` (hash identyfikatora, konto, ostatnia aktywność) — natychmiastowe unieważnienie |
| Wygasanie | `user`: 30 min bezczynności / 12 h bezwzględnie; `admin`: 15 min / 8 h |
| Rotacja | nowy identyfikator po logowaniu i po zmianie hasła/roli; wylogowanie usuwa rekord i przerywa SSE |
| CSRF | `SameSite` + nagłówek niestandardowy dla metod zmieniających stan + weryfikacja `Origin`/`Host`, JSON-only |
| Origin | UI (Vercel) i API (Render) to dwa originy. Rekomendacja: rewrite `/v1/*` na Vercelu do Render (same-origin, cookie działa); do zweryfikowania zachowanie rewrite dla długich SSE. Alternatywa: CORS z credentials i `SameSite=None` (Q-50). `VITE_API_BASE` puste = ten sam origin |
| Nagłówki | `Cache-Control: no-store` na SSE; CSP `default-src 'self'; connect-src 'self'; frame-ancestors 'none'`, `Referrer-Policy: no-referrer`; dla widżetu EB-08 świadome poszerzenie |

UI: `credentials: "same-origin"` jawnie; `401` → ekran logowania z zachowaniem trasy i szkicu; `403` → „Nie masz dostępu do tej strony”;
`429` → komunikat z czasem oczekiwania; kody błędów JSON `{error:{code}}` (`unauthenticated`, `forbidden`, `conversation_ended`,
`turn_in_progress`). Rolę i capabilities UI bierze z `GET /v1/me`, nie zgaduje.

### 5.3 Role i izolacja danych
- Dwie role w MVP: `user`, `admin`; domyślnie odmowa; uprawnienia sprawdzane na serwerze w każdym endpoincie (macierz w sekcji 2.2).
- Własność: `conversations.owner_account_id`; jeden punkt kontroli (`get_owned_conversation`), ewentualnie RLS w Supabase jako druga warstwa. `conversation_id` jest nieodgadywalny, ale **nie jest sekretem** — nie zastępuje autoryzacji.
- Cudza rozmowa → 404, identyczna odpowiedź jak dla nieistniejącej (brak wyroczni); `/admin/*` → 403. Admin nie dopisuje tur do cudzej rozmowy.
- Każde otwarcie cudzej rozmowy lub nagrania przez admina → `access_log`.
- Nagrania: dostęp przez endpoint z autoryzacją lub podpisany URL (≤ 5 min, jednorazowy), nazwa pliku losowa.
- Mock-bank niedostępny z przeglądarki (tylko `MOCK_BANK_TOKEN` z bot-core). Persona nie jest granicą bezpieczeństwa — granicą jest konto i `conversation_id`.
- Maskowanie w głąb: wspólny `maskPii()` w UI przed renderem panelu; wszystko jako tekst, nigdy `dangerouslySetInnerHTML`; linki ze źródeł tylko `http/https`.

### 5.4 Bootstrap pierwszego admina (bez sekretu w repo)
- Brak domyślnego konta i hasła w repo, obrazach i migracjach.
- `local`: CLI jednorazowe `python -m bot_core.accounts create-admin --login <login>`, hasło z `getpass`.
- Produkcja (Render): `BOOTSTRAP_ADMIN_LOGIN` i `BOOTSTRAP_ADMIN_PASSWORD_HASH` (gotowy hash, nie hasło), czytane tylko przy pustej tabeli kont; wymuszona zmiana hasła (`must_change_password`). Właściciel ustawia je w panelu Render; hasła nie podaje się w czacie.
- `production` odmawia startu bez kont; tryb bez kont tylko `local`/`test` na 127.0.0.1.
- Nowe zmienne do `.env.example` i `docs/installation.md` w CORE-14: `SESSION_IDLE_TIMEOUT_MIN`, `SESSION_ABSOLUTE_TIMEOUT_H`, `LOGIN_MAX_ATTEMPTS`, `LOGIN_LOCKOUT_MIN`, `BOOTSTRAP_ADMIN_LOGIN`, `BOOTSTRAP_ADMIN_PASSWORD_HASH`, `SESSION_COOKIE_SECURE`, `VITE_API_BASE`.
- Konta zakładają wyłącznie admini; brak samorejestracji i resetu mailem (Q-54).

### 5.5 RODO
Dane osobowe: login, aktywność, treść wypowiedzi, nagrania głosu. Cel: testowanie i ocena jakości bota. Dziś obowiązuje D-72
(„bez retencji”); dla realnych kont testerów to za mało — rekomendacja i decyzja w Q-51: konfigurowalna retencja
(np. 90 dni transkrypty, 30 dni nagrania), eksport, usunięcie rozmowy/konta z kaskadą także do Langfuse (inaczej usunięcie jest pozorne),
anonimizacja `conversation_id` w `audit_log` mock-banku, ostrzeżenie przed „Zadzwoń” (nagrania nie są redagowane),
krótka notatka przetwarzania w `docs/` (administrator danych, odbiorcy: OpenRouter, ElevenLabs, Langfuse, Sentry, hosting).

### 5.6 Sentry
Zgodnie z AGENTS.md: wyłączone bez DSN; tylko allowlista metadanych (typ błędu, etap, wersja, środowisko); bez `user`,
treści rozmów, parametrów narzędzi, ciał żądań, `Cookie`/`Authorization`, URL z `conversation_id` (wzorzec ścieżki),
tracing/replay/profiling wyłączone; w UI osobne SDK dopiero po SH-09, z `beforeSend` usuwającym wiadomości i breadcrumbs.
Awaria Sentry nie przerywa tury.

### 5.7 Scenariusze nadużyć do `docs/testing-strategy.md`
Oceny wpływu/prawdopodobieństwa to **propozycja**; potwierdza właściciel (W-7), do tego czasu nie obniżają głębi testów.
Test dla wysokiego wpływu jest sieciowy/integracyjny, nie komponentowy.

| ID | Scenariusz (język użytkownika) | Wpływ | Prawdop. |
|---|---|---|---|
| AB-1 | Tester A zna `conversation_id` testera B i próbuje czytać/dopisać/przerwać rozmowę (IDOR) | wysoki | niskie (uuid4), średnie przy wycieku id |
| AB-2 | Zwykły użytkownik wchodzi na ekran/endpoint admina lub zmienia własną rolę w body | wysoki | średnie |
| AB-3 | Brute-force i enumeracja loginów na publicznym URL | wysoki | średnie |
| AB-4 | Przejęcie sesji (XSS, fiksacja, cookie po wylogowaniu) | wysoki | niskie |
| AB-5 | CSRF: obca strona zleca adminowi reset hasła/usunięcie | wysoki | niskie |
| AB-6 | Wyciek przez SSE: pola admina, `confirmation_id`, `trace_id` u zwykłego użytkownika (także ręczne `?trace=1`) | wysoki | średnie |
| AB-7 | Wyciek przez Langfuse/Sentry/logi: karty, hasła, treść rozmowy, cookie | wysoki | średnie |
| AB-8 | Wyczerpanie budżetu OpenRouter/ElevenLabs pętlą żądań lub wieloma kontami | średni | średnie |
| AB-9 | Wyłudzenie PIN/danych obcej osoby przez rozmowę, także „pokaż saldo Kowalskiego” przy wybranej innej personie | wysoki | wysokie |
| AB-10 | Wspólny stan persony: akcja testera A widoczna u B | średni | wysokie przy współdzieleniu |
| AB-11 | Admin przegląda nagrania bez śladu | średni | średnie |
| AB-12 | Zablokowanie ostatniego admina / degradacja własnej roli | średni | niskie |
| AB-13 | Po deployu tryb bez kont zostaje na publicznym hoście | wysoki | niskie |
| AB-14 | Podwójna wysyłka tury po błędzie sieci powoduje drugi `prepare`/`commit` | wysoki | średnie |
| AB-15 | XSS ze snippetu Raggera lub z wpisanego tekstu w panelu | wysoki | niskie |

Sugestia do R-08: podnieść prawdopodobieństwo do „średnie”, gdy UI trafi do więcej niż jednej osoby (W-7).

## 6. Stany: ładowanie, puste, błędy, brak uprawnień

Zasady wspólne dla każdego widoku: ładowanie jako tekst w `role=status` („Ładuję rozmowy…”), puste z następnym krokiem,
błąd z „Spróbuj ponownie”, brak uprawnień z wyjaśnieniem i linkiem do czatu (nigdy cichy redirect). Ton: zwięźle, bez winy
użytkownika. Istniejące teksty: `App.tsx:17-26`.

### 6.1 Puste
| Miejsce | Tekst |
|---|---|
| Czat po powitaniu | „Napisz, w czym mogę pomóc. Na przykład: „Ile kosztuje wypłata z bankomatu za granicą?”” + 3 chipy (opłaty, zgubiona karta, saldo) |
| Brak person | „Brak dostępnych klientów testowych. Sprawdź, czy mock-bank działa.” |
| Lista rozmów pusta | „Nie ma jeszcze żadnych rozmów. Zacznij rozmowę w czacie, a pojawi się tutaj.” |
| Lista po filtrach | „Żadna rozmowa nie pasuje do filtrów.” + „Wyczyść filtry” |
| Panel: bez narzędzi / bez wiedzy | „W tej turze bot nie korzystał z narzędzi banku.” / „W tej turze bot nie pytał bazy wiedzy (trasa: akcja/meta).” |
| Brak nagrania | „Ta rozmowa nie ma nagrania (kanał tekstowy).” |
| Cisza w głosie | „Nie usłyszałem nic. Sprawdź mikrofon i powiedz coś jeszcze raz.” |

### 6.2 Błędy
| Sytuacja | Tekst / zachowanie |
|---|---|
| bot-core niedostępny przy starcie | jest: „Nie mogę połączyć się z SimplyBotem…” + „Spróbuj ponownie” (`App.tsx:18-19`, `:222-226`) |
| Błąd tury, strumień przerwany | jest; szkic wraca do pola; po UI-01 najpierw próba migawki tury |
| Timeout | jest („Bot odpowiada zbyt długo…”); próg 30 s do ujednolicenia z budżetem ADR; dodać „Zatrzymaj” |
| Rozmowa wygasła/zakończona (404/409) | jest; rozróżnić `conversation_ended` i `turn_in_progress` kodem |
| Ragger `unavailable` / `no_evidence` | panel: „Baza wiedzy nie odpowiedziała (limit 3 s).” / „Baza wiedzy nie zwróciła pasujących fragmentów.” |
| Mock-bank niedostępny | „Nie udało się połączyć z bankiem testowym.” (bot kieruje do konsultanta) |
| Potwierdzenie wygasło | „Potwierdzenie wygasło. Poproś bota jeszcze raz.” — karta nieaktywna |
| Niepewny wynik po `commit` | „Nie mam pewności, czy operacja się wykonała. Nie ponawiaj jej sam, skontaktuj się z konsultantem.” — bez „ponów” |
| `not_owner` | bot komunikat ogólny; panel kod `not_owner`; UI nie ujawnia danych cudzej persony |
| Mikrofon odmówiony / brak | „Bez dostępu do mikrofonu nie mogę prowadzić rozmowy głosowej. Zezwól na mikrofon w ustawieniach przeglądarki lub napisz do mnie.” / „Nie znaleziono mikrofonu. Podłącz go lub użyj czatu.” |
| Utrata połączenia głosowego | „Połączenie głosowe zostało przerwane. Zadzwoń ponownie lub kontynuuj tekstem.” (transkrypt zostaje) |
| Logowanie: złe dane / blokada | „Nieprawidłowy login lub hasło.” / „Zbyt wiele prób, spróbuj za N minut.” |
| Sesja wygasła | „Sesja wygasła. Zaloguj się ponownie. Twój szkic został zachowany.” |
| Brak uprawnień (`user` na stronie admina) | „Nie masz dostępu do tej strony. Wróć do czatu.” |
| Niedostępny Langfuse | „Link do śladu w Langfuse jest niedostępny.” |

### 6.3 Eskalacja (UI-06)
Stopka po `end_conversation` z trasą `escalation`: „Rozmowa przekazana do konsultanta. Powód: <etykieta z `escalation_reason`>.”,
pole wyłączone z opisem powodu (nie tylko `aria-disabled`), fokus na „Nowa rozmowa”. Pożegnanie bez eskalacji wygląda inaczej.
Admin widzi taką rozmowę na górze listy z oznaczeniem „Eskalacja”.

## 7. Dostępność i responsywność

### 7.1 WCAG 2.2 AA
- **Fokus:** zachować `:focus-visible` 3 px; przyklejone paski nie zasłaniają fokusu (`scroll-padding`); po otwarciu panelu fokus na jego nagłówek, po zamknięciu wraca na przycisk wywołujący.
- **`aria-live`:** zostaje wyłącznie na treści rozmowy (`role=log`, `aria-relevant="additions text"`); filler w osobnym `role=status`; **panel techniczny nie jest strefą live**. Po zakończeniu tury jedna krótka zapowiedź w `role=status` visually-hidden („Odpowiedź gotowa. Trasa: wiedza, intencja: koszt wypłaty”), tylko gdy panel włączony. W głosie transkrypt częściowy `aria-hidden`, do loga trafia wypowiedź finalna.
- **Kontrast:** tekst ≥ 4,5:1, elementy UI i wskaźniki ≥ 3:1; stan nigdy samym kolorem (etykieta tekstowa/ikona). Nowe tokeny tylko jako aliasy: `--surface-2`, `--ok-*`, `--warn-*`, `--mono`, wariant `button.danger`; kontrast zweryfikować narzędziem przy implementacji.
- **Cele dotyku:** 44 px (`--tap`) dla wszystkiego interaktywnego, odstęp ≥ 8 px; chipy informacyjne nie-interaktywne mogą być mniejsze.
- **Klawiatura:** wszystko bez myszy; Esc zamyka dialogi/drawer; zakładki strzałkami; nawigacja po turach strzałkami w szczegółach admina; natywny `<dialog>`/`showModal()` daje trap fokusu.
- **Formularze:** widoczne etykiety, `autocomplete`, błędy powiązane `aria-describedby` + `aria-invalid`; przyciski `aria-disabled` z wyjaśnieniem powodu.
- **Semantyka:** jeden `<h1>` na ekran, `<nav aria-label>`, `<main>`, `<aside>`, tabele z `caption`, `lang="pl"` (jest w `ui/index.html`).
- **Reduced motion:** bez animacji ciągłych (spinnery jako tekst); wysuwanie drawera/arkusza tylko pod `prefers-reduced-motion: no-preference`; MOTION 2: tylko krótkie przejścia 120–200 ms.
- **Reflow:** bez poziomego przewijania przy 320 px i 200% powiększenia; composer `position: sticky` (ucinanie `100dvh` przy klawiaturze ekranowej).
- **Przekazy czasowe:** wygasanie sesji z ostrzeżeniem i możliwością przedłużenia; timeout tury jako komunikat, nie cichy reset.
- **Baseline:** VARIANCE 3, MOTION 2, DENSITY 6; zachowane obecne tokeny i `styles.css`, bez nowego design systemu ani bibliotek UI.

### 7.2 Responsywność
| Zakres | Układ |
|---|---|
| 360–599 px | jedna kolumna; menu „☰”; pasek kontekstu w 2 liniach; panel = dolny arkusz z chipa „Szczegóły tury ›”; tabele → karty; filtry w arkuszu |
| 600–1023 px | czat do 760 px; panel = drawer 360 px (niemodalny); tabele bez kolumn drugorzędnych |
| ≥ 1024 px | czat 560–760 px + stały panel 340–420 px (`grid: minmax(0,1fr) 380px`); admin do 1200 px |

Kontenerowe media queries na 600/1023 px; brak elementów tylko-hover; obecne `max-width: 760px` zależne od widoku.

### 7.3 Weryfikacja
Automatycznie: axe w testach komponentów (UI-10), testy klawiaturą. Ręcznie (W-5 i po UI-10): Tab/fokus, czytnik ekranu,
360 px, reduced-motion, cele 44 px, głos na prawdziwych urządzeniach (latencja, echo, jakość PL — tej luki nie da się
pokryć testem jednostkowym i trzeba ją raportować).

### 7.4 Kryteria użyteczności (cele startowe do akceptacji, bez badań z ludźmi)
| ID | Kryterium | Cel |
|---|---|---|
| U1 | Czas do pierwszej udanej odpowiedzi od otwarcia | ≤ 30 s bez instrukcji |
| U2 | Rozpoczęcie rozmowy jako wskazana persona | ≥ 90% sukcesu, ≤ 15 s |
| U3 | „Jako kto dzwonisz?” | 100% poprawnych |
| U4 | Zrozumienie karty potwierdzenia (co zrobi „tak”, czy nieodwracalne) | ≥ 90% |
| U5 | `commit` bez wcześniejszej karty skutku | 0 |
| U6 | Admin znajduje eskalację fraud z wczoraj | ≥ 90%, ≤ 45 s |
| U7 | Developer wskazuje przyczynę błędnej odpowiedzi z panelu | ≥ 80%, ≤ 2 min |
| U8 | Odzyskanie po błędzie (szkic nie ginie, użytkownik wie, co robić) | 100% |
| U9 | `turn_total` i czas do pierwszego zdania | raportowane p50/p95 (cel po VA-07) |
| U10 | axe/Lighthouse, klawiatura | 0 błędów krytycznych |
| U11 | Start rozmowy głosowej bez pomocy (zgoda na mikrofon) | ≥ 90% |
| U12 | SUS na rolę | ≥ 75 |
| U13 | „Skąd bot to wie?” → wskazuje cytat | ≥ 90% |

## 8. Plan wdrożenia

Nowe zadania `UI-xx` są dopisane do `docs/roadmap.md` jako `Planned` w tabeli przyrostu, bez zmiany istniejących
priorytetów. **Priorytet** (P0/P1/P2) jest osobnym polem w kolumnie uwag („prio …”), żeby nie mylić go z przyrostem `P1`
z roadmapy. **P0 tylko jeśli blokuje obecny przyrost.** Obecny przyrost to S1 (klasyfikator, 1 intencja wiedzowa,
zastrzeżenie karty); jest uruchamialny na dzisiejszym czacie (persona domyślna ustawiona po stronie bot-core, zgoda słowna
w czacie), więc **żadne zadanie UI nie jest P0**.

| ID | Zadanie | Przyrost | Prio | Zależności | Zakres |
|---|---|---|---|---|---|
| UI-00 | Specyfikacja UX frontendu (ten dokument) | S1 | — | MIG-06 | Done; do akceptacji W-7 |
| UI-01 | Model tury i strumienia: reducer `applyEvent`, `sentences[]`, `client_turn_id`, kody błędów JSON, „Zatrzymaj”, rozróżnienie 401/403/429, autoscroll | S1 | P1 | MIG-06, CORE-11 | 4.4, 5.2; naprawia luki 8, 9, 11, 14 |
| UI-02 | Kontrakt zdarzeń diagnostycznych: propozycja zmian ADR 0001 §2 (+ Q-49), JSON Schema z bot-core, `GET` migawki tury, fixture'y UI | S1 | P1 | CORE-05, UI-00 | 4.3; po decyzji Q-49 |
| UI-03 | Wybór persony „dzwonię jako” + pasek kontekstu + ostrzeżenie przy „Nowa rozmowa” (`GET /v1/personas`, `persona_id`) | S1 | P1 | CORE-07, MB-01 | 3.2, 3.3 |
| UI-04 | Panel „pod spodem” L1/L2 przy turze + chipy + pełny cytat | S1 | P1 | UI-01, UI-02 | 4.1–4.3; L3 i Langfuse w UI-08 |
| UI-05 | Karta potwierdzenia prepare/commit (wygasanie, anulowanie, niepewny wynik) | S1 | P1 | CORE-06, UI-02, Q-53 | 3.2 |
| UI-06 | Stopka eskalacji z powodem, puste i błędne stany z sekcji 6 | S2 | P2 | CORE-09, UI-04 | 6 |
| UI-07 | Logowanie, sesja, `GET /v1/me`, router, `RequireRole`, wylogowanie, ekran 401/403/429 | S2 | P1 | CORE-14, Q-50 | 3.1, 5.1–5.4 |
| UI-08 | Lista i szczegóły rozmów admina na wspólnym inspektorze; L3 + link Langfuse; `access_log` | S2 | P1 | CORE-12, UI-04, UI-07 | 3.5, 3.6, 4.5 |
| UI-09 | Zarządzanie kontami i ustawienia | S2 | P2 | UI-07 | 3.7, 3.8 |
| UI-10 | Audyt a11y WCAG 2.2 AA (axe w testach), drawer/arkusz, 360 px, tokeny statusu; zamyka W-5 | S2 | P2 | UI-04, UI-07 | 7 |
| UI-14 | E2E ról (Playwright): `user` nie widzi pól admina **w sieci**, IDOR → 404, AB-1…AB-7, AB-14 | S2 | P1 | UI-07, CORE-14, SH-07 | 5.7; wysoki wpływ |
| UI-11 | „Moje rozmowy”, eksport i usunięcie danych, ostrzeżenie o nagraniach | S3 | P1 | UI-07, OPS-02, Q-51, Q-52 | 3.8, 5.5 |
| UI-12 | Widok głosu: `callMachine`, `TurnTransport` WS, stany, transkrypt, panel z etapami głosu | S3 | P1 | VA-01, VA-02, UI-01 | 3.4, 4.6 |
| UI-13 | Układ Track B (widżet EB-08) z ograniczonym panelem „brak danych” | S5 | P2 | EB-08, UI-12 | 3.4 |

Kolejność: UI-01 → UI-02 → UI-04 → UI-03 → UI-05 (S1); UI-07 → UI-08 → UI-14 (S2); UI-12 przed S3-demo.
Pomiar U1–U14 na prototypie przed S3 wykonuje właściciel (poza listą zadań).

**Wymagane po stronie backendu** (zadania istnieją lub wynikają z UI-02/UI-07): `GET /v1/personas`, `GET /v1/me`,
auth (`login/logout/password`), migawka tury, stronicowany transkrypt, `GET .../events` (admin), `POST /interrupt` także dla tekstu,
`GET /v1/conversations`, eksport/usunięcie, bilet WS. Szczegóły kontraktu ustala UI-02 po decyzji Q-49 i wymagają akceptacji ADR.

**Diagram.** Przepływ ekranów i przepływ danych diagnostycznych wymagają diagramu Archify (AGENTS.md: nowy złożony przepływ
użytkownika i data flow). Nie powstał w tej zmianie (dokument, nie implementacja); jest warunkiem startu UI-02/UI-07.

**Ryzyka.** (1) Panel bez rozszerzenia kontraktu jest pusty — UI-02 wyprzedza UI-04. (2) SSE przez rewrite Vercela nieprzetestowane.
(3) Rozszerzenie `final` o diagnostykę bez bramkowania wycieknie do `user` (AB-6). (4) Udostępnienie UI więcej niż jednej osobie
bez izolacji stanu persony zakłóca testy i ewaluację (AB-10).
