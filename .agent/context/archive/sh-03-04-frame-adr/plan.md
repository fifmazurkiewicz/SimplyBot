# Plan — sh-03-04-frame-adr (SH-03 + SH-04)

Zakres: tylko dokumentacja. Bez kodu, bez zmian w repo Raggera, bez
`docs/intents.md` i `datasets/` (należą do `feat/intent-datasets`).

| # | Krok | Rodzaj | Wynik |
|---|---|---|---|
| P-1 | `frame.md` (problem-framing + idea-validation) | ręczny | kryteria S-1…S-11 |
| P-2 | `research.md`: fakty z legacy i docs Raggera | ręczny | lista rozbieżności z Raggerem |
| P-3 | `docs/adr/0001-granice-kontrakty-latencja.md` | ręczny | granice, kontrakty, budżet latencji |
| P-4 | `vision.md`: usunąć pozostałości sprzed D-23/D-35/D-15, dodać D-76…D-84; `docs/actions.md`: przepływ akcji zgodny z ADR §4 | ręczny | spójny rejestr |
| P-5 | `roadmap.md`: SH-03/SH-04 status, poprawka RAG-02, uwaga przy RAG-01; re-render tablicy | ręczny + skrypt | `docs/roadmap-kanban.html` |
| P-6 | Review (świeży subagent): plan + dokumenty | agent | `reviews/implementation-review.md` |
| P-7 | Akceptacja właściciela → statusy D-76…D-84 na „Przyjęta” (D-84 i RAG-02 według decyzji REV-006/REV-008), SH-03/04 Done | właściciel | — |
| P-8 | Commit | ręczny | 1 commit |

## Weryfikacja

- Spójność: `rg -n "OTP|Native|< 1 s|custom LLM|DTMF" docs/vision.md` nie
  zwraca nieaktualnych twierdzeń.
- Każda decyzja w ADR ma źródło w D-xx albo jest oznaczona jako propozycja.
- Tablica renderuje się: `python3 scripts/render_roadmap_kanban.py`.

## Ryzyka (mapa ryzyk jeszcze nie istnieje — SH-07)

| Scenariusz | Wpływ | Prawdopodobieństwo | Test |
|---|---|---|---|
| ADR przeczy przyjętej decyzji i ktoś buduje według złego dokumentu | średni | niski | review krzyżowy z vision.md |
| Zakładany kontrakt `/search` rozjedzie się z Raggerem | średni | wysoki | oznaczenie „zakładane” + RAG-04 (test kontraktowy) |

Zmiana dokumentacyjna, bez testów automatycznych; weryfikacja przeglądem.
Diagram `track-a`: nieaktualna etykieta „Drex Max lub Jev (Q-15)” → zadanie SH-11
w roadmapie (osobna zmiana).
