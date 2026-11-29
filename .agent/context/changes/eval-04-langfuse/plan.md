# Plan — EVAL-04 Langfuse: trace'y rozmów Track A

Specyfikacja i plan: **zaakceptowane przez koordynatora** (upoważnienie właściciela, 2026-11-29).

## Decyzje
- D-22 (Langfuse + symulator), D-83 (Langfuse dostaje transkrypt po redakcji PII; Sentry tylko metadane) — brak potrzeby nowego Q-xx.
- Bez SDK `langfuse`: wysyłka przez `httpx` do `/api/public/ingestion` (zero nowych zależności, łatwy fake klient, brak auto-instrumentacji).
- Jeden punkt w bot-core: `TurnDeps.tracer` + `begin_turn`/`end_turn` w `run_turn`; etapy łapią dekoratory klasyfikatora i wiedzy zakładane w `create_app` (contextvar). Narzędzia mock-banku: `record_tool_call` (CORE-06 podepnie jedną linią; tylko nazwa, status, czas).
- Wysyłka w wątku w tle, kolejka 500, timeout 2 s, błędy połykane bez treści. Host `http` tylko dla localhostu.
- Scores z EVAL-02: `Tracer.score(conversation_id, name, value, comment)`; bez uruchamiania symulatora.

## Scenariusze ryzyka (R-09; oceny do potwierdzenia przez właściciela)
| Scenariusz | Wpływ | Prawdop. | Test |
|---|---|---|---|
| PAN/NRB/PESEL/PIN/klucz klienta trafia do Langfuse | wysoki | średnie | PII i sekrety nie opuszczają procesu; cyfry słowami z ASR |
| Awaria/timeout Langfuse psuje rozmowę | wysoki | średnie | 500 i wyjątek sieci nie zmieniają odpowiedzi tury |
| Klucze Langfuse wyciekają do treści | wysoki | niskie | zapora porównująca z kluczami |
| Abuse: zdalny host bez TLS wysyła sekret w jawnym tekście | średni | niskie | host http poza localhostem wyłącza tracer |
| Trace bez kluczy wysyła dane | średni | niskie | wyłączony bez obu kluczy |
| Błąd klasyfikatora ujawnia treść wyjątku | średni | średnie | span ERROR niesie tylko nazwę klasy |
