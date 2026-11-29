# Weryfikacja poprawek po independent-review — CORE-07 + CORE-06 (`347bc0c`)

> **Addendum 2026-11-29 (verification close, worktree cursor):** luki partial z sekcji „Pozostałe do zrobienia” pkt 2–4 (regex tekstu swobodnego, testy R-10/expiry/not-owner/wyścig, wyjątek `continue_flow`, TTL `FlowStateStore`) domknięte w follow-up na `feat/s1-persona-flow`. Dyspozycje → `verified`. Snapshot poniżej opisuje stan sprzed tego close.

- **Zakres:** `origin/feat/s1-persona-flow` @ `347bc0c` (poprawki do `ce47e97` i `3de8ced`). Dyspozycje autora z `reviews/review-decisions.md` obu zmian.
- **Metoda:** tylko odczyt (`git fetch`, `git show`). Kod uruchomiony w odłączonym worktree `/private/tmp/sb-verify` (usunięty po weryfikacji). Bez checkoutu, commita i pusha w repo roboczym.
- **Niezależność:** ta sama sesja recenzenta co pierwsza recenzja, inna niż autor poprawek.
- **Graft:** niedostępny (MCP nie połączył się); użyłem `git grep` i czytania kodu.
- **Wyniki uruchomienia (CI-równoważne, z roota workspace):** `uv sync --locked`, `ruff check` OK, `ruff format --check` OK (143 pliki), `mypy` OK (56 plików), `pytest` **129 passed**.
- **Próby własne (poza repo, skrypty w scratchpadzie):** adversarialne wejścia dla maskowania i matchera zgody oraz trzy testy przez prawdziwy `HttpBankClient` + ASGI mock-bank (ReadTimeout httpx po wykonanym commicie; wyścigi tak/nie, nie/tak, tak/tak).

## Werdykt: **approve po poprawkach**

Wszystkie blokery zamknięte lub zamknięte z drobnym, nieblokującym śladem. Przed oznaczeniem „verified” w całości zostaje kilka małych luk (niżej). Żadna nie dotyczy nieodwracalnej akcji bez zgody.

## CORE-07

| REV | Status | Dowód |
|---|---|---|
| 01 `PromptSafeResult` | **Zamknięty (konwencja, nie typ)** | `bank_client/client.py:21-28,59-70`: każda ścieżka (Http `_parse` `:170`, Fake `:251…350`) buduje wynik przez `_safe_result`, `for_prompt` zawsze po `tool_result_for_prompt`. Konsumenci produkcyjni (`flows/engine.py:113,116,216,358,397`) czytają tylko `data_for_code`. Brak konsumenta promptu, więc nic nie wkleja surowych danych. Zastrzeżenie: `data_for_code` jest zwykłym publicznym polem tego samego obiektu, więc przyszły kod promptu (CORE-08) może je użyć; nic tego nie wymusza (brak testu strażnika, np. grep/arch-test). Zgodne z opcją A, ale „jedyna droga” jest zasadą, nie gwarancją. |
| 02 sekrety po kluczu | **Zamknięty** | `masking.py:10-32,58-75`: allowlista `_SAFE_KEYS` + `_SECRET_KEY_RE` po znormalizowanym kluczu. Próba: `cvv2`, `card_pin`, `new_password`, `security_code`, `"pin "`, `CardPIN`, `cvv_2`, `Token`, `PASS`, `cardNumber` → wszystkie usunięte (wynik `{}` lub bez tych pól). Testy: `test_persona_masking.py` (`secret_key` parametryzowany, property-style `:111`). |
| 03 NRB/IBAN/int | **Zamknięty z luką resztkową** | `masking.py:35-41,80-86,98-107`. Próba: NRB 26 cyfr → `*2874`; `PL61 1090 …` → `****`; `pl61…` bez spacji → `****`; int PAN → zamaskowany; `account_number`/`iban`/`card_number` usunięte. **Luka:** goły NRB ze spacjami/myślnikami bez prefiksu (`61 1090 1014 0000 0712 1981 2874`) daje `*0712 1981 2874` (8 cyfr ogona zostaje: regex PAN łapie 19 cyfr, reszta zostaje); liczba 28 cyfr ciągiem nie jest maskowana. Wpływ niski, bo wartość trafia do promptu tylko w polach z allowlisty (`status`, `card_type` itd.), a te nie niosą numerów kont. Zalecenie: najpierw usunąć spacje/myślniki w cyfrowych grupach, potem NRB. |
| 04 tekst swobodny | **Częściowo (mitygacja przez allowlistę)** | Nieznane pola (`note`, `message`) są odrzucane (`masking.py:67-68`; test `:77`). `_FREE_SECRET` łapie `PIN: 9911`, `hasło 1234`, `pin=9911`, ale **nie** `PIN to 9911` ani `kod cvv jest 123`. Realna ochrona to allowlista, regex jest best-effort. Akceptowalne dla dzisiejszych narzędzi; zalecany wpis w decyzjach jako zaakceptowane ryzyko z triggerem „nowe pole tekstowe na allowliście”. |
| 05 persona w turze | **Zamknięty** | `tests/test_persona_catalog.py:71-88`: tura z dodatkowym `persona_id` nie zmienia `conversation.persona_id`. `routers/conversations.py:76`: `profile_id` od klienta ignorowany (`store.create(..., None)`) do CORE-14. |
| 06 allowlista tool/phase | **Zamknięty** | `client.py:14-18,73-79`, wywołane w Http i Fake; `test_bank_client.py:115` (`../audit`, `?x=`, nieznana faza). |
| 07 Http bez lifespan + seed | **Zamknięty** | `test_bank_client.py:183-213` porównuje `FakeBankClient` z `seed.yaml` (zbiory krotek, przechodzi); `:216` `create_app` z URL buduje klienta Http bez lifespanu. |
| 08 testy maskowania | **Zamknięty** | Parametryzacja (klucze, spacje, 26 cyfr, int), asercje dokładne (`*4321`), property-style. Brakuje przypadku „goły NRB ze spacjami” (patrz REV-03). |
| 09 `SecretStr` | **Zamknięty** | `config.py:26`, `main.py:31` (`get_secret_value`), `test_bot_core_settings.py:73` (repr). |
| 10 błędy 4xx / timeout | **Zamknięty** | `client.py:145-158` (kod z `error.code`, bez ciała); `test_bank_client.py:137` (ReadTimeout → `ToolCallError`), `:158` (4xx). |
| 11 dokumentacja/proces | **Zamknięty** | `review-decisions.md` ma wpisy IND-REV-01…11 z dyspozycją koordynatora; roadmapa CORE-07 Done spójna z kodem. |

