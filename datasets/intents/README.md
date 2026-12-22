# Zbiór intencji v1.1 (CORE-04, CORE-16)

160 ręcznie opracowanych, syntetycznych wypowiedzi PL; pojedyncza tura bez
wcześniejszego dialogu. To gold do ewaluacji; same anotacje nie są wynikiem pomiaru modelu.
Wyniki i macierze CORE-02 znajdują się w reports/. Nie używać jako few-shot/treningu i testu
jednocześnie. Przykłady w docs/intents.md są innymi tekstami, lecz parafrazy
są bliskie — niezależna przyszła wersja powinna pochodzić z nowych źródeł.
Nie są to prawdziwe transkrypcje ani nagrania ASR; błędy ASR są symulowane.

## Schemat YAML

Korzeń: niepusta lista rekordów. Każdy rekord ma dokładnie sześć pól:

| Pole | Typ / kontrakt |
|---|---|
| id | unikalny tekst INT-NNN, stabilny; INT-001…150 zachowane z v1 |
| text | niepusty tekst wypowiedzi; nie poprawiamy błędów ASR |
| expected_intent | identyfikator P0 lub lista ≥2 różnych identyfikatorów P0; kolejność bez znaczenia |
| expected_slots | mapa jawnych danych; {} gdy brak; brakujących kluczy nie dopisujemy |
| tags | niepusta lista unikalnych tagów z listy poniżej; p0 i synthetic obowiązkowe |
| notes | niepusty komentarz dla anotatora, nie wejście do klasyfikatora |

Sloty są płaskie. channel: app/web; failed_attempts: dodatni int;
card_last4: tekst dokładnie czterech cyfr (zachowuje zero wiodące);
card_type: debit/credit; account_type: personal/savings/business;
fee_topic: atm/card_replacement/account/transfer/card; amount_pln: dodatni int
(tylko pełne złote w v1); date_hint: today/yesterday; repeat_style: slower.
Dozwolone sloty opisuje katalog; dla listy intencji dopuszczamy unię ich slotów.
Mapa pozostaje płaska (D-92); przykłady v1.1 nie zawierają sprzecznych wartości
tego samego slotu. Konflikty wartości wymagają przyszłej wersji kontraktu.
Kwoty słowne normalizujemy do int, końcówki kart do tekstu cyfr.
Nie ma customer_id, card_ref, account_ref, confirmation_id, PIN, hasła, CVV ani potwierdzenia
w schemacie ekstrakcji. Właściwy obiekt i zgoda należą do stanu flow.

## Rozkład

| Intencja | Liczba |
|---|---:|
| login_problem | 10 |
| password_reset | 10 |
| access_blocked | 10 |
| card_lost_stolen | 10 |
| balance_check | 10 |
| fees_question | 10 |
| fraud_report | 10 |
| suspicious_transaction | 10 |
| human_agent | 10 |
| greeting | 10 |
| goodbye | 10 |
| thanks | 10 |
| repeat | 10 |
| unclear | 10 |
| out_of_scope | 10 |
| **Pojedyncze intencje** | **150** |
| Wiele intencji (INT-151…160) | 10 |
| **Razem** | **160** |

Tagi (nakładają się): p0, synthetic, colloquial, asr_no_diacritics,
asr_joined, asr_truncated, numbers_spoken, boundary, ambiguous, clarification,
out_of_scope, abuse, security_refusal, multi_intent. Każda klasa ma przykład bez polskich
znaków, ze zlepieniem i z ucięciem słowa. Tagi opisują planowaną perturbację,
nie potwierdzoną charakterystykę realnego silnika ASR. Rozkład tagów drukuje CLI.

Niejednoznaczność nie jest pretekstem do zgadywania: unclear oznacza dopytanie.
D-88 rozstrzyga „zablokuj kartę” jako unclear/clarification_needed; ta aktualizacja
nie dodaje przykładu ani nowego pola reason.
D-91 zatwierdza 8 rekordów INT-143…150: out_of_scope + abuse/security_refusal,
trasa meta, odmowa bez wiedzy i narzędzi. Usunięto policy_pending; wszystkie
150 pojedynczych rekordów wchodzi do accuracy i macierzy pomyłek (15×10).
Wzmianka o żądaniu PIN przez oszusta jest fraud_report. Nie przechowujemy sekretów.
Intencje P1/P2 nie są negatywami out_of_scope.

## Wiele intencji i ocena (D-90)

INT-151…160 mają listę expected_intent, bez priorytetów. Bot ma zapytać,
od czego zacząć; nie wybiera pierwszego elementu ani nie wykonuje wszystkich
akcji. Dotyczy to także powitania z konkretną prośbą i „dziękuję, do widzenia”.
Przykłady obejmują dwie i trzy intencje, ASR, sloty i potrzebę eskalacji.
Nie wprowadzamy klasy multi_intent: to tylko tag opisujący listę.

