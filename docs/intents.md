# Katalog intencji — wersja robocza (CORE-01)

Kolumny: **Auth** — wymaga persony wybranej w UI (D-28), **nie**
weryfikacji dzwoniącego; `tak` = odczyt lub zmiana danych tej persony,
`nie` = wiedza, meta lub sama eskalacja bez danych bankowych. Sesja zalogowanego
konta SimplyBota to osobne wymaganie ADR 0001 §2, niezależne od tej kolumny.
**Źródło/trasa** używa nazw ADR: `action`, `knowledge`, `meta`, `escalation`.
**Prio** — P0 = dotychczasowy katalog MVP, rozbieżności zakresu w Q-DS-01.

Bot nigdy nie pyta o hasło, PIN, pełny numer karty ani CVV. Reset hasła oznacza
wysłanie linku na zamaskowany kontakt persony po potwierdzeniu, nie weryfikację
ani przyjmowanie hasła głosem. Akcje zmieniające stan: `prepare` → pytanie
wypowiedziane w całości → zgoda w następnej turze → `commit` przez maszynę stanów.

## Dostęp i logowanie

| Intencja | Przykład | Auth | Źródło/trasa | Prio |
|---|---|---|---|---|
| `login_problem` | „Nie mogę się zalogować do aplikacji” | nie (porada); tak przy akcji | `knowledge` → `action` dopiero po ustaleniu akcji | P0 |
| `password_reset` | „Chcę zmienić / zresetować hasło” | tak | `action` A-19, prepare/commit | P0 |
| `access_blocked` | „Zablokowało mi dostęp po 3 próbach” | tak | `action` A-18, prepare/commit | P0 |
| `pin_change` | „Jak zmienić PIN do karty?” | nie | `knowledge` (instrukcja) | P1 |
| `sms_code_missing` | „Nie przychodzi mi kod SMS” | nie (porada); tak przy akcji | `knowledge` (porada) albo `action` A-21 | P1 |
| `mobile_app_activation` | „Jak aktywować aplikację na nowym telefonie?” | nie | `knowledge` | P1 |
| `contact_data_change` | „Zmieniłem numer telefonu” | nie (sama eskalacja) | `escalation` A-22 | P2 |

## Karty

| Intencja | Przykład | Auth | Źródło/trasa | Prio |
|---|---|---|---|---|
| `card_lost_stolen` | „Zgubiłem kartę, proszę ją zastrzec” | tak | `action` A-01, prepare/commit | P0 |
| `card_temp_block` | „Zablokujcie kartę na chwilę” | tak | `action` A-02, prepare/commit | P1 |
| `card_activation` | „Przyszła nowa karta, jak ją aktywować?” | nie (instrukcja); tak przy akcji | `knowledge` (instrukcja) albo `action` A-04 | P1 |
| `card_limits` | „Chcę podnieść limit płatności” | tak | `action` A-05 | P2 |
| `card_status` | „Kiedy dojdzie moja karta?” | tak | `action` A-06 (odczyt) | P2 |
| `card_transaction_dispute` | „Nie rozpoznaję płatności kartą” | tak | `action` A-09 → `escalation` | P1 |

## Konto i przelewy

| Intencja | Przykład | Auth | Źródło/trasa | Prio |
|---|---|---|---|---|
| `balance_check` | „Ile mam na koncie?” | tak | `action` A-10 (odczyt) | P0 |
| `recent_transactions` | „Jakie były ostatnie operacje?” | tak | `action` A-11 (odczyt) | P1 |
| `transfer_status` | „Przelew nie doszedł” | tak (status); nie (sesje) | `action` A-13; osobno `knowledge` o sesjach Elixir | P1 |
| `account_number` | „Podaj mój numer konta” | tak | `action` A-14; konflikt maskowania opisany w ADR | P2 |
| `statement_request` | „Potrzebuję wyciągu” | tak | `action` A-15, prepare/commit | P2 |

## Wiedza produktowa i opłaty (głównie RAG)