## CORE-06

| REV | Status | Dowód |
|---|---|---|
| 01 zgoda „tak, ale nie…” | **Zamknięty (jedna uwaga)** | `consent.py:101-130`: affirm tylko dla całej frazy z `_AFFIRM` albo startera + jawnej listy wypełniaczy; token zaprzeczenia → nigdy affirm. Próba 33 wypowiedzi: „tak, ale nie teraz”, „ok nie rób tego”, „tak nie wiem”, „jasne że nie”, „pewnie nie”, „nie, tak”, „TAK ALE NIE”, „tak bez”, „tak czekaj”, „ok jednak nie”, „tak, jednak anuluj”, „tak ale wolę jutro” → wszystkie `unclear`. **Uwaga:** `tak?` nadal daje `affirm` (zalecałem `unclear`). Test `test_flows_consent.py:52-57` wprost wyłącza ten przypadek z asercji, więc to świadoma decyzja, ale test „denial_or_hedge…” jest wtedy częściowo tautologiczny. Ryzyko: pytajne „tak?” uruchamia **permanentne** zastrzeżenie. Zalecenie: `?` po „tak/ok” → `unclear`, albo zapis akceptacji przez właściciela. |
| 02 `start_flow` bez callera | **Zamknięty (zmiana statusu)** | `rg` na `347bc0c`: `start_flow` poza silnikiem nie ma wywołań; `turns.py:46` tylko kontynuuje. Roadmapa `docs/roadmap.md:81` mówi „Done — wpięcie w CORE-05”, a CORE-05 jest Planned. To druga opcja z recenzji, więc akceptuję, ale etykieta „Done” jest optymistyczna; sensowniejsze „Done (silnik) — start w CORE-05”. Brak testu E2E przez `POST …/turns` do czasu CORE-05. |
| 03 wyścig tur | **Zamknięty** | `engine.py:42-53,56,81` (`asyncio.Lock` per rozmowa) + faza `committing` ustawiana przed pierwszym `await` (`:297-300`). Próba przez prawdziwy `HttpBankClient`: tak‖nie → 1 commit, „Zastrzegłam”, druga tura `None`; nie‖tak → odmowa, 0 commitów; tak‖tak → 1 commit. Test w repo `test_flows_block_card.py:402` jest słaby (asercje `<= 1` i `>= 1`, nie wyklucza „zastrzegłam” + „nie zastrzegam” razem; nie liczy commitów po stronie banku). Zachowanie poprawne, test nie wystarcza jako regresja. |
| 04 R-10 przy `ToolCallError` | **Zamknięty** | `engine.py:324-326` (`(TimeoutError, ToolCallError)` → `_uncertain_after_commit_timeout`, jedno GET, bez ponowienia commita). Próba: transport wykonuje commit w banku, potem rzuca `httpx.ReadTimeout` → „Zastrzegłam…”, dokładnie 1 commit i 1 GET. |
| 05 testy R-10 / idempotencja | **Częściowo** | Zamknięte: `_CommitThenLoseResponseBank` (`:311-399`) wykonuje commit w banku, potem gubi odpowiedź (karta `blocked`, 1 commit, 1 GET); „drugie tak po completed” (`:442`). **Brak:** testu przez ścieżkę `ToolCallError` (httpx ReadTimeout) w repo (mój test próbny to pokrywa, nie jest w repo); wygaśnięcia po stronie banku (`confirmation_expired` z commit, `engine.py:333`); not-owner nadal przez prywatne `_prepare_block` (`:201,234`). |
| 06 prompt z `effect` | **Zamknięty** | `engine.py:227-256` (porównanie `last4`/`card_type`, rozbieżność → `effect_mismatch`, prompt z `effect`). |
| 07 pętla dopytań / hook | **Częściowo** | Zamknięte: limit `_MAX_CLARIFY=2` → anulowanie (`engine.py:279-289`). **Niezamknięte:** `turns.py:48-52` nadal połyka wyjątek z `continue_flow` i idzie ścieżką normalną (stan flow zostaje); brak rozpoznania „konsultant/fraud” w `awaiting_confirmation`. Recenzja sama zaznaczyła, że pełny sens ma to z CORE-09. |
| 08 higiena | **Częściowo** | Engine używa `time.monotonic` (`engine.py:41`); Fake sprawdza `conversation_id` w `get_confirmation` (`client.py:270`). `FakeBankClient` nadal liczy TTL przez `time.time()` (`:273,307,335`); `FlowStateStore` bez wygaszania. Drobne. |

