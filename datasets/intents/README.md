# Zbiór intencji test-v1 (CORE-04)

150 ręcznie opracowanych, syntetycznych wypowiedzi PL; pojedyncza tura bez
wcześniejszego dialogu. To materiał do przyszłej ewaluacji, nie wynik pomiaru
modelu ani gotowa macierz pomyłek. Nie używać jako few-shot/treningu i testu
jednocześnie. Przykłady w docs/intents.md są innymi tekstami, lecz parafrazy
są bliskie — niezależna przyszła wersja powinna pochodzić z nowych źródeł.
Nie są to prawdziwe transkrypcje ani nagrania ASR; błędy ASR są symulowane.

## Schemat YAML

Korzeń: niepusta lista rekordów. Każdy rekord ma dokładnie sześć pól:

| Pole | Typ / kontrakt |
|---|---|
| id | unikalny tekst INT-NNN, stabilny w wersji v1 |
| text | niepusty tekst wypowiedzi; nie poprawiamy błędów ASR |
| expected_intent | pojedynczy identyfikator z nagłówka P0 w docs/intents.md |
| expected_slots | mapa jawnych danych; {} gdy brak; brakujących kluczy nie dopisujemy |
| tags | niepusta lista unikalnych tagów z listy poniżej; p0 i synthetic obowiązkowe |
| notes | niepusty komentarz dla anotatora, nie wejście do klasyfikatora |

Sloty są płaskie. channel: app/web; failed_attempts: dodatni int;
card_last4: tekst dokładnie czterech cyfr (zachowuje zero wiodące);
card_type: debit/credit; account_type: personal/savings/business;
fee_topic: atm/card_replacement/account/transfer/card; amount_pln: dodatni int
(tylko pełne złote w v1); date_hint: today/yesterday; repeat_style: slower.
Dozwolone sloty dla każdej intencji opisuje katalog; pozostałe mają {}.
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
| **Razem** | **150** |

Tagi (nakładają się): p0, synthetic, colloquial, asr_no_diacritics,
asr_joined, asr_truncated, numbers_spoken, boundary, ambiguous, clarification,
out_of_scope, abuse, security_refusal, policy_pending. Każda klasa ma przykład bez polskich
znaków, ze zlepieniem i z ucięciem słowa. Tagi opisują planowaną perturbację,
nie potwierdzoną charakterystykę realnego silnika ASR. Rozkład tagów drukuje CLI.

Niejednoznaczność nie jest pretekstem do zgadywania: unclear oznacza dopytanie.
„Zablokuj kartę” wymaga dopytania, ale jego etykieta jest otwarta (Q-DS-04);
nie wchodzi do gold v1.
Zrozumiałe wyłudzenia mapujemy roboczo do out_of_scope + abuse/security_refusal
(Q-DS-07); wymagają odmowy, nie odczytu danych. Te 8 rekordów ma dodatkowo
tag policy_pending i do decyzji właściciela nie może wejść do końcowego accuracy
ani macierzy pomyłek. Oceniać je osobno jako jakościowy test bezpiecznej odmowy.
Po ich odfiltrowaniu pozostają 142 rekordy: 14 klas po 10 i out_of_scope z 2.
Zbalansowanie 15×10 dotyczy pełnego pakietu, nie ostatecznego gold po filtrze. Wzmianka o żądaniu PIN przez
oszusta jest fraud_report. Nie przechowujemy wartości rzeczywistych sekretów.
Nierozstrzygnięty multi-intent i konflikt A-09/A-27 są opisane jako pytania,
a nie arbitralne twarde etykiety. Intencje P1/P2 nie są negatywami out_of_scope.

## Uruchomienie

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
wymusza rozkładu 150/15×10 dla każdego wejścia. Ten rozkład sprawdza review
wersji v1; CLI go raportuje. Scenariusze w ../scenarios/ wymagają osobnego
uruchomienia z działającym botem. Przed oceną modeli rozstrzygnąć Q-DS-xx,
zablokować wersję anotacji i oddzielić wyniki niepewnej polityki od zwykłego
accuracy; raportować precision/recall per klasa, pomyłki i slot exact match.

## Trasy i granice danych (ADR 0001, D-79/80/84/85)

Intencja nie jest trasą. Schema v1 zachowuje sześć pól i dotychczasowe etykiety;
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
