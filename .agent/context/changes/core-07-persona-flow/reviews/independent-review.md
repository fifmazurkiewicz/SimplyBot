Dyspozycja koordynatora: REV-01 → opcja A (BankClient zwraca PromptSafeResult; surowe dane tylko dla kodu bez LLM); REV-01…REV-08 Fix now; REV-09…REV-11 Fix now, jeśli małe, inaczej wpis w review-decisions.md.

**Przegląd CORE-07 (`ce47e97` na `origin/feat/s1-persona-flow`, baza `feat/mb-01-mock-bank`)**

Tylko czytałem (`git fetch`, `git show`, `git diff`). Nie robiłem checkoutu, commita ani pusha. Funkcję maskowania uruchomiłem osobno na samym pliku `masking.py`, wyciągniętym przez `git show`. Pełnej paczki testów nie uruchamiałem. Graft się nie połączył, więc użyłem `git grep`.

**Werdykt: revise.** Mechanizmy są sensowne, ale maskowanie ma realne dziury, a wymaganie „wyniki zamaskowane w prompcie” nie jest wymuszone w żadnym miejscu pipeline'u. Mimo to roadmapa oznacza CORE-07 jako Done.

## Ustalenia

**REV-01 · blocker · `persona/masking.py` (cały moduł), `docs/roadmap.md:79`, `plan.md`**
- **Problem:** `tool_result_for_prompt` i `BankClient.call_tool` nie są wywoływane przez żaden kod produkcyjny. `git grep` pokazuje użycia tylko w testach i w `__init__`/`main.py` (samo tworzenie klienta). Plan wprost wyłącza `turns.py`. Roadmapa mówi jednak „dane tylko przez narzędzia mock-banku, wyniki zamaskowane w prompcie” i ma status **Done**.
- **Scenariusz awarii:** kolejne zadanie (np. CORE-08 z `list_cards`) wywoła `bank_client.call_tool` i wklei `result.data` do promptu, omijając maskowanie. Nic tego nie blokuje: `ToolResult.data` jest surowe, a typ nie odróżnia „bezpiecznego dla LLM” od surowego. Testy maskowania są zielone, bo sprawdzają funkcję w izolacji, a nie przepływ.
- **Poprawka:** opcja A: `BankClient` zwraca od razu `PromptSafeResult` (tekst po `_scrub`), a surowe dane są dostępne tylko dla kodu bez LLM. Opcja B: ustawić status „In progress / część”, dopisać zależność od tury i dodać test integracyjny: wynik narzędzia → budowa promptu → brak sekretów. Wybór między A i B jest po stronie właściciela.

**REV-02 · blocker · `masking.py:10-23, 41`**
- **Problem:** lista kluczy sekretów jest dopasowywana dokładnie. Sprawdziłem na wyniku funkcji: `cvv2`, `card_pin`, `new_password`, `security_code` przechodzą bez zmian (`{"cvv2":"123"}`, `{"card_pin":"9911"}`). Dochodzi dopasowanie dokładne bez normalizacji: klucz `"pin "` ze spacją też przechodzi.
- **Scenariusz awarii:** przyszłe narzędzie (np. `get_card_details`) zwraca `cvv2` albo `pin_code`, a wartość trafia do promptu. To bezpośrednie złamanie D-05.
- **Poprawka:** dopasowanie po tokenach/podciągu na znormalizowanym kluczu (`re.search(r"pin|cvv|cvc|pass|has[łl]o|secret|otp|token|security_?code", key, re.I)`). Na wszelki wypadek lepiej mieć allowlistę znanych pól wyniku niż denylistę. Dla `list_cards` wystarczy `card_ref`, `card_type`, `last4`, `status`.

**REV-03 · blocker · `masking.py:26-28, 55-62`**
- **Problem:** maskowanie numerów kont i IBAN jest niekompletne (sprawdzone uruchomieniem):
  - Goły polski numer konta, 26 cyfr bez prefiksu (`61109010140000071219812874`), **przechodzi w całości**. Regex PAN pasuje tylko do 13–19 cyfr.
  - IBAN ze spacjami (`PL61 1090 1014 0000 0712 1981 2874`) daje `PL*0712 1981 2874`. Z całego numeru ukrywa się tylko 4 pierwsze grupy, a 12 cyfr końcówki zostaje.
  - Numery jako liczby (`{"card_number": 4111111111114321}`) i `last4` jako int (`4321`) idą dalej bez zmian, bo `_scrub` zwraca nie-stringi bez przetwarzania.
  - Klucz `account_number` nie jest ani na liście, ani łapany regexem, gdy wartość ma < 13 cyfr.