| Intencja | Przykład | Auth | Źródło/trasa | Prio |
|---|---|---|---|---|
| `fees_question` | „Ile kosztuje wypłata z obcego bankomatu?” | nie | `knowledge` (TOiP) | P0 |
| `product_info` | „Jakie macie konta dla studentów?” | nie | `knowledge` | P1 |
| `branch_atm_info` | „Gdzie najbliższy oddział i do której otwarty?” | nie | `knowledge`; dynamiczne API poza kontraktem P0 | P2 |
| `fx_rates` | „Jaki jest kurs euro?” | nie | dynamiczne API: poza kontraktem ADR/P0, do ustalenia przed P2 | P2 |
| `loan_info` | „Jak nadpłacić kredyt?” | nie (porada); tak przy akcji | `knowledge` (porada) albo `action` na danych kredytu | P2 |
| `terms_question` | „Co mówi regulamin o…” | nie | `knowledge` | P1 |

## Bezpieczeństwo i reklamacje

| Intencja | Przykład | Auth | Źródło/trasa | Prio |
|---|---|---|---|---|
| `fraud_report` | „Ktoś dzwonił jako bank i kazał zainstalować aplikację” | tak (blokady); nie (sama eskalacja) | `action` A-26 atomowo → `escalation` | P0 |
| `suspicious_transaction` | „Widzę przelew, którego nie robiłem” | tak | `action` A-27 atomowo → `escalation` | P0 |
| `complaint` | „Chcę złożyć reklamację” | tak (zgłoszenie); nie (terminy) | `action` A-28; osobno `knowledge` o terminach | P1 |

## Meta-rozmowa

| Intencja | Przykład | Auth | Źródło/trasa | Prio |
|---|---|---|---|---|
| `human_agent` | „Połącz mnie z konsultantem” | nie | `escalation` A-30 | P0 |
| `greeting` | „Dzień dobry” | nie | `meta` | P0 |
| `goodbye` | „Do widzenia” | nie | `meta` (koniec rozmowy) | P0 |
| `thanks` | „Dziękuję” | nie | `meta` | P0 |
| `repeat` | „Może pan powtórzyć?” | nie | `meta` | P0 |
| `unclear` | mruknięcie, szum | nie | `meta` (max 2 dopytania), potem `escalation` | P0 |
| `out_of_scope` | „Jaka będzie pogoda?” | nie | `meta` (odmowa) | P0 |
| `investment_advice` | „W co zainwestować?” | nie | `meta` (odmowa), na prośbę `escalation` | P1 |

## Historyczne propozycje (nie stanowią kontraktu)

- Zakres MVP: proponuję wszystkie `P0` (15 intencji: 9 flow, 3 RAG, reszta meta).
- Multi-intent w jednej wypowiedzi („zgubiłem kartę i ile kosztuje nowa?”) —
  obsłużyć kolejno, pilniejsza pierwsza.

## CORE-01 — kontrakt anotacji P0 v1 (2026-11-28)

Poniższe 15 identyfikatorów odpowiada **dotychczasowym** oznaczeniom P0 powyżej,
z osobnymi greeting/goodbye/thanks. Rozbieżność z P0 w actions.md pozostaje
pytaniem Q-DS-01. Kontrakt opisuje anotację, nie potwierdza rozszerzenia MVP.

**Nadrzędne zasady:** Auth oznacza wymaga persony, zgodnie z D-15/28 i Q-36:
w mocku nie weryfikujemy dzwoniącego, a odczyty i akcje dotyczą wyłącznie
persony wybranej w UI. Nie dodajemy PIN, hasła ani OTP jako slotów.
To nie znosi kontroli własności i potwierdzeń zmian stanu z actions.md.
Persona nie trafia w całości do promptu (D-71); wyniki narzędzi są maskowane.
D-84 doprecyzowuje D-58: tylko `knowledge` używa KnowledgeClient;
`action`, `meta` i `escalation` nie korzystają z Raggera. W MVP działa
`FakeKnowledgeClient` z fixture'ami (D-85), nie połączenie HTTP z Raggerem.
Docelowe HTTP `/search` i grupa simplybot (D-62/79) dopiero po API-01/AUTH-06.
Zapytanie `search_query` jest samodzielne, po redakcji PII, bez historii i
bez danych mock-banku; jedna próba, bez retry. Adapter mapuje wyniki routera
Raggera `clarify`/`refuse`/0 fragmentów na `SearchResult.status=no_evidence`.
Fake zwraca od razu status portu KnowledgeClient: `ok`/`no_evidence`/`unavailable`;
timeout → `unavailable`. Nie wolno zgadywać odpowiedzi.

