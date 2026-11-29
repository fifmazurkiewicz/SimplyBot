# SimplyBot — akcje bota (wersja startowa, 30 akcji)

Odpowiedź na Q-37 („przygotuj na start 30 akcji”). Akcja to intencja, przy
której bot **coś robi w mock-banku** albo kończy rozmowę eskalacją. Przy akcjach
nie wołamy Raggera (D-58). Persona to tylko stan danych, a LLM widzi wyłącznie
zamaskowane wyniki narzędzi (D-71). Bot nigdy nie pyta o PIN, hasło, CVV ani
pełny numer karty (D-05).

Kolumny:
- **Narzędzia** to wywołania mock-banku (MB-01).
- **Potw.** mówi, czy bot musi uzyskać „tak” przed wykonaniem akcji.
- **Prio:** P0 to pierwsza piątka do zrobienia (z rekomendacji przy Q-37) plus
  dwie eskalacje bezpieczeństwa. Reszta to P1.

## Karty

| # | Akcja | Przykład wypowiedzi | Narzędzia | Potw. | Wynik / eskalacja | Prio |
|---|---|---|---|---|---|---|
| A-01 | Zastrzeżenie karty | „Zgubiłam kartę, proszę ją zastrzec” | `list_cards`, `block_card(permanent)` | tak | Karta zastrzeżona + propozycja nowej (A-07) | P0 |
| A-02 | Blokada czasowa karty | „Zablokujcie kartę na chwilę, nie mogę jej znaleźć” | `list_cards`, `block_card(temporary)` | tak | Blokada czasowa, informacja o odblokowaniu | P0 |
| A-03 | Odblokowanie karty po blokadzie czasowej | „Znalazłam kartę, odblokujcie ją” | `list_cards`, `unblock_card` | tak | Karta aktywna; zastrzeżonej nie da się odblokować | P1 |
| A-04 | Aktywacja nowej karty | „Przyszła nowa karta, chcę ją aktywować” | `list_cards`, `activate_card` | tak | Karta aktywna | P1 |
| A-05 | Zmiana limitu karty | „Podnieś mi limit płatności do 5000 zł” | `get_card_limits`, `set_card_limit` | tak | Nowy limit; powyżej maksimum → informacja | P1 |
| A-06 | Status wysyłki karty | „Kiedy dojdzie moja nowa karta?” | `get_card_shipment` | nie | Status i przewidywana data | P1 |
| A-07 | Zamówienie nowej karty | „Zamówcie mi nową kartę” | `list_cards`, `order_card` | tak | Zamówienie + termin dostawy | P1 |
| A-08 | Płatności internetowe / zbliżeniowe | „Wyłącz płatności w internecie” | `get_card_settings`, `set_card_setting` | tak | Ustawienie zmienione | P1 |
| A-09 | Reklamacja transakcji kartowej | „Nie rozpoznaję płatności 249 zł” | `find_transactions`, `create_dispute` | tak | Numer zgłoszenia + propozycja zastrzeżenia (A-01) | P1 |

## Konto i przelewy

| # | Akcja | Przykład wypowiedzi | Narzędzia | Potw. | Wynik / eskalacja | Prio |
|---|---|---|---|---|---|---|
| A-10 | Saldo | „Ile mam na koncie?” | `list_accounts`, `get_balance` | nie | Saldo dostępne i księgowe | P0 |
| A-11 | Ostatnie transakcje | „Jakie były ostatnie operacje?” | `list_transactions(limit=5)` | nie | 5 ostatnich operacji | P0 |
| A-12 | Szczegóły transakcji | „Co to za przelew na 1200 zł z wczoraj?” | `find_transactions` | nie | Odbiorca, data, tytuł | P1 |
| A-13 | Status przelewu | „Przelew do mamy nie doszedł” | `find_transfers`, `get_transfer_status` | nie | Status i przewidywana data zaksięgowania | P1 |
| A-14 | Numer konta | „Podaj mój numer konta” | `list_accounts` | nie | IBAN czytany grupami cyfr | P1 |
| A-15 | Zamówienie wyciągu | „Potrzebuję wyciągu za październik” | `order_statement` | tak | Wyciąg wysłany na adres z danych klienta | P1 |
| A-16 | Limity przelewów | „Jaki mam dzienny limit przelewów?” / „zmień go” | `get_transfer_limits`, `set_transfer_limit` | tak (zmiana) | Limit podany lub zmieniony | P1 |
| A-17 | Zlecenia stałe | „Jakie mam zlecenia stałe? Anuluj czynsz” | `list_standing_orders`, `cancel_standing_order` | tak (anulowanie) | Lista lub anulowanie | P1 |

## Dostęp do bankowości

