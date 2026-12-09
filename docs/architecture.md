# Architektura SimplyBot

Źródło prawdy o granicach i kontraktach: [ADR 0001](adr/0001-granice-kontrakty-latencja.md).
Diagramy (edytowalne `*.architecture.json` + zwalidowany HTML, Archify browser-check):

- [System (overview)](architecture/overview.html) — UI, bot-core, mock-bank, voice gateway, Ragger, Langfuse, harness
- [Przepływ tury](architecture/turn-flow.html) — klasyfikator → produkt/dopytanie → Ragger `/search` → answerer → odpowiedź/eskalacja
- [Własny stos](architecture/track-a.html) — szczegół głos/SSE (bez zmian w tym PR; aktualizacja głosu: PR #220)
- [CORE-02 — klasyfikacja i odpowiedź](architecture/core-02-classification.html)
- [CORE-14 — konta i dostęp do API](architecture/core-14-accounts.html)

Stan sync (po fazach I/J, #209–#219 na `main`): MVP Done; Debug (D-105); miękki budżet
wiedzy (D-103); polityka produktu (D-106); OPS-01/02; harness EVAL-03 (D-107); bez dual-provider (#219).

## Komponenty

| Komponent | Odpowiada za | Stan |
|---|---|---|
| UI SimplyBot (React + Vite, port 5173) | czat + Źródła/clarification, „Zadzwoń”, Dokumenty grupy, **Debug** (admin), Ustawienia / głos / użytkownicy / rozmowy | na `main` |
| voice gateway (`voice/gateway`, port 8002) | audio WebSocket, ElevenLabs STT/TTS, turn-taking, barge-in | S3 Done; docs: [voice-gateway.md](voice-gateway.md) |
| **bot-core** (`services/bot-core`; lokalnie **`:8080`** przy Raggerze na `:8000`) | intencje, trasy knowledge/action/meta/escalation, flowy, Debug API, retencja RODO, voice-settings, upload grupy | MVP + I/J |
| mock-bank (`services/mock-bank`, port 8001) | fikcyjne persony i akcje `prepare` / `commit` | S2 Done |
| Ragger (osobne repo) | `POST /v1/search` (bot), `POST /v1/documents` (upload); API ma też `/answer` — **bot go nie woła** (D-39); ACL `simplybot` | S4 Done |
| OpenRouter, Langfuse | klasyfikator + answerer; trace'y (EVAL-04) | Langfuse wyłączony bez kluczy |
| Sentry | błędy techniczne bez treści rozmów ([monitoring.md](monitoring.md)) | wycofany z zakresu produktu; kod opcjonalny |

## Przebieg tury

Skrót (pełny diagram: [turn-flow.html](architecture/turn-flow.html)):

```
UI / gateway / CLI ──POST /v1/conversations/{id}/turns──► bot-core
   klasyfikacja (OpenRouter + shadow Drex)
     ├─ action / escalation → FlowEngine / konsultant
     ├─ knowledge → polityka produktu (D-106: dopytaj, nie strzelaj)
     │     ├─ brak produktu przy opłacie zależnej → dopytanie (bez Raggera)
     │     └─ HttpKnowledgeClient → POST Ragger /v1/search (budżet miękki D-103)
     │           └─ answerer + answer_rules → cytaty / „nie wiem” / clarification
   ◄── SSE: filler · sentence… · final (+ citations / product_id / clarification)
   ślad tury → Debug admin (`GET …/debug`, D-105) · retencja 90/30 (D-108)
```

Upload PDF (F1): admin „Dokumenty grupy” → Ragger `POST /v1/documents` (`group:simplybot`).

## Zasady

- Decyzje biznesowe tylko w bot-core; gateway bez logiki; Ragger bez kontekstu rozmowy; mock-bank bez dialogu (D-77).
- Bot nigdy nie pyta o PIN, hasło, CVV ani pełny numer karty (D-05).
- Produkt sesji tylko z jawnej, jednoznacznej wzmianki (D-106).
- ACL wiedzy: tylko grupa `simplybot` (D-62).
- Threat model i abuse: [threat-model.md](threat-model.md). Retencja: [ops-rodo-retention.md](ops-rodo-retention.md).