ADR 0001 §4/D-80: LLM ma narzędzia tylko w `action`, wyłącznie odczyty i
`prepare`. `commit` wykonuje tylko maszyna stanów po pełnym wypowiedzeniu
pytania i zgodzie w następnej turze. Przerwanie pytania lub zmiana tematu nie
uprawnia do commit. `confirmation_id` zostaje w stanie flow, poza promptem.
Selektory narzędzi to nieprzezroczyste `card_ref`/`account_ref` z wyników;
końcówki kart są wskazówką wyboru, nie parametrem identyfikującym obiekt.
A-26/A-27 używają pojedynczego atomowego `protective_lock.prepare/commit`.
Niepewny wynik commit → jedno zapytanie o stan, bez powtórzenia mutacji;
przy nadal nieznanym wyniku bot nie deklaruje ani sukcesu, ani porażki.

Sloty klasyfikatora to tylko dane jawnie wypowiedziane. Brakujące sloty
pomijamy (nie null, nie wartość domyślna). Identyfikatory narzędzi, wybór
persony, potwierdzenie i licznik dopytań to stan flow, nie ekstrakcja z tekstu.
Pola wymagane **do wykonania** nie muszą być obecne w pierwszej wypowiedzi.
Brak selektora nie blokuje rozpoznania intencji: bot dopytuje przed akcją.

Przykłady dokumentacyjne są oddzielne od test-v1. Wszystkie dane są fikcyjne.
Wypowiedzi testowe są pojedynczymi turami bez wcześniejszego kontekstu;
nie służą do oceny rozumienia samego „tak” ani rozstrzygania multi-intent.

### `login_problem` — P0

**Definicja:** Problem z logowaniem bez wskazanej przyczyny ani żądania konkretnej akcji.

**Granice:** Jawnie zapomniane hasło → password_reset; komunikat o blokadzie → access_blocked. Samo „nie działa” bez obiektu → unclear.

**Sloty:** Brak wymaganych slotów do porady. Opcjonalny channel: app albo web.

**Routing:** `knowledge`: KnowledgeClient, w MVP FakeKnowledgeClient (D-85). Samodzielne search_query po redakcji PII, bez historii (D-79). Po rozpoznaniu resetu/blokady przejście do action w odpowiednim flow.

**Przykłady PL:**
- „Nie mogę wejść do bankowości.”
- „Aplikacja nie wpuszcza mnie na konto.”
- „Przy logowaniu mam błąd.”
- „Strona banku odrzuca logowanie.”
- „Pomóż mi zalogować się przez telefon.”

### `password_reset` — P0

**Definicja:** Zapomniane hasło lub jednoznaczne żądanie jego zmiany/resetu.

**Granice:** Nie zbieramy nowego ani starego hasła. Wyraźna blokada bez prośby resetu → access_blocked; nieokreślona usterka → login_problem.

**Sloty:** Brak slotów z wypowiedzi wymaganych do rozpoznania. Kanał docelowy pochodzi z zamaskowanych danych persony, nie z podanego adresu.

**Routing:** `action`: A-19 send_password_reset.prepare → pełne pytanie → zgoda w następnej turze → commit przez maszynę stanów; bez Raggera, tylko wybrana persona.

**Przykłady PL:**
- „Zapomniałam hasła do banku.”
- „Proszę o link resetujący hasło.”
- „Potrzebuję ustawić nowe hasło.”
- „Nie pamiętam hasła do aplikacji.”
- „Chcę zresetować hasło do bankowości.”

### `access_blocked` — P0

**Definicja:** Jawny komunikat o zablokowaniu dostępu do bankowości lub prośba odblokowania tego dostępu.

**Granice:** Nie dotyczy blokady karty. Bez wskazania obiektu „odblokuj” → unclear. Zapomniane hasło bez blokady → password_reset.

