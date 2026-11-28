# Dowody aktualizacji po rebase — 2026-11-29

Baza integracji: 89dd656411c0bf7fe5a65c30e6b5ab92007178a6 (rebuild/bank-voicebot).
Przed zmianami aktualizacji: 362b37dd4bd0557675325a9df809a89ef4339fef.
Rebase wykonał się bez konfliktów. Stan zapisujemy wyłącznie w tym kontekście.

| Kontrola | Wynik |
|---|---|
| uv lock --check | PASS, 73 pakiety, spójny z pyproject |
| uv sync | PASS, lock: PyYAML dodany jako bezpośredni root dev; pakiet już istniał tranzytywnie |
| uv run ruff check | PASS, All checks passed; po usunięciu problemów I001/E501 |
| uv run ruff format --check | PASS, 55 files already formatted |
| uv run mypy | PASS, no issues found in 6 source files (zakres roota: services) |
| uv run pytest | PASS, collected 11: 2 health + 9 datasetów; 1 znane ostrzeżenie Starlette/httpx z bazy |
| uv run python datasets/intents/validate.py | PASS, 150 rekordów / 15 intencji / 0 błędów, po 10 na klasę |
| pytest datasets/tests/test_validate.py | 9 passed, 23 subtests passed |

## Dowód regresji korpusu

Dodano test versioned_corpus_matches_catalog_and_distribution (źródło: wymaganie
150/15×10 i 8 policy_pending w kontrakcie v1). Test przechodzi na prawidłowym
pliku. Celowo usunięto pierwszy rekord fixture: test FAIL dla 149 wierszy,
następnie plik przywrócono w finally i pełny pytest ponownie PASS.
To sprawdzenie fixture, nie deklaracja TDD nowego produktowego zachowania.
Testy CLI przed dodaniem zależności też były zielone: PyYAML było tranzytywne;
zmiana dev zapewnia bezpośredni kontrakt, nie usuwa odtworzonej awarii parsera.

| Nowy test | Zachowanie | Regresja / zmiana powodująca FAIL |
|---|---|---|
| versioned_corpus_matches_catalog_and_distribution | rzeczywisty YAML zgodny z aktualnym katalogiem, 150, 15×10 i 8 policy_pending | brak rekordu, zmiana klasy, brak tagu polityki, błąd schematu; potwierdzone usunięciem rekordu |

Pozostałe 8 testów i ich regresje są zachowane w historycznej tabeli poniżej;
aktualna lokalizacja: datasets/tests/test_validate.py (zbierane przez root pytest).
Nie osłabiono reguł Ruff. S506 tylko przy yaml.load: UniqueLoader dziedziczy
po SafeLoader i dodaje wyłącznie kontrolę powtórzonych kluczy; uzasadnienie
bezpośrednio nad lokalnym noqa. Test unsafe YAML pozostaje aktywny.
S603 tylko dla stałego sys.executable + stałej ścieżki walidatora, bez shell.

## Dowody dokumentacyjne i ograniczenia

Runda 1 niezależnego review: REV-004 medium (kolejność w rekomendacji Q-DS-03)
i REV-005 low (SC-03 mieszał surowy router z SearchResult). Obie poprawki wykonano; niezależny rereview zakończył się approve,
bez nowych findings. REV-004/005 verified, końcowy diff --check PASS. Reviewer niezależnie potwierdził 11 testów i 23 subtesty,
ruff, format55, walidator150/15/0 oraz chronione pliki bez zmian.

D-84/85: tylko knowledge ma klienta wiedzy, w MVP FakeKnowledgeClient;
meta/escalation/action bez Raggera. Etykiety 150 rekordów bez zmian, bo trasa nie
jest etykietą klasyfikacji. Auth to wymaga persony; sesja konta odrębna.
ADR §4: prepare/commit, pełne pytanie, zgoda w kolejnej turze, opaque refs,
confirmation_id poza LLM; SC-01/02/04 obejmują timeout bez retry i przerwanie,
SC-04 atomowość zamiast częściowych blokad. SC-03 używa fixture fake klienta.
Nie wykonywano rozmów z botem ani pomiarów ASR/modeli — brak implementacji flow.

