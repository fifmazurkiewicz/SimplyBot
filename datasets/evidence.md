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