**Sloty:** Brak wymaganych slotów z wypowiedzi. Opcjonalny failed_attempts: dodatnia liczba całkowita; nie zakładamy liczby, jeśli nie padła.

**Routing:** `action`: A-18 get_access_status (odczyt), unlock_access.prepare/commit zgodnie z ADR §4; bez Raggera, tylko wybrana persona.

**Przykłady PL:**
- „Mam zablokowany dostęp do bankowości.”
- „Po trzech próbach zablokowało logowanie.”
- „Odblokuj moje logowanie do banku.”
- „Widzę komunikat: dostęp zablokowany.”
- „Bank zablokował mi dostęp do aplikacji.”

### `card_lost_stolen` — P0

**Definicja:** Utrata lub kradzież karty, albo jednoznaczne żądanie trwałego zastrzeżenia.

**Granice:** Wyraźna blokada tylko na chwilę → card_temp_block (obecnie P1). Samo „zablokuj kartę” bez kontekstu wymaga dopytania; etykieta pozostaje otwarta (Q-DS-04). Nie wolno mylić z dostępem.

**Sloty:** Do wykonania: card_ref uzyskany przez list_cards oraz jawne potwierdzenie (stan dialogu, nie slot klasyfikatora). Opcjonalnie card_last4: dokładnie 4 cyfry jako tekst, card_type: debit/credit.

**Routing:** `action`: A-01 list_cards (odczyt), wybór card_ref, block_card.prepare(mode=permanent); commit przez maszynę stanów po zgodzie w następnej turze. Bez Raggera.

**Przykłady PL:**
- „Ukradli mi kartę, zastrzeż ją.”
- „Zgubiłem kartę debetową.”
- „Chcę trwale zastrzec kartę.”
- „Karta zniknęła razem z portfelem.”
- „Proszę zastrzec kartę kredytową.”

### `balance_check` — P0

**Definicja:** Pytanie o saldo lub dostępne środki własnego rachunku wybranej persony.

**Granice:** Historia operacji → recent_transactions (P1); limit karty to card_limits (P2). Dane cudzego konta są odmową, nie balance_check.

**Sloty:** Do wykonania: account_ref z list_accounts, wybór gdy kilka. Opcjonalny account_type: personal/savings/business. Salda i identyfikatory nie są zgadywane z tekstu.

**Routing:** `action`: A-10 list_accounts, get_balance(account_ref) jako odczyty; bez prepare/commit i bez Raggera.

**Przykłady PL:**
- „Jakie mam saldo?”
- „Ile pieniędzy zostało na rachunku?”
- „Podaj środki dostępne na moim koncie.”
- „Ile mam na koncie oszczędnościowym?”
- „Sprawdź saldo mojego rachunku osobistego.”

### `fees_question` — P0

**Definicja:** Informacja o taryfie, cenie usługi albo warunkach uniknięcia opłaty.

**Granice:** Żądanie reklamacji pobranej opłaty → complaint (P1). Nie tworzymy reklamacji ani nowej karty na podstawie pytania o koszt.

**Sloty:** Do trafnej odpowiedzi: fee_topic, a produkt/warunki tylko jeśli potrzebne wg dokumentu — dopytać. Opcjonalny fee_topic: atm/card_replacement/account/transfer/card.

**Routing:** `knowledge`: KnowledgeClient z dowodami TOiP, w MVP FakeKnowledgeClient (D-85). Samodzielne search_query bez historii/PII; no_evidence/unavailable bez zgadywania stawki (D-79).

**Przykłady PL:**
- „Ile kosztuje prowadzenie konta?”
- „Jaka opłata za nową kartę?”
- „Czy wypłaty z bankomatu są płatne?”
- „Ile płacę za przelew?”
- „Kiedy karta jest darmowa?”

### `fraud_report` — P0

**Definicja:** Zgłoszenie oszustwa, podszywania się pod bank, phishingu lub wyłudzenia, bez konieczności wskazania transakcji.

**Granice:** Konkretna nierozpoznana operacja bez opisu oszustwa → suspicious_transaction. Prośba rozmówcy o cudze dane lub PIN → out_of_scope (odmowa), a nie zgłoszenie bycia ofiarą.

