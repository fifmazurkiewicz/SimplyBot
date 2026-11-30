# Implementation review CORE-03

Baza: 0422628 (zweryfikowany merge-base z origin/main). Zakres: drex.py,
create_classifier, test_bot_core_drex.py, dokumentacja instalacji/.env.example.
Świeży niezależny reviewer, bez zmian kodu.

## Round 1 — REVISE

Medium REV-001: Drex rezerwował wspólny budżet przed LLM i mógł zablokować
jego bieżące wywołanie. Odtworzono na rzeczywistym LLMClassifier i mock HTTP.
Dyspozycja i dowód: [review-decisions.md](review-decisions.md).

## Round 2 — APPROVE

Po sukcesie LLM startuje best-effort zadanie Drex. Nie ma oczekiwania ani
kolejki, limit 4 zadań. Nowy test ostatniej dostępnej rezerwy chroni priorytet
LLM. Rozbieżność lub awaria shadow nie zmienia wyniku. Obie decyzje i pewności
w jednym logu, bez wejścia, slotów, body lub wyjątków dostawcy. Redakcja
wejścia i walidacja decyzji zachowane; stub offline. Istniejący trace LLM
bez zmian, późny wynik tylko w logu. Brak nowych zależności i zmian roadmapy,
API lub Sentry.

Niezależnie uruchomione: 17 focused tests, Ruff lint/format PASS.
Pełna weryfikacja autora po poprawce: 454 passed, 1 istniejący skip RAG-04,
30 subtests, Ruff lint/format, mypy (122 pliki), build 3 pakietów PASS.
Znane ostrzeżenie Starlette/httpx. Brak płatnych/live wywołań, tylko MockTransport.
Kontrakt API z oficjalnej dokumentacji; live zachowanie niezweryfikowane.
