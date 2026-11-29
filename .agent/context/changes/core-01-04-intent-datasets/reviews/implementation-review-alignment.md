# Implementation review aktualizacji ADR/root — approve po poprawkach

Niezależny reviewer: review_alignment (read-only, bez zapisów i delegacji).
Baza integracji: rebuild/bank-voicebot 89dd656; aktualizowany commit datasetów
po rebase: 362b37d. Sprawdzono cały diff roboczy oraz nowe pliki kontekstu/testów.

## Wynik i dyspozycje

Pierwsza runda: revise. REV-004 medium: Q-DS-03 błędnie sugerowało prepare po
zgodzie; poprawiono na prepare → pełne pytanie → zgoda kolejnej tury → commit.
REV-005 low: SC-03 sugerował surowe clarify/refuse z Fake; teraz Fake zwraca
status SearchResult, router mapuje przyszły adapter HTTP. Doprecyzowano katalog.
Rereview: approve po poprawkach, bez nowych usterek, diff --check PASS.
Kanoniczny zapis obu findings: [review-decisions.md](review-decisions.md),
Fix now / verified; po nim zsynchronizowano pochodny widok statusów.

## Pokrycie wymagań

- Q-DS-02 usunięte z otwartych pytań; D-84/85: knowledge tylko FakeKnowledgeClient,
  meta/escalation/action bez Raggera. Etykiety datasetu poprawnie bez zmian.
- Auth oznacza wymaga persony, bez weryfikacji dzwoniącego; sesja konta osobno.
- Prepare/commit, pełne pytanie i kolejna tura, confirmation_id poza LLM,
  opaque refs, niepewny commit bez retry i atomowość A-26/27 zgodne z ADR.
- Pozostałe Q-DS mają rekomendacje bez samowolnego rozstrzygnięcia polityki.
- Stan przeniesiony do lifecycle; datasets zawiera treści, README, walidator i test.
- Root dev ma PyYAML, root pytest zbiera datasets/tests; S506 lokalnie uzasadnione,
  brak globalnych wyłączeń. Mypy scope roota pozostaje services.
- vision/roadmap/open-questions/services bez zmian; brak push/merge.

## Dowody i granice

Reviewer niezależnie uruchomił: 11 testów + 23 subtesty PASS, Ruff PASS,
format 55 PASS, walidator 150/15/0, diff --check PASS. Autor dodatkowo uruchomił
mypy (6 source files, PASS), uv lock --check i red check usuniętego rekordu
(FAIL149, przywrócenie i root pytest PASS). Szczegóły: [../evidence.md](../evidence.md).
Jedno znane ostrzeżenie Starlette/httpx z bazy nie jest nowym błędem.

Dane syntetyczne, SafeLoader i test niebezpiecznego YAML pozostają aktywne.
Brak zmian runtime i ingestion; nie wykonano rozmów z botem ani oceny modelu.
Wysokie ryzyka produktu pozostają specyfikacjami przyszłych integracji/E2E.
Graft runtime niedostępny, użyto dokumentacji i focused rg.
