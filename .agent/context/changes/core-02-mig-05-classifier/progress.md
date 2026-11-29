# CORE-02 + MIG-05 — postęp

**Status: Done (2026-11-29).** T1, T2 i T3 zakończone. Specyfikacja i plan:
**zaakceptowane przez koordynatora**, upoważnionego przez właściciela.
Wykonanie natywne w tej sesji, niezależny implementation-review.

## Wynik

- Bezpośredni klient httpx/OpenRouter, wymuszony function tool, lokalna walidacja
  intencji P0 i slotów, pewność oraz bezpieczne search_query.
- Domyślny LLM zastępuje stub za portem classify; jawny stub do smoke offline.
- Próg 0.75, dopytanie i wiele intencji bez priorytetu (D-90).
- Wyłącznie knowledge odpytuje wiedzę. Action/escalation mają komunikat
  przejściowy, bez operacji, do integracji CORE-05/06 przez innego agenta.
- Klasyfikacja poza event loop, timeout, filler i wspólny deadline SSE.
- Nie zmieniono persona/, bank_client/ ani flows/. Bez merge i force push.
- Klucz przez alias SecretStr OPENROUTER_API_KEY; .env pozostaje ignorowany.

## Plan i weryfikacja

- [x] Draft PR #3 otwarty przed implementacją; bazowe CI zielone.
- [x] Kontekst, specyfikacja, plan i plan-review approve.
- [x] TDD: red dla brakującego klasyfikatora, integracji tury i eval.
- [x] T1: klient i walidacja; T2: integracja tury; T3: eval i dziennik kosztu.
- [x] Deliberate-break izolacji tras: 2 testy czerwone; przywrócony kod zielony.
- [x] 112 testów + 30 podtestów; Ruff lint/format; mypy strict (44 pliki);
  build sdist/wheel obu pakietów — pass.
- [x] Niezależny review: approve. REV-001…006 naprawione i verified, bez Skip.
- [x] Diagram Archify: źródło + HTML, wszystkie 4 gates, w tym browser-check, pass.
- [x] Pełny pomiar gold v1.1 i niezależne przeliczenie metryk.
- [x] CORE-02/MIG-05 Done w roadmapie; S1 In progress; tablice odświeżone.
- [x] Commit i push własnego brancha; CI PR #3 success.

## Pomiar i budżet

Raport: `datasets/intents/reports/core-02-v1.1.md` oraz JSON.
160 unikalnych wyników: **156/160 = 97.5%** exact-set accuracy;
single **146/150 = 97.3333%**, multi **10/10 = 100%**.
Slot exact match i clarification agreement: 97.5%. Wszystkie komórki macierzy
oraz precision/recall zweryfikował niezależny reviewer. Macierz single sumuje się do 150.
Cztery błędy model output są w mianowniku: INT-007/026/028 (classification),
INT-074 (tool response). Nie powtarzano błędów gold ani nie dostrajano promptu.
8/8 security_refusal zostało sklasyfikowanych jako out_of_scope.

Usage: **0.25779225 USD**. Końcowy niepłatny GET /key potwierdził dokładnie tę
samą wartość usage i usage_daily. Dziennik: 160 settled + 2 unbilled (cost 0).

Historia kosztu: początkowy red test był źle izolowany i podjął jedną próbę
prawdziwego requestu. Koordynator zaakceptował ostrożną rezerwę 0.0063075 USD
oraz właściwy eval z limitem 0.94 USD. Dwie późniejsze próby eval odrzucono;
GET /key potwierdzał usage 0, a koordynator zaakceptował uzgodnienie i dalszą
diagnozę w tym samym limicie. Wszystkie odrzucone próby zachowano; nie było
automatycznych retry. Zaktualizowano caps do katalogu 0.825/4.125 USD/M,
reasoning do wspieranego low i max_tokens do 1024.
Konserwatywna granica całego zadania z zachowaną rezerwą:
**0.26409975 USD < 0.95 USD < 1 USD**. Testy mają teraz blokadę live HTTP,
a subprocess eval korzysta wyłącznie z pełnej kopii danych w tmp_path.

## Commity i CI

- `74bf25e`: projekt do przeglądu; bazowe CI 46237516321 success.
- `1644e7c`: implementacja i testy, kod przypięty w źródle diagramu.
- `2099d73`: raport, diagram, roadmapa; push origin/feat/s1-classifier.
- CI **46293348229: completed/success** — Gitleaks, Python i UI.
  https://github.com/fifmazurkiewicz/SimplyBot/actions/runs/46293348229
- PR pozostaje draft: https://github.com/fifmazurkiewicz/SimplyBot/pull/3

## Ograniczenia i dalszy zakres

Brak otwartych findings lub blokad tego zadania. Gold jest syntetyczny i
pojedynczych tur; nie jest pomiarem audio, historii, latencji online ani kalibracji
confidence. Próg sukcesu MVP pozostaje do decyzji po pierwszym pomiarze (D-76).
CORE-05/06 implementują docelowe flow i licznik dopytań. Monitoring pozostaje
wyłączony zgodnie z istniejącym kontraktem SH-09. Graft nie działa (Permission
denied także po eskalacji); użyto dokumentacji i rg. Diagram ma automatyczne
bramki pass, bez oddzielnej oceny wizualnej. Szczegóły dowodów: evidence.md.