| # | Akcja | Przykład wypowiedzi | Narzędzia | Potw. | Wynik / eskalacja | Prio |
|---|---|---|---|---|---|---|
| A-18 | Odblokowanie dostępu | „Zablokował mi się dostęp po trzech próbach” | `get_access_status`, `unlock_access` | tak | Dostęp odblokowany | P0 |
| A-19 | Link do resetu hasła | „Nie pamiętam hasła” | `send_password_reset` | tak | Link wysłany na zamaskowany e-mail / telefon; bot nie przyjmuje hasła | P0 |
| A-20 | Odłączenie urządzenia mobilnego | „Zmieniłam telefon, stary ma dostęp do aplikacji” | `list_devices`, `remove_device` | tak | Urządzenie odłączone | P1 |
| A-21 | Ponowne wysłanie kodu SMS | „Nie przychodzi mi kod SMS” | `get_contact_masked`, `resend_sms_code` | nie | Kod wysłany na zamaskowany numer; zły numer → A-22 | P1 |
| A-22 | Zmiana numeru telefonu / e-maila | „Zmieniłam numer telefonu” | — | — | **Eskalacja**: wymaga weryfikacji tożsamości | P1 |

## Kredyty

| # | Akcja | Przykład wypowiedzi | Narzędzia | Potw. | Wynik / eskalacja | Prio |
|---|---|---|---|---|---|---|
| A-23 | Najbliższa rata | „Ile i kiedy płacę ratę?” | `list_loans`, `get_next_installment` | nie | Kwota i termin | P1 |
| A-24 | Harmonogram spłat | „Wyślij mi harmonogram kredytu” | `send_loan_schedule` | tak | Harmonogram wysłany | P1 |
| A-25 | Kwota do całkowitej spłaty | „Ile zostało mi do spłaty?” | `get_loan_payoff` | nie | Kwota na dziś (informacyjnie) | P1 |

## Bezpieczeństwo

| # | Akcja | Przykład wypowiedzi | Narzędzia | Potw. | Wynik / eskalacja | Prio |
|---|---|---|---|---|---|---|
| A-26 | Zgłoszenie oszustwa | „Ktoś dzwonił z banku i kazał zainstalować aplikację” | `protective_lock` (złożone, atomowo: blokada czasowa wszystkich kart + `lock_access`) | tak | Blokady ochronne + **eskalacja** z podsumowaniem | P0 |
| A-27 | Podejrzana transakcja | „Widzę przelew, którego nie zlecałam” | `find_transactions`, `protective_lock` (złożone, atomowo: blokada czasowa karty + zgłoszenie transakcji) | tak | Blokada + zgłoszenie + **eskalacja** | P0 |

## Obsługa

| # | Akcja | Przykład wypowiedzi | Narzędzia | Potw. | Wynik / eskalacja | Prio |
|---|---|---|---|---|---|---|
| A-28 | Złożenie reklamacji | „Chcę złożyć reklamację na opłatę” | `create_complaint` | tak | Numer reklamacji i termin odpowiedzi | P1 |
| A-29 | Status reklamacji | „Co z moją reklamacją?” | `list_complaints`, `get_complaint_status` | nie | Status i termin | P1 |
| A-30 | Przekazanie do konsultanta | „Połącz mnie z konsultantem” | — | nie | **Eskalacja**: koniec rozmowy + wpis w podglądzie rozmów (D-46) | P0 |

## Wspólne zasady flow

- **Potwierdzenie przed każdą akcją zmieniającą stan** (forma neutralna, bez „pan/pani” — persona nie ma pola formy): „Zastrzegam kartę debetową kończącą się na 4321. Czy mam to zrobić?”
- **Wybór obiektu, gdy jest kilka:** karty, konta albo kredyty wymieniamy z końcówkami numerów.
- **Wyniki narzędzi w prompcie są zawsze zamaskowane:** ostatnie 4 cyfry, zamaskowany e-mail i telefon.
- **Eskalacja kończy rozmowę** i zapisuje powód, podsumowanie i transkrypt (D-46).
- **Pierwsze do zbudowania (P0):** A-01, A-02, A-10, A-11, A-18, A-19, A-26, A-27, A-30.

## Wykonanie akcji: narzędzia, nie SQL od LLM (D-75)

Kontrakt: [ADR 0001 §4](adr/0001-granice-kontrakty-latencja.md) (D-80).

```
Ty: „zastrzeż kartę”
 → LLM (trasa action) woła odczyt list_cards → „debetowa *4321 (card_ref=k_7f3a), kredytowa *8765 (card_ref=k_19bd)”
 → LLM wybiera: block_card.prepare(card_ref="k_7f3a", mode="permanent")
 → mock-bank: czy karta należy do X-Persona-Id? → {confirmation_id, effect: {block_card, permanent, debit *4321}}
 → bot-core renderuje z szablonu: „Zastrzegam kartę debetową kończącą się na 4321. Czy mam to zrobić?”
   (confirmation_id zostaje w stanie flow, nie trafia do LLM)
Ty (kolejna tura): „tak”
 → maszyna stanów bot-core: pytanie wypowiedziane w całości? zgoda w tej turze? → block_card.commit(confirmation_id)
 → mock-bank → SQLite: UPDATE cards SET status='blocked' WHERE id=? AND customer_id=?
 → audit_log (prepare i commit: conversation_id, persona, narzędzie, wynik, czas)
 → wynik do LLM, zamaskowany: „karta *4321 zastrzeżona”
```

