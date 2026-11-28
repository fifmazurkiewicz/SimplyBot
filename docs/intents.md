# Katalog intencji — wersja robocza (CORE-01)

Kolumny: **Auth** — wymaga zweryfikowania dzwoniącego; **Źródło** — skąd bot
bierze odpowiedź: `flow` (deterministyczny flow + akcja w mock-bank), `RAG`
(rag-service), `—` (sam dialog); **Prio** — P0 = MVP.

Zasada bezpieczeństwa: bot **nigdy** nie pyta o hasło, PIN, pełny numer karty
ani kod CVV. „Zmiana hasła” przez telefon = wysłanie linku resetu / instrukcja
po weryfikacji, nie przyjmowanie hasła głosem.

## Dostęp i logowanie

| Intencja | Przykład | Auth | Źródło | Prio |
|---|---|---|---|---|
| `login_problem` | „Nie mogę się zalogować do aplikacji” | nie → tak przy akcji | RAG + flow | P0 |
| `password_reset` | „Chcę zmienić / zresetować hasło” | tak | flow (link resetu) | P0 |
| `access_blocked` | „Zablokowało mi dostęp po 3 próbach” | tak | flow (odblokowanie) | P0 |
| `pin_change` | „Jak zmienić PIN do karty?” | nie | RAG (instrukcja) | P1 |
| `sms_code_missing` | „Nie przychodzi mi kod SMS” | tak | RAG + flow | P1 |
| `mobile_app_activation` | „Jak aktywować aplikację na nowym telefonie?” | nie | RAG | P1 |
| `contact_data_change` | „Zmieniłem numer telefonu” | tak | flow / eskalacja | P2 |

## Karty

| Intencja | Przykład | Auth | Źródło | Prio |
|---|---|---|---|---|
| `card_lost_stolen` | „Zgubiłem kartę, proszę ją zastrzec” | tak (uproszczona, pilne) | flow `block_card` | P0 |
| `card_temp_block` | „Zablokujcie kartę na chwilę” | tak | flow | P1 |
| `card_activation` | „Przyszła nowa karta, jak ją aktywować?” | nie | RAG | P1 |
| `card_limits` | „Chcę podnieść limit płatności” | tak | flow | P2 |
| `card_status` | „Kiedy dojdzie moja karta?” | tak | flow | P2 |
| `card_transaction_dispute` | „Nie rozpoznaję płatności kartą” | tak | flow → eskalacja | P1 |

## Konto i przelewy

| Intencja | Przykład | Auth | Źródło | Prio |
|---|---|---|---|---|
| `balance_check` | „Ile mam na koncie?” | tak | flow | P0 |
| `recent_transactions` | „Jakie były ostatnie operacje?” | tak | flow | P1 |
| `transfer_status` | „Przelew nie doszedł” | tak | flow + RAG (sesje Elixir) | P1 |
| `account_number` | „Podaj mój numer konta” | tak | flow (odczyt IBAN grupami) | P2 |
| `statement_request` | „Potrzebuję wyciągu” | tak | flow | P2 |

## Wiedza produktowa i opłaty (głównie RAG)

| Intencja | Przykład | Auth | Źródło | Prio |
|---|---|---|---|---|
| `fees_question` | „Ile kosztuje wypłata z obcego bankomatu?” | nie | RAG (TOiP) | P0 |
| `product_info` | „Jakie macie konta dla studentów?” | nie | RAG | P1 |
| `branch_atm_info` | „Gdzie najbliższy oddział i do której otwarty?” | nie | RAG / API | P2 |
| `fx_rates` | „Jaki jest kurs euro?” | nie | API (nie RAG — dane zmienne) | P2 |
| `loan_info` | „Jak nadpłacić kredyt?” | nie / tak | RAG + flow | P2 |
| `terms_question` | „Co mówi regulamin o…” | nie | RAG | P1 |

## Bezpieczeństwo i reklamacje

| Intencja | Przykład | Auth | Źródło | Prio |
|---|---|---|---|---|
| `fraud_report` | „Ktoś dzwonił jako bank i kazał zainstalować aplikację” | — | eskalacja natychmiast + blokady | P0 |
| `suspicious_transaction` | „Widzę przelew, którego nie robiłem” | tak | flow → eskalacja | P0 |
| `complaint` | „Chcę złożyć reklamację” | tak | flow (zgłoszenie) + RAG (terminy) | P1 |

## Meta-rozmowa

| Intencja | Przykład | Źródło | Prio |
|---|---|---|---|
| `human_agent` | „Połącz mnie z konsultantem” | eskalacja | P0 |
| `greeting` / `goodbye` / `thanks` | „Dzień dobry”, „Dziękuję, to wszystko” | — | P0 |
| `repeat` | „Może pan powtórzyć?” | — | P0 |
| `unclear` | mruknięcie, cisza, szum | dopytanie (max 2×, potem eskalacja) | P0 |
| `out_of_scope` | „Jaka będzie pogoda?” | grzeczna odmowa | P0 |
| `investment_advice` | „W co zainwestować?” | odmowa + konsultant | P1 |

## Do decyzji

- Zakres MVP: proponuję wszystkie `P0` (15 intencji: 9 flow, 3 RAG, reszta meta).
- Multi-intent w jednej wypowiedzi („zgubiłem kartę i ile kosztuje nowa?”) —
  obsłużyć kolejno, pilniejsza pierwsza.
