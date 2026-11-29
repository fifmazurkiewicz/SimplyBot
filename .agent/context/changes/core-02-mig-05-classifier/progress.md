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
- [ ] Przegląd specyfikacji przez właściciela (bramka brainstorming).
- [ ] Plan implementacji i plan-review.
- [ ] TDD, implementacja, konfiguracja i diagram.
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