## Szczególnie blokery — podsumowanie

- **PromptSafeResult jako droga do promptu:** zamknięty strukturalnie (wszystkie ścieżki klienta), nieegzekwowany typem. Zalecany test strażnik, gdy pojawi się CORE-08.
- **Maskowanie sekretów / NRB / IBAN:** zamknięty, jedna resztkowa luka (goły NRB ze spacjami).
- **Zgoda „tak, ale nie…”:** zamknięty; `tak?` pozostaje affirm.
- **Wyścig tur:** zamknięty (zweryfikowane uruchomieniem), test w repo za słaby.
- **R-10:** zamknięty (zweryfikowane uruchomieniem przez prawdziwy `ReadTimeout`).

## Pozostałe do zrobienia (nieblokujące merge; do `review-decisions.md`)

1. `tak?` → `unclear` (lub jawna akceptacja właściciela); poprawić test, by nie wyłączał przypadku.
2. Maskowanie: goły NRB ze spacjami/myślnikami; zamknąć regex tekstu swobodnego albo wpisać akceptację ryzyka z triggerem.
3. Wzmocnić test wyścigu (liczenie commitów po stronie banku, wykluczenie dwóch sprzecznych odpowiedzi); dodać do repo test R-10 przez `httpx.ReadTimeout` oraz wygaśnięcie po stronie banku.
4. `turns.py`: rozstrzygnąć stan po wyjątku w `continue_flow` (CORE-09 lub teraz).
5. Roadmapa CORE-06: etykieta „Done (silnik) — start w CORE-05”; po CORE-05 dodać test E2E przez `POST …/turns`.
6. CORE-08: test strażnik, że kod promptu nie sięga po `data_for_code`.
7. IND-REV-04 (CORE-07) i IND-REV-07/08 (CORE-06) są w `review-decisions.md` oznaczone `verified` mimo częściowej realizacji; zmienić na „verified (partial)” z follow-up.

## Ograniczenia tej weryfikacji

- Nie weryfikowałem warstwy UI ani CI w chmurze (Gitleaks, job Python na GitHubie); lokalnie odtworzone kroki Python zielone.
- Maskowanie sprawdzałem na wejściach wymyślonych przeze mnie; allowlista pól jest główną kontrolą, a regexy to defense-in-depth.
