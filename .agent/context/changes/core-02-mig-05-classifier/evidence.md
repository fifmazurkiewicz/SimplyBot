# CORE-02 + MIG-05 — dowody

## Bazowe CI
Commit e0ccc3f3a1cf1b9b8c7504af2616a1449f803fee, PR #3.
https://github.com/fifmazurkiewicz/SimplyBot/actions/runs/46237096906
`gh run view 46237096906 --json status,conclusion,jobs`: completed / success.
Python lint, format, mypy, pytest, build: success; UI lint, format, types,
tests, build: success; Gitleaks: success. To dowód stanu bazowego, nie nowych
testów klasyfikatora, które jeszcze nie powstały.

## Narzędzia i zakres
Graft check: exit 126 Permission denied, identycznie po eskalacji.
Nie wykonywano deep index, instalacji ani płatnych API. Klucz nieznany.
Brak zmian product code na etapie przygotowania; review implementacji
pozostaje do wykonania po implementacji. Dokumenty sprawdzono w tej sesji.

## Uzgodnienie odrzuconej próby eval
Pierwszy właściwy eval: stopped_unknown_cost, 1/160; rezerwa 0.006318 USD.
Następnie niepłatne GET /key: HTTP200, account_usage=0 i usage_daily=0;
GET /models: model obecny, aktualne ceny input0.825/output4.125 USD/M,
supported_parameters bez parallel_tool_calls. Pierwotne caps0.75/3.75
wykluczały aktualną cenę; request nie został rozliczony.
Koordynator jawnie zaakceptował reconciliation i eval0.94 USD (odpowiedź
„Akceptuję uzgodnienie i eval w 0.94 USD”). Historia zachowana: odrzucony
raport core-02-rejected-attempt.json, wpis ledger state=unbilled, cost=0.
Price caps i reservation używają nowych cen, zbędny parallel_tool_calls usunięty.
Nie wykonano automatycznego retry. Rezerwa wcześniejszego błędnego testu
0.0063075 USD pozostaje konserwatywnie w task upper bound zgodnie z akceptacją.

## Testy i bramki (przed końcowym pomiarem)
- T1 red: ModuleNotFoundError llm_classifier; następnie 25 pass.
- T2 red: create_app nie przyjmował classifier (7 fail); następnie testy serwisu pass.
- T3 red: brak evaluate.py; następnie metryki i ledger pass.
- Deliberate-break: zmiana izolacji knowledge na dowolną trasę poza meta:
  2 failed /1 passed (action/escalation wyszukały pusty query). Przywrócono kod.
- Review regressions: query/cytat oraz replay red→green; lock/report red→green.
- Ostatnia pełna kontrola: 112 passed +30 subtests; mypy strict 44 files pass;
  build obu pakietów sdist/wheel pass w /tmp/simplybot-core02-dist.
- Znane ostrzeżenie Starlette/httpx pozostaje (bez nowej zależności).
- Testy mają guard przeciw live HTTP; CLI subprocess ma kompletny sandbox.

## Tabela regresji (parametry to warianty tej samej reguły)
Nazwy skrócone; pełne nazwy i źródła w test_bot_core_classifier.py,
test_bot_core_classifier_turns.py i datasets/tests/test_evaluate.py.

| Test | Zachowanie / źródło | Regresja i zmiana, która go psuje |
|---|---|---|
| explicit_card_hint | D-92, jawne last4 i route lokalna | konwersja do int gubi zero |
| multiple_intents_have_no_primary | D-90 | wybór pierwszej etykiety |
| confidence_threshold | CORE-02 | zmiana >= na > |
| untrusted_model_data | R-06/07, katalog | zniesienie extra-forbid/walidacji slotów |
| search_query_cannot_forward | ADR §3/R-09 | przesłanie arbitrary model query |
| http_failure | klient jedna próba | retry lub ujawnianie provider body |
| missing_or_truncated_tool | structured contract | przyjęcie odpowiedzi niekompletnej |
| client_returns_usage | budżet właściciela | utrata usage.cost lub repr klucza |
| missing_key | design | sieć bez konfiguracji |
| timeout_is_sanitized | ADR §5 | wyciek wyjątku lub retry |
| tool_protocol | MIG-05/R-07 | dopuszczenie innego/nadmiarowego tool/duplikatów JSON |
| missing_usage | limit kosztu | zwolnienie rezerwy bez rachunku |
| nonknowledge_routes | D-84 | knowledge na action/escalation/meta (deliberate-break red) |
| multiple_asks_where_to_start | D-90 | koniec rozmowy po thanks+goodbye |
| uncertain_knowledge | próg CORE-02 | wyszukiwanie mimo dopytania |
| slow_classifier | R-11/13 | blokowanie loop lub brak final/filler |
| knowledge_uses_safe_query | ADR §3 | przesłanie PII/model raw query |
| llm_knowledge_default_fixture | walking skeleton | canonical query nie pasuje do dowodów |
| exact_sets_single_matrix | gold v1.1 | flatten multi, ukrywanie failed rows |
| budget_reserves_before_spend | limit0.95 | post-hoc zamiast preflight, granica >= |
| crash_or_missing_usage | budget safety | zwolnienie rezerwy po restarcie |
| underestimated_cost | budget safety | kontynuacja po niedoszacowaniu |
| concurrent_evaluation | budget safety | zdjęcie flock |
| budget_denial_prevents_http | budget safety | POST przed reserve |
| cli_without_key | design | fikcyjna accuracy zamiast unmeasured |
| restarting_settled_ledger | jedna próba/gold | replay lub nadpisanie raportu przy lock denial |
| manually_reconciled_unbilled | jawna akceptacja | dopuszczenie nierozliczonego kosztu zamiast cost0 |
| settings key alias | kontrakt OPENROUTER_API_KEY | pominięcie aliasu/pokazanie SecretStr |