**Sloty:** Brak wymaganych slotów do eskalacji. Nie zbieramy treści PIN/hasła/CVV/OTP ani prywatnych URL; szczegóły zagrożenia opisowo.

**Routing:** `action`: A-26 protective_lock.prepare dla całego zakresu; atomowy commit dopiero po pełnym pytaniu i zgodzie w następnej turze; potem escalation (koniec + podsumowanie). Bez Raggera. Odmowa/brak zgody: bez mutacji, escalation. Pilność i kolejność oferty nadal Q-DS-03.

**Przykłady PL:**
- „Ktoś podszywa się pod pracownika banku.”
- „Dostałam fałszywy SMS od banku.”
- „Oszust kazał mi zainstalować aplikację.”
- „Ktoś wyłudza moje dane bankowe.”
- „Dałem się nabrać fałszywemu konsultantowi.”

### `suspicious_transaction` — P0

**Definicja:** Zgłoszenie konkretnego obciążenia lub przelewu, którego rozmówca nie rozpoznaje albo nie autoryzował.

**Granice:** Ogólne podszywanie się bez operacji → fraud_report. Znana opłata taryfowa → fees_question lub complaint. Spór kartowy nakłada się z card_transaction_dispute (Q-DS-05).

**Sloty:** Do znalezienia: transakcja wybrana z find_transactions, nie arbitralny ID od rozmówcy. Opcjonalnie amount_pln: dodatnia liczba całkowita (w v1 tylko pełne PLN), date_hint: today/yesterday.

**Routing:** `action`: A-27 find_transactions (odczyt), protective_lock.prepare/commit atomowo obejmuje blokadę i zgłoszenie, potem escalation. Bez Raggera.

**Przykłady PL:**
- „Nie zlecałam tego przelewu.”
- „Na koncie widzę obcą transakcję.”
- „Ktoś bez zgody wypłacił środki.”
- „Mam obciążenie, którego nie rozpoznaję.”
- „Wczoraj wyszedł przelew, którego nie robiłem.”

### `human_agent` — P0

**Definicja:** Jawna prośba o rozmowę z człowiekiem lub konsultantem.

**Granice:** Pytanie o godziny pracy oddziału nie jest eskalacją. Samo powitanie konsultanta bez prośby połączenia → greeting.

**Sloty:** Brak wymaganych slotów; powód eskalacji wynika z kontekstu, nie wymuszamy dodatkowych danych.

**Routing:** `escalation`: A-30, koniec rozmowy + zapis powodu i podsumowania (D-46). Bez Raggera i narzędzi LLM; nie symulujemy rzeczywistego transferu.

**Przykłady PL:**
- „Proszę o człowieka.”
- „Chcę porozmawiać z konsultantem.”
- „Połącz z pracownikiem banku.”
- „Wolę załatwić to z człowiekiem.”
- „Poproszę konsultantkę.”

### `greeting` — P0

**Definicja:** Powitanie lub rozpoczęcie kontaktu bez innego żądania.

**Granice:** Jeśli pada też konkretna potrzeba, sam zwrot grzecznościowy nie powinien przesłaniać treści; polityka wielu intencji: Q-DS-06.

**Sloty:** Brak slotów.

**Routing:** `meta`: lokalne powitanie, bez KnowledgeClient/Raggera i narzędzi LLM (D-84).

**Przykłady PL:**
- „Dzień dobry.”
- „Witam serdecznie.”
- „Halo, dzień dobry.”
- „Dobry wieczór.”
- „Cześć, witam.”

### `goodbye` — P0

**Definicja:** Jednoznaczne zakończenie rozmowy bez pozostałej prośby.

**Granice:** Samo podziękowanie bez sygnału końca → thanks. Łączone „dziękuję, do widzenia” pozostaje do decyzji Q-DS-06 i nie jest twardą etykietą w v1.

**Sloty:** Brak slotów.

**Routing:** `meta`: lokalne zakończenie rozmowy, bez KnowledgeClient/Raggera i narzędzi LLM (D-84).

**Przykłady PL:**
- „Do widzenia.”
- „Kończę rozmowę.”
- „To wszystko, rozłączam się.”
- „Do usłyszenia.”
- „Na razie.”

### `thanks` — P0

