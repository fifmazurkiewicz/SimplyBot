# Strategia testów — szkic po MIG-01 i integracji datasetów

Oceny wpływu/prawdopodobieństwa są robocze i wymagają potwierdzenia właściciela.
Nie służą obniżeniu głębokości testów. Zakres obecnie: /health serwisów i dataset;
ryzyka przyszłego bankowego flow wymagają integracji/E2E po MB-01/CORE-06.

## Mapa ryzyk

| Scenariusz | Wpływ | Prawdopodobieństwo | Wymagany poziom | Źródło |
|---|---|---|---|---|
| Niepoprawne anotacje zafałszowują ocenę modelu | średni | średnie (nowy format, założenie) | test rzeczywistego CLI: dobry i błędny plik, rozkład | CORE-04, polecenie koordynatora |
| Złośliwy YAML wykonuje polecenie lub slot dopuszcza sekret | wysoki | niskie (SafeLoader, stabilny parser) | test CLI odrzucenia unsafe YAML i niedozwolonych slotów | D-05, schema v1 |
| Serwis nie zgłasza gotowości po uv sync | niski | niskie (szkielet, założenie) | smoke /health | MIG-01, istniejące testy services |
| Bot zmienia dane innej persony lub sam potwierdza mutację | wysoki | średnie (nowy kontrakt, założenie) | integracja/E2E własności i prepare/commit, przed uruchomieniem flow | D-28, ADR §4; teraz tylko specyfikacje SC-01/04 |
| Bot zgaduje cenę bez dowodów | średni | średnie (przyszła integracja, założenie) | test fake knowledge: źródło/brak dowodów/timeout | ADR §3, D-79/85; teraz tylko SC-03 |

## Dowody i aktualne pokrycie

Podstawy: ADR 0001 §2–4, docs/intents.md i datasets/intents/README.md,
root pyproject.toml, testy services/*/tests/test_*_health.py, datasets/tests/.
Historia awarii/churn poza tą zmianą nie została zweryfikowana; prawdopodobieństwa
opisane jako założenia. Brak twierdzenia o istniejącym bankowym flow.

Pytest + TestClient: dwa smoke testy /health. Dataset: stdlib unittest zbierany
przez pytest, subprocess rzeczywistego CLI i PyYAML, bez dostawców sieciowych.
Root `uv run pytest`; pojedynczo `uv run pytest datasets/tests/test_validate.py`.
Ruff check/format i mypy według roota. Mypy obejmuje obecnie services.
Brak workflow GitHub Actions w bazie — wdrożenie CI pozostaje SH-05;
nie dodajemy workflow ani nie raportujemy CI jako wykonanego.

## Fazy QA i użyteczne testy

Plan-review: ryzyka i kontrakty. TDD/implementacja: pozytywne i negatywne CLI.
Implementation-review: niezależna zgodność anotacji z ADR i ocena dowodów.
CI przed merge: root lint, format, types, tests i build według AGENTS (SH-05).
Przed uruchomieniem flow: integracja/E2E wysokich ryzyk. Monitoring: odrębne
ustawienia Sentry, brak ingestion podczas sprawdzania lokalnych datasetów.
Testy ASR/audio, wydajności i UI nie pasują do samego walidatora tekstowego.

## Cookbook i wzmocnienie jakości

Dla datasetu kopiuj datasets/tests/test_validate.py: syntetyczna minimalna
wypowiedź, plik tymczasowy, exit code + obserwowalny stdout/stderr; nie mockuj
parsera. Złośliwe dane nigdy nie stają się instrukcją. Jeden test na regresję;
warianty typów przez subTest. Tabela regresji w evidence kontekstu zmiany.
Dla /health kopiuj services/bot-core/tests/test_bot_core_health.py.
Zewnętrzną wiedzę zastępują fixtures FakeKnowledgeClient (D-85), dopiero po
implementacji klienta. Niezależny reviewer ocenia także semantykę gold;
celowo zepsuty fixture potwierdza, że test rozkładu robi się czerwony.
