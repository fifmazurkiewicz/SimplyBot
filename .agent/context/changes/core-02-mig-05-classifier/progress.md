# CORE-02 + MIG-05 — postęp

Stan bieżący 2026-11-29: T1 Done, T2 Done, T3 In progress.
Kod i testy gotowe; pomiar/review diagramu/końcowe CI w toku.
Spec i plan: zaakceptowane przez koordynatora.

## Historia przygotowania (przed restartem)

- [x] Potwierdzono czysty feat/s1-classifier na e0ccc3f.
- [x] Otwarto draft PR #3 do main przed zmianami:
  https://github.com/fifmazurkiewicz/SimplyBot/pull/3
- [x] Zweryfikowano bazowe CI 46237096906: success (Python, UI, Gitleaks).
- [x] AGENTS, port klasyfikatora i odbiorcy, katalog, ADR, D-11/27/90,
  dataset v1.1 i strategia testów przeczytane. Graft Permission denied;
  użyto rg i dokumentów, bez instalacji.
- [x] Zapisano frame, research i konkretny projekt do przeglądu design.md.
- [x] Przegląd specyfikacji: zaakceptowane przez koordynatora.
- [x] Plan implementacji i plan-review.
- [x] TDD, implementacja, konfiguracja i diagram (Archify4/4pass).
- [ ] Testy, lint, typecheck, build i eval.
- [ ] Implementation-review, roadmap Done i końcowe CI.

Koszt płatnych API: 0 USD. Klucz nie został odczytany; dostępność nieznana.
Nie zmieniono kodu aplikacji ani modułów cursora. Brak zatwierdzonego planu:
tablica zmiany jeszcze nie powstaje, roadmapa pokazuje In progress.

Wymagana bramka: .agents/skills/brainstorming/SKILL.md, Architectural:
„the human partner reviews and approves the written spec, then reviews the
written implementation plan and selects its execution method”.
Przygotowano materiał do tej decyzji, bez deklarowania implementacji jako Done.

## Wznowienie — 2026-11-29
Specyfikacja i plan: zaakceptowane przez koordynatora; polecenie kontynuacji
upoważnia do przejścia bramek bez zatrzymywania. Metoda native + świeży reviewer.
Plan i plan-review zapisane; approve. Użyto writing-plans, plan-review,
implementation, tdd, behavioral-tests, fastapi, archify i test-strategy.
T1/T2 wdrożone: klient, walidacja, próg i D-90, integracja main/CLI/SSE,
izolacja tras, filler/timeout klasyfikacji. T3 eval i ledger z testami gotowe.
Red: brak llm_classifier (T1), create_app nie przyjmował classifier (T2),
brak evaluate.py (T3). Green po wdrożeniu. 99 testów +30 podtestów na tym etapie.
Klucz: sprawdzono wyłącznie obecność przez SecretStr, brak. Eval CLI zwrócił
blocked_missing_key, 0/160, koszt 0 USD; raport bez metryk w reports/.
Pozostało: uzupełnienie testów, deliberate-break, kontrole, diagram, review,
roadmapa, commit/push/CI. Graft nadal Permission denied.

## Korekta kosztu i izolacji testów
Właściciel dodał klucz poprzez ignorowany symlink .env; alias SecretStr działa.
Red test replay początkowo nie podmienił klienta i podjął jedną próbę requestu,
zakończoną bez usage. Nie deklarujemy kosztu rzeczywistego tej próby jako zero.
Rezerwa konserwatywna 0.0063075 USD zaakceptowana przez koordynatora w odpowiedzi
na pytanie; właściwy eval ma limit 0.94 USD, łączna granica 0.9463075 USD.
Guardy testów blokują live HTTP, CLI test ma kompletny sandbox dataset/docs;
replay i konkurencja nie budują klienta i nie nadpisują checkpointu.
REV-001/002/003 poprawione, niezależny reviewer potwierdził. Dodatkowe findings:
izolacja subprocess (REV-004) i checkpoint przy zajętym lock (REV-005) naprawione;
9 testów eval zielone, concurrency miało potwierdzony red przed poprawką.
Rozpoczynamy pierwszy właściwy eval całego gold. Brak ponawiania prób w tym run.

## Stan przed zamknięciem
112 tests +30 subtests, ruff check/format, mypy44 files i build2pakietów zielone.
Niezależny review kodu approve po5poprawionych findings. Kod1644e7c.
Archifyworkflowsource+HTML zwalidowane 4/4łącznie zChrome.
Właściwy eval po reasoning low i1024max_tokens trwa; ostatnio92/160,
usage0.15399525USD,4błędy wliczane do mianownika, bez retry ani tuninguna gold.
Koordynator zaakceptował dalszą diagnozę w0.94; niepłatnyGET/key po drugim
odrzuconymrequest400 wykazałusage0. Drugi wpis zachowanyunbilled,cost0,
raport odrzucenia core-02-rejected-attempt-2.json. Brak automatycznych retry.

## Wynik końcowego eval i stanu lokalnego
Eval complete160/160; exact-set156/160=97.5%, single146/150=97.333%,
multi10/10=100%; slots i decyzja o dopytaniu97.5%.
3invalidclassification(INT007/026/028) i1invalidtool(INT074), wszystkie w mianowniku.
8/8security_refusal→out_of_scope. Bez tuningupromptu ani retry błędów gold.
Usage0.25779225USD; task upperbound0.26409975USD<0.95.
Końcowy GET/key potwierdził usage i usage_daily0.25779225USD (zgodne zledger).
Dziennik162wpisy:160settled i2unbilled,cost0;160unikalnychIDwyniku.
112tests+30subtests, ruffcheck/format, mypy44files, build2pakietów pass.
Roadmap CORE02/MIG05Done; S1Inprogress (flow poza zakresem).
Pozostało: końcowy przegląd raportu/statusów, commit/push i CI PR3.

## Niezależny review końcowy
Approve dla kodu, diagramu, raportu oraz statusów; reviewer niezależnie
przeliczył pełną macierz, precision/recall, accuracy i sumy ledger.
REV-001…006 verified, bez Skip i bez otwartych findings.
Raport: datasets/intents/reports/core-02-v1.1.md oraz JSON.
Kod jest w 1644e7c; następny commit dodaje końcowy pomiar, diagram i roadmapę.
Wykonujemy push wyłącznie feat/s1-classifier oraz sprawdzamy CI PR #3.