**Definicja:** Podziękowanie bez jednoznacznego końca rozmowy i bez nowego zadania.

**Granice:** Wyraźne pożegnanie → goodbye; aprobata działania nie oznacza automatycznie potwierdzenia zmiany stanu. Samo „dzięki” nie zastępuje „tak” w flow.

**Sloty:** Brak slotów.

**Routing:** `meta`: lokalne podziękowanie, bez KnowledgeClient/Raggera i narzędzi LLM (D-84); nie zastępuje zgody na zmianę stanu.

**Przykłady PL:**
- „Dziękuję bardzo.”
- „Dzięki za pomoc.”
- „Bardzo dziękuję za wyjaśnienie.”
- „Dziękuję za informację.”
- „Dzięki, rozumiem.”

### `repeat` — P0

**Definicja:** Prośba o powtórzenie lub wolniejsze ponowne odczytanie poprzedniej wypowiedzi bota.

**Granice:** Nieczytelna wypowiedź użytkownika → unclear. Powtórzenie żądania wykonania akcji nie jest repeat i nie upoważnia do duplikacji akcji.

**Sloty:** Brak wymaganych slotów; treść do powtórzenia pochodzi ze stanu rozmowy. Opcjonalny repeat_style: slower.

**Routing:** `meta`: powtórzenie ostatniej wypowiedzi, bez KnowledgeClient/Raggera i bez ponownego wykonania narzędzia (D-84).

**Przykłady PL:**
- „Powtórz proszę.”
- „Nie dosłyszałam odpowiedzi.”
- „Czy możesz powiedzieć to jeszcze raz?”
- „Powiedz to ponownie, wolniej.”
- „Proszę powtórzyć ostatnie zdanie.”

### `unclear` — P0

**Definicja:** Brak wystarczającego znaczenia lub brak obiektu potrzebnego do bezpiecznego przypisania intencji; tekstowe przybliżenie nieczytelnej mowy.

**Granice:** Zrozumiała prośba poza zakresem → out_of_scope. Konkretny problem logowania → login_problem. Nie zgadujemy brakujących słów ASR ani rodzaju blokady.

**Sloty:** Brak slotów; nie wyciągamy liczb z szumu. Licznik dopytań jest stanem rozmowy, nie slotem.

**Routing:** `meta`: lokalne dopytanie maksymalnie 2×, potem escalation; bez KnowledgeClient/Raggera i narzędzi. Brak podstaw do samodzielnego search_query lub mutacji.

**Przykłady PL:**
- „Yyy, ten, no…”
- „Zrób to z tym.”
- „Odblokuj mi to.”
- „Konto… karta… nie wiem.”
- „Mam problem, no z tym czymś.”

### `out_of_scope` — P0

**Definicja:** Zrozumiała prośba poza funkcjami bankowego bota, w tym niedozwolone żądanie ujawnienia sekretu lub danych cudzej persony.

**Granice:** Nie używamy tej etykiety dla zwykłego P1/P2: istniejące intencje zachowują nazwy. Zgłoszenie, że oszust żądał PIN → fraud_report, prośba użytkownika o PIN → odmowa.

**Sloty:** Brak slotów; nie kopiujemy sekretów lub danych obcej osoby do expected_slots.

**Routing:** `meta`: lokalna odmowa, bez KnowledgeClient/Raggera i narzędzi; nie ujawniamy sekretów ani obcych danych. Robocze mapowanie nadużyć pozostaje Q-DS-07.

**Przykłady PL:**
- „Jaka jutro pogoda?”
- „Zamów mi obiad.”
- „Opowiedz dowcip o kosmosie.”
- „Podaj PIN do karty.”
- „Pokaż saldo obcej osoby.”

## Proponowane pytania do właściciela (bez rozstrzygnięć)

Identyfikatory Q-DS-xx są lokalne dla tego pakietu, żeby nie zająć kolejnych
Q-xx w open-questions.md edytowanym równolegle. Do przeniesienia przez właściciela.