- LLM nigdy nie generuje SQL. Każde narzędzie ma stałe, sparametryzowane zapytanie i własny test.
- LLM woła tylko odczyty i `prepare`; `commit` woła wyłącznie maszyna stanów bot-core po „tak” w kolejnej turze.
- `card_ref`/`account_ref` są nieprzezroczyste i nie zawierają fragmentów numerów.
- Obiekt innej persony → `not_owner` z mock-banku; bot-core sprawdza właściciela drugi raz.
- Akcje złożone (A-26, A-27) to jedno narzędzie z jednym `prepare`/`commit`, wykonywane atomowo.
- Persona = wiersz `customers`; nagłówek `X-Persona-Id` niesie `customers.id`.

## Schemat SQLite mock-banku

| Tabela | Najważniejsze kolumny | Używana przez |
|---|---|---|
| `customers` | id, imię, persona_key, e-mail_masked, phone_masked | wszystkie (wybór „dzwonię jako”) |
| `cards` | id, customer_id, typ (debetowa/kredytowa), last4, status (active/temp_blocked/blocked/inactive), limit_payment, limit_atm, online_enabled, contactless_enabled | A-01–A-05, A-07, A-08, A-26, A-27 |
| `card_shipments` | id, card_id, status, eta | A-06, A-07 |
| `accounts` | id, customer_id, iban, typ, balance_available, balance_booked | A-10, A-14 |
| `transactions` | id, account_id, card_id, data, kwota, kontrahent, tytuł, status | A-09, A-11, A-12, A-27 |
| `transfers` | id, account_id, odbiorca, kwota, data_zlecenia, status, eta | A-13 |
| `standing_orders` | id, account_id, odbiorca, kwota, cykl, status | A-17 |
| `transfer_limits` | account_id, daily_limit, max_limit | A-16 |
| `access` | customer_id, status (active/locked), failed_attempts | A-18, A-19, A-26 |
| `devices` | id, customer_id, nazwa, dodane, status | A-20 |
| `loans` / `installments` | loan: id, customer_id, kwota, pozostało; installment: loan_id, termin, kwota, status | A-23–A-25 |
| `complaints` / `disputes` | id, customer_id, (transaction_id), opis, status, termin_odpowiedzi | A-09, A-28, A-29 |
| `confirmations` | id, conversation_id, customer_id, narzędzie, parametry, expires_at, status, wynik | wszystkie akcje zmieniające stan (`prepare`/`commit`, ADR 0001 §4) |
| `audit_log` | id, czas, conversation_id, customer_id, narzędzie, faza (read/prepare/commit), parametry po maskowaniu, wynik | wszystkie akcje; podgląd rozmów |

## Narzędzia zaimplementowane w mock-banku (MB-01, MB-02)

Wszystkie pod `POST /v1/tools/...` z nagłówkami `Authorization`, `X-Conversation-Id`, `X-Persona-Id`.
Odpowiedź: `{ok, data}` albo `{ok:false, error:{code}}`; kody: `not_found`, `not_owner`,
`invalid_state`, `invalid_request`, `confirmation_expired`. Kwoty w groszach (`amount_minor`),
`*_ref` nieprzezroczyste; `iban` tylko jako `iban_last4`.

| Narzędzie | Typ | Wejście | Akcje |
|---|---|---|---|
| `list_cards` | odczyt | — | A-01, A-02 |
| `block_card` | prepare/commit | `card_ref`, `mode` | A-01, A-02 |
| `list_accounts` | odczyt | — | A-10 |
| `get_balance` | odczyt | `account_ref` | A-10 |
| `list_transactions` | odczyt | `account_ref`, `limit` (1–20, domyślnie 5) | A-11 |
| `find_transactions` | odczyt | `account_ref?`, `amount_minor?`, `counterparty?`, `limit` | A-27 |
| `get_access_status` | odczyt | — | A-18 |
| `unlock_access` | prepare/commit | — (prepare: `invalid_state`, gdy dostęp nie jest zablokowany) | A-18 |
| `send_password_reset` | prepare/commit | `channel` (`email`/`sms`) | A-19 — wynik tylko z zamaskowanym kontaktem, link nie opuszcza mock-banku |
| `protective_lock` | prepare/commit, złożone | `reason` = `fraud_report` (wszystkie aktywne karty → `temp_blocked` + blokada dostępu) lub `suspicious_transaction` (`transaction_ref`, opcjonalnie `card_ref` → `temp_blocked`, + zgłoszenie w `disputes`) | A-26, A-27 |

`commit` re-waliduje stan: jeśli po `prepare` coś się zmieniło, zwraca `invalid_state` i nie zmienia
niczego. Potwierdzenie jest przypisane do narzędzia, rozmowy i persony; powtórny `commit` zwraca ten
sam wynik. Eskalację po `protective_lock` (A-26/A-27) wykonuje bot-core.