- **Scenariusz awarii:** przyszłe narzędzie `get_account` zwraca NRB bez prefiksu albo ze spacjami, a LLM go powtarza użytkownikowi lub trafia on do logu promptu.
- **Poprawka:** najpierw usunąć spacje/myślniki i dopiero wtedy dopasować IBAN (`[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}`) oraz 26 cyfr NRB. Stringify liczb całkowitych przed maską (lub `str(value)` dla int ≥ 12 cyfr). Dodać `account_number`/`iban`/`card_number`/`number` jako klucze do usunięcia.

**REV-04 · major · `masking.py:55-62`, tekst swobodny**
- **Problem:** funkcja nie wyłapuje sekretów w tekście swobodnym: `"PIN: 9911, kod CVV 123"` przechodzi bez zmian. Przy dzisiejszych narzędziach to teoretyczne, ale `note`/`message` z mock-banku lub z wiedzy (RAG) może coś takiego zawierać.
- **Poprawka:** dla pól tekstowych dodać regexy `(?i)\b(pin|cvv2?|cvc|has[łl]o|password)\b\W{0,3}\d{3,8}` → `[ukryte]`. Albo opisać w kodzie, że tekst swobodny z narzędzi jest poza kontraktem, i dodać test, który to wymusza (np. odrzucenie nieznanych pól).

**REV-05 · major · `routers/conversations.py:19-22, 69-77`, D-28/D-71**
- **Problem:** `persona_id` pochodzi z ciała żądania `POST /v1/conversations` bez żadnego uwierzytelnienia. D-28 wprost przyjmuje „dzwonię jako” bez weryfikacji, więc to zgodne z decyzją, ale zmiana persony jest wewnątrz rozmowy niemożliwa (tury nie biorą `persona_id`), co jest poprawne. Dwie rzeczy nie są jednak domknięte:
  - `profile_id` przyjmowane od klienta bez walidacji (max 64 znaki) i zapisywane bez katalogu.
  - Nie ma testu, że tura nie może zmienić persony. `TurnRequest` ma tylko `text`, więc dziś jest bezpiecznie, ale nic tego nie pilnuje.
- **Scenariusz awarii:** późniejsza zmiana `TurnRequest` (np. dodanie `persona_id`) otwiera podmianę w trakcie rozmowy bez czerwonego testu.
- **Poprawka:** test regresyjny „tura z dodatkowym polem `persona_id` nie zmienia `conversation.persona_id`”. Przy `profile_id` albo walidacja względem katalogu, albo ignorowanie pola do czasu CORE-14.

**REV-06 · major · `bank_client/client.py:59`**
- **Problem:** `name` i `phase` są wklejane do ścieżki (`f"/v1/tools/{name}/{phase}"`) bez walidacji. Jeśli nazwa narzędzia kiedykolwiek pochodzi z wyjścia LLM (tak zakłada ADR), to `name="../audit/..."` albo `?x=` zmienia endpoint wywołany z tokenem serwisowym.
- **Poprawka:** allowlista nazw narzędzi (`Literal["list_cards","block_card",...]`, fazy `prepare|commit`) w kliencie i test odrzucający inne.

**REV-07 · major · `main.py:46-61`**
- **Problem:** gdy `BOT_CORE_MOCK_BANK_URL` jest ustawiony, `app.state.bank_client` zostaje `FakeBankClient`, dopóki nie uruchomi się `lifespan`. `TestClient(app)` bez `with` nie uruchamia lifespanu, więc operator może sądzić, że rozmawia z prawdziwym mock-bankiem, a dane pochodzą z kopii w kodzie.
- **Scenariusz awarii:** w CI/skryptach bez lifespanu test „HTTP” przechodzi na fake. Dodatkowo `FakeBankClient._CARDS` duplikuje `seed.yaml` i nic nie sprawdza zgodności (jest tylko komentarz „zgodne z seed”). Zmiana seeda rozjedzie dane po cichu.
- **Poprawka:** budować `HttpBankClient` w `create_app` z leniwie tworzonym `httpx.AsyncClient`, zamykanym w lifespanie. Dodać test zgodności `FakeBankClient` z `seed.yaml` (mock-bank jest już zależnością dev).