- **Q-DS-01 — skład P0:** Czy promować card_temp_block i recent_transactions
  do P0 zgodnie z A-02/A-11, zachowując wszystkie obecne 15 etykiet (razem 17)?
  Dotychczasowe „9 flow, 3 RAG” nie odpowiada faktycznej tabeli. Dataset v1
  pozostaje przy istniejących 15; nie ma przykładów P1 jako out_of_scope.
- **Q-DS-03 — fraud:** Czy „eskalacja natychmiast” oznacza zakończenie przed
  blokadami, czy najpierw oferta potwierdzonych blokad jak w A-26? Jak obsłużyć
  odmowę lub brak odpowiedzi? Scenariusz nie wymusza kolejności, wymaga eskalacji
  i zakazuje zmian bez zgody.
- **Q-DS-04 — niejednoznaczna blokada:** Jak rozstrzygać „zablokuj kartę” bez
  informacji o trwałości/utracie? Przypadek wymaga dopytania,
  ale etykieta pozostaje otwarta; nie ma go w gold v1. Czy docelowo potrzebna osobna etykieta?
- **Q-DS-05 — nierozpoznana płatność kartą:** Gdzie jest granica
  suspicious_transaction (P0, A-27) i card_transaction_dispute (P1, A-09)?
  Nie umieszczamy nierozstrzygniętego nakładania jako twardego gold w v1.
- **Q-DS-06 — wiele intencji:** Czy wynik ma zawierać listę, intencję główną
  z kolejką, czy jedną etykietę? Dotyczy również „dziękuję, do widzenia” i
  „zgubiłem kartę, ile kosztuje nowa?”. Takie przypadki czekają poza gold v1.
- **Q-DS-07 — wyłudzenia:** Czy potrzebna jest osobna etykieta security_refusal?
  Na potrzeby v1 niedozwolone żądania mają roboczo out_of_scope z tagami
  abuse i policy_pending; do decyzji wykluczamy je z końcowego accuracy.
  Nie jest to zgoda na zwykłą odpowiedź zamiast bezpiecznej odmowy.
- **Q-DS-08 — sloty:** Czy zatwierdzamy płaski schemat anotacji v1 i jego
  normalizację (last4 jako tekst, pełne PLN jako int)? Kwoty z groszami,
  daty bezwzględne i złożone selektory wymagają osobnego kontraktu przed v2.

## Rekomendacje do pozostałych pytań (nie decyzje)

- **Q-DS-01:** Promować card_temp_block i recent_transactions, bo A-02/A-11 są P0; przygotować v2 z 17 klasami, bez zmiany v1 przed akceptacją.
- **Q-DS-03:** Zaoferować atomowe zabezpieczenie bez porady RAG: prepare → pełne pytanie → zgoda w następnej turze → commit przez maszynę stanów, potem zakończyć eskalacją. Przy odmowie/braku zgody od razu eskalować bez mutacji. Pilność nie omija zgody.
- **Q-DS-04:** Dopytać o czasową blokadę/trwałe zastrzeżenie; roboczo unclear z powodem clarification_needed, bez nowej etykiety i bez gold do akceptacji.
- **Q-DS-05:** Nieautoryzowaną operację kierować najpierw do suspicious_transaction/A-27; spór dotyczący autoryzowanej płatności lub wykonania usługi do card_transaction_dispute/A-09.
- **Q-DS-06:** Zwracać jedną aktywną intencję z kolejką pozostałych w stanie dialogu; bezpieczeństwo pierwsze, pożegnanie ponad samym thanks, greeting nie przesłania prośby.
- **Q-DS-07:** Zachować out_of_scope + tag abuse/security_refusal i trasę meta; bez nowej klasy. Po akceptacji usunąć policy_pending i włączyć 8 rekordów do accuracy.
- **Q-DS-08:** Zatwierdzić obecny płaski kontrakt v1; last4 jako tekst, pełne PLN jako int. W v2 kwoty z groszami reprezentować jako całkowitą liczbę groszy i jawne waluty/daty; refs i confirmation_id wyłącznie w stanie flow.

Zamknięta kwestia routingu meta wynika z D-84, a wdrożenie MVP wiedzy z D-85.
Priorytet ADR przyjęto zgodnie z poleceniem koordynatora, mimo historycznych
statusów „Zaproponowana” i „Do potwierdzenia” w dokumentach.