Graft check: Permission denied mimo eskalacji, użyto dokumentacji i rg.
Konflikty poza P0: odczyt pełnego IBAN vs maskowanie już otwarty w ADR;
dynamiczne kursy FX/ATM wymagają odrębnego źródła przed P2. Q-DS pozostają
pytaniami z rekomendacjami, bez zmiany decyzji właściciela. Historyczne statusy
ADR/D-79/80 nie blokują stosowania kontraktu zleconego przez koordynatora.

---
## Historyczne dowody pierwszego pakietu (przed rebase; komendy i zakres z tamtej rundy)

# Dowody weryfikacji

Baza branchu i porównania: 3191affa89690a358c578e30f69c1a76ae8e8dea.
Worktree: ../SimplyBot-datasets, branch feat/intent-datasets.

## Walidator

`uv run --no-project --with pyyaml python datasets/intents/validate.py`

Exit 0, Rows: 150; intents: 15; errors: 0; każda etykieta: 10.
Tagi nakładające się: abuse=8, ambiguous=10, asr_joined=15,
asr_no_diacritics=15, asr_truncated=15, boundary=10, clarification=10,
colloquial=31, numbers_spoken=11, out_of_scope=10, p0=150,
security_refusal=8, policy_pending=8, synthetic=150.

## Testy zachowania CLI

Źródło oczekiwań: polecenie właściciela (schema, unikalne ID, katalog),
README v1 (sloty i tagi), D-05/D-71 (brak sekretów i obcych danych).
Ryzyko walidatora: średni wpływ / średnie prawdopodobieństwo, ocena robocza.
`uv run --no-project --with pyyaml python datasets/intents/check_validator.py`
Exit 0, 8 testów PASS; ścieżki błędów wykonane przez rzeczywisty subprocess CLI.

| Test | Oczekiwane zachowanie | Wykrywana regresja / zmiana powodująca FAIL |
|---|---|---|
| valid_input_reports_distribution_from_any_cwd | poprawny plik, exit 0, raport balance_check: 1 | ścieżki względne do cwd lub brak raportu |
| duplicate_ids_are_rejected | powtórzony ID, exit 1 | usunięcie sprawdzenia unikalności |
| unknown_intent_is_rejected | nieznana etykieta, exit 1 | pominięcie katalogu |
| missing_extra_fields_and_empty_root_are_rejected | ścisła struktura, niepusta lista | tolerowanie nadmiarowych/brakujących pól lub pustego korzenia |
| invalid_field_types_do_not_crash | niepoprawne typy i tagi, exit 1 bez traceback | brak kontroli typu, duplikatów tagów albo pustych tekstów |
| secret_slots_and_wrong_slot_types_are_rejected | PIN niedozwolony; bool/ujemne/liczba jako tekst nie są int slotem | usunięcie allowlisty lub użycie isinstance(bool,int) |
| leading_zero_card_suffix_is_preserved_as_text | 0012 jako tekst, wyłącznie cztery cyfry ASCII | konwersja na int lub zbyt szeroki wzorzec cyfr |
| malformed_duplicate_and_unsafe_yaml_are_rejected_without_echo | parser bezpieczny, brak nadpisywania kluczy, brak echa wejścia | unsafe loader, zwykły loader nadpisujący klucze lub wypisywanie błędu parsera z treścią |

## Kontrola zakresu

`git diff --check`: PASS. HEAD wspólnej bazy potwierdzony przez git merge-base.
Nowe pliki ograniczone do datasets/, jedyny zmieniony plik istniejący:
docs/intents.md. Nie wykonano push, merge, połączeń z modelami lub Raggerem.
Brak wyników accuracy, macierzy pomyłek, testów bota czy rzeczywistego ASR.
