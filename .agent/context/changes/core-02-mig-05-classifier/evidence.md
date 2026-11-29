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

## Diagram Archify
Workflow docs/architecture/core-02-classification.json + .html, kod przypięty
na 1644e7cd6c3cf3ef88f73cb087063f99ad7dcda2 (zachowany w repo).
Finalize: validate, deliver, strict check, browser-check pass; 0 diagnostics.
Chrome pipe nie działał w sandboxie, eskalowany finalize przeszedł bez zmiany
źródła. visual_review=not_requested; nie deklarujemy ręcznej oceny wyglądu.
Specification sha256 e39042d014994d2c017167c9d179cadd82a48af26b97f85ba82b5fb286e45a19.
Artifact sha256 57655b8939eb870b4fb7788fadde4a92c1285f231a47aec1a5b1c820c1fda785.
Kompletne lokalne receipts ignorowane dla tego sluga; dwa artefakty zachowane.
Viewer UI English fallback jawnie opisany w karcie diagramu.
Powiadomienie aktualizacji: cache 2026-11-28T19:38:12.966Z, Archify3.0.1→3.3.2;
bez instalacji/aktualizacji skill.

REV-006 po poprawie cytowań: nowy finalize4/4pass,0diagnostics.
Final specification sha256 eaf8049da426c26dffab1f1f30722bd040f4db2770ec716631cc91806108cc1f.
Final artifact sha256355e8800ae222563c564abfba7e33abfd8ea8f7bce87332d494e9bc3c25b2fc8.
Poprzednie hashe opisują wcześniejszy snapshot, nie końcowy artefakt.

## Pełny gold v1.1 — final
- complete160/160,156/160exact-set=97.5%; single146/150=97.3333%, multi10/10.
- slot exactmatch i clarification agreement97.5%; precision/recall i macierz
  150single w JSON/Markdown. Macierz ma osobną kolumnę error/multi.
- 4 błędy provider output: INT007/026/028 invalid classification; INT074 invalid tool.
  Błędy pozostają w mianowniku i bez retry. Nie dostrajano promptu na gold.
- Security refusal8/8out_of_scope; to ocena klasyfikacji syntetycznych przykładów,
  nie dowód odporności wszystkich flow na ataki.
- 160unikalnychID; ledger160settled +2unbilledcost0; suma Decimalusage0.25779225USD.
- Końcowy niepłatny GET/key HTTP200: usage i usage_daily0.25779225USD, dokładnie
  zgodne z ledger. Zatem rejected attempts nie powiększyły rachunku.
- Zachowany ostrożny prior reserve0.0063075USD daje upperbound0.26409975USD<0.95.
- Gold sha256cf5a33194789f622dc0d46562a331a2c1f3be10e44ff10342c3d6c4570f6d6b5;
  prompt/schema hash w raporcie. Model google/gemini-3.8-flash, threshold0.75.
- Ograniczenia: syntetyczne pojedyncze tury, zbliżone do katalogu; brak audio i historii,
  brak pomiaru latencji online; confidence bez kalibracji. Progu sukcesu MVP jeszcze
  nie ustalono (D-76). Action/escalation czekają na CORE-05/06.
- Końcowe quality gates lokalne:112tests+30subtests,ruffcheck/format,mypy44files,
  sdist+wheel obu pakietów. Sentry pozostaje wyłączone (SH-09), Graft niedostępny.

## Push i CI
Commity implementacji 1644e7c oraz raportu 2099d73 wypchnięto wyłącznie
na origin/feat/s1-classifier. PR #3 pozostaje draft; bez merge i force push.
GitHub Actions 46293348229: completed/success; Gitleaks, Python (lint,
format, mypy, tests, build) i UI (lint, format, types, tests, build) success.
https://github.com/fifmazurkiewicz/SimplyBot/actions/runs/46293348229
Canonical progress i plan zamknięto po tym dowodzie; board odświeżony potem.