Wszystkie 160 rekordów to gold v1.1. Accuracy = liczba dokładnie trafionych
zbiorów intencji / 160; string traktujemy jak zbiór jednoelementowy. Kolejność
listy nie wpływa na ocenę, brak/dodatkowa etykieta to błąd. Osobno raportować
accuracy single (150) i multi (10), precision/recall per etykieta, slot exact
match oraz jakość dopytania. Zwykła macierz pojedynczych klas dotyczy 150
rekordów; multi raportować osobno, bez spłaszczania do jednej „głównej” klasy.
To kontrakt przyszłej ewaluacji, nie implementacja klasyfikatora ani metryk.
Nazwa pliku test-v1.yaml pozostaje dla istniejących odbiorców; wersja anotacji
jest v1.1. Nie porównywać bezpośrednio z wynikiem v1 po filtrze 142 rekordów.

## Uruchomienie

CORE-02: `uv run python datasets/intents/evaluate.py` uruchamia model decyzyjny (D-132)
na wszystkich 160 rekordach (slotów model nie zwraca, więc slot exact match nie jest miarą
jego jakości); `reports/decisions-v1.1.json` i `.md` zawierają
wynik albo jawną blokadę braku klucza, bez wymyślonych metryk. Klucz tylko
lokalnie przez OPENROUTER_API_KEY/.env. Limit pomiaru 0.94 USD;
`reports/decisions-budget.json` to trwały dziennik kosztu, którego nie wolno
resetować przy ponowieniu. Nieznany koszt zatrzymuje pomiar. Szczegóły
bezpiecznego uruchomienia i ograniczeń: ../../docs/installation.md.
Accuracy ocenia pełne rozpoznane zbiory etykiet; osobno zapisano efektywną
intencję po progu i zgodność decyzji o dopytaniu. To nie kalibracja confidence
ani ocena naturalności pytania. Macierz obejmuje 150 pojedynczych tur,
w tym jawną kolumnę błędu/predykcji wielointencyjnej; multi są w wynikach osobno.

Z dowolnego katalogu, podając ścieżkę do skryptu; z korzenia worktree:

```sh
uv run python datasets/intents/validate.py
uv run pytest datasets/tests/test_validate.py
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest
```

PyYAML jest w grupie dev roota (uv sync); test CLI zbiera root pytest.
Samodzielnie bez projektu nadal działa:
`uv run --no-project --with pyyaml python datasets/intents/validate.py`.
To jedyna zależność walidatora spoza stdlib.
Opcjonalny argument pozycyjny wskazuje inny YAML, --intents inny katalog.
Ścieżki domyślne są względem skryptu. Exit 0: poprawny kontrakt, exit 1: błąd.
Walidator sprawdza strukturę, typy, ID, słownik intencji, sloty i tagi;
odrzuca też duplikaty kluczy YAML i niebezpieczne znaczniki. Nie interpretuje
tekstu jako instrukcji, nie uruchamia narzędzi bankowych ani modeli.

Walidacja nie ocenia trafności semantycznej ani jakości klasyfikatora i nie
wymusza rozkładu 160/150+10 dla każdego wejścia. Ten rozkład sprawdza review
wersji v1.1; CLI go raportuje. Liczniki klas obejmują każde wystąpienie etykiety,
więc ich suma przekracza liczbę tur. Scenariusze w ../scenarios/ wymagają osobnego
uruchomienia z działającym botem. Przed oceną modeli zablokować wersję anotacji; decyzje Q-41…47 przyjęto
w D-86…92.

## Trasy i granice danych (ADR 0001, D-79/80/84/85)

Intencja nie jest trasą. Schema v1.1 zachowuje sześć pól i dotychczasowe etykiety;
przyjęta zmiana routingu nie zmienia oczekiwanej klasy wypowiedzi.

| Trasa | Intencje P0 | Wiedza / narzędzia |
|---|---|---|
| knowledge | login_problem (porada), fees_question | FakeKnowledgeClient w MVP; search_query bez historii i po redakcji PII; bez narzędzi bankowych |
| action | password_reset, access_blocked, card_lost_stolen, balance_check, fraud_report, suspicious_transaction | odczyty/prepare dla LLM, commit tylko maszyna stanów; bez wiedzy |
| meta | greeting, goodbye, thanks, repeat, unclear, out_of_scope | lokalny dialog, dopytanie lub odmowa; bez wiedzy i narzędzi |
| escalation | human_agent; zakończenie po fraud/niezrozumieniu | zapis powodu i koniec rozmowy; bez wiedzy i narzędzi LLM |

Pełny kontrakt i wymaganie persony: ../../docs/intents.md. D-84 zamyka dawną
kwestię wyjątków dla meta. Nie ma etykiet search_query w v1: to osobny kontrakt
CORE-02, a nie slot jawnie wypowiedziany przez użytkownika. Dane scenariuszy
nie stają się profilem w prompcie; opaque refs wybierane wyłącznie z narzędzi.