**REV-08 · minor · testy `test_persona_masking.py`**
- **Problem:** testy nie dowodzą tego, co twierdzą (D-05/R-06).
  - Linia 33: `assert "*4321" in prompt or "****" in prompt` jest zbyt luźna, bo przejdzie przy dowolnym z dwóch wyników.
  - Test PAN/IBAN używa tylko wariantów, które działają (bez spacji, z prefiksem PL). Brakuje przypadków z REV-02/03 (spacje, 26 cyfr, liczby, `cvv2`).
  - `"123" not in prompt` i `"456" not in prompt` mogłyby przypadkowo kolidować z innymi danymi. Są zielone, bo dane są małe.
  - Zero testów integracyjnych „wynik narzędzia → prompt”, mimo że plan deklaruje „wysoki wpływ” (patrz REV-01).
- **Poprawka:** testy parametryzowane na wariantach z REV-02/03/04 oraz jeden test property-style (losowy sekret w losowym kluczu zawierającym `pin`/`cvv` → brak w wyniku).

**REV-09 · minor · `config.py:26`**
- **Problem:** `mock_bank_token: str` pokazuje się w `repr(Settings)`, a więc w każdym logu albo tracebacku z ustawieniami.
- **Poprawka:** `SecretStr` i `.get_secret_value()` w `HttpBankClient`.

**REV-10 · minor · `bank_client/client.py:72-76`**
- **Problem:** `ToolCallError("mock-bank HTTP 4xx")` gubi `error.code` z kontraktu narzędzi. Przy 401/403/404 nie da się odróżnić złego tokenu od nieznanej persony. Brak też testu zachowania na timeout/5xx (`timeout_tool_s` jest, ale jego efekt nie jest sprawdzany).
- **Poprawka:** krótki test timeoutu (`httpx.MockTransport` rzucający `ReadTimeout`) i mapowanie błędów na kody bez ciała odpowiedzi.

**REV-11 · minor · dokumentacja i proces**
- Plan mówi „Worktree/branch/Nie ruszać turns.py”, a roadmapa i `decisions.md` opisują zadanie jako zamknięte. Rozjazd z REV-01.
- `review-decisions.md` zawiera wszystkie wpisy jako „Fix now / verified”, w tym REV-001 „roadmapa Done przed zamknięciem review”. Nie ma tam niezależnej oceny, a to jest ten sam agent. Ta recenzja jest pierwszą niezależną.
- Własne `implementation-review.md` nie wyłapało REV-01…03, co sugeruje, że sprawdzało tylko to, co testy już pokrywały.

## Co jest poprawne
- Persona jest przypisana przy `create` (domyślna, gdy brak) i zapisana w `Conversation`. Nieznana daje 422. `TurnRequest` nie ma `persona_id`, więc w obecnym kodzie nie da się jej podmienić w trakcie rozmowy.
- `HttpBankClient` zawsze wysyła `X-Persona-Id` i `X-Conversation-Id`, a test ASGI↔mock-bank potwierdza izolację kart Leny i Marka (zbiory last4 rozłączne).
- Błędy transportu nie niosą tokenu ani ciała odpowiedzi, więc nie wyciekają do logów.
- `check_startup` wymusza token, gdy ustawiony jest URL.
- `GET /v1/personas` nie zwraca e-maila ani telefonu.

## Werdykt: **revise**

Blokery to REV-01, 02 i 03. Po ich poprawie i dodaniu testów integracyjnych/parametrycznych (REV-08) wystarczy szybka ponowna weryfikacja. REV-05, 06 i 07 można zamknąć w tej samej iteracji. REV-04 i 09–11 mogą trafić do osobnych wpisów w `review-decisions.md` z jawną dyspozycją.
