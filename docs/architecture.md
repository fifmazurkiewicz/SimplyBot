# Architektura SimplyBot

Źródło prawdy o granicach i kontraktach: [ADR 0001](adr/0001-granice-kontrakty-latencja.md).
Diagramy (edytowalne `*.architecture.json` + zwalidowany HTML, Archify browser-check):

- [System (overview)](architecture/overview.html) — UI, bot-core, mock-bank, voice gateway, Ragger, Langfuse, harness
- [Przepływ tury](architecture/turn-flow.html) — klasyfikator → produkt/dopytanie → Ragger `/search` → answerer → odpowiedź/eskalacja
- [Głos / własny stos](architecture/voice.html) — UI ↔ gateway ↔ bot-core (PCM, VAD, barge-in, VA-10)
- [CORE-02 — klasyfikacja i odpowiedź](architecture/core-02-classification.html)
- [CORE-14 — konta i dostęp do API](architecture/core-14-accounts.html)

Stan sync (po I/J + #220 na `main`): MVP Done; Debug (D-105); miękki budżet wiedzy
(D-103); polityka produktu (D-106); OPS-01/02; harness EVAL-03 (D-107); głos z
diagnostyką i barge-in (#220); bez dual-provider (#219).

Bot-core trzyma przy turze ślad w zakładce Debug (produkt, dopytanie, Ragger,
mock-bank). Gateway przekazuje sesję, CSRF i token serwisowy VA-10.

## Komponenty

| Komponent | Odpowiada za | Stan |
|---|---|---|
| UI SimplyBot (React + Vite, port 5173) | czat + Źródła/clarification, „Zadzwoń”, Dokumenty grupy, **Debug** (admin), Ustawienia / głos / użytkownicy / rozmowy | na `main` |
| voice gateway (`voice/gateway`, port 8002) | audio WebSocket, ElevenLabs STT/TTS, VAD, barge-in, filler; ustawienia głosu z bot-core | S3 + #220; [voice-gateway.md](voice-gateway.md) |
| **bot-core** (`services/bot-core`; lokalnie **`:8080`**) | intencje, trasy knowledge/action/meta/escalation, flowy, Debug API, retencja RODO, voice-settings, upload grupy, interrupt | MVP + I/J |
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
     │     └─ HttpRaggerClient → POST Ragger /v1/search (budżet miękki D-103)
     │           └─ answerer + answer_rules → cytaty / „nie wiem” / clarification
   ◄── SSE: filler · sentence… · final (+ citations / product_id / clarification)
   ślad tury → Debug admin (`GET …/debug`, D-105) · retencja 90/30 (D-108)
```

Głos: UI → PCM WS → gateway (STT) → ta sama tura bot-core → TTS; barge-in /
interrupt — [voice-gateway.md](voice-gateway.md).

Upload PDF (F1): admin „Dokumenty grupy” → Ragger `POST /v1/documents` (`group:simplybot`).
Wyszukiwanie, upload, lista dokumentów i status ingestu przechodzą przez jeden
`HttpRaggerClient`; warstwa ma typowane wyniki/błędy i zachowuje `trace_id` Raggera.

## Zasady

- Decyzje biznesowe tylko w bot-core; gateway bez logiki; Ragger bez kontekstu rozmowy; mock-bank bez dialogu (D-77).
- Bot nigdy nie pyta o PIN, hasło, CVV ani pełny numer karty (D-05).
- Produkt sesji tylko z jawnej, jednoznacznej wzmianki (D-106).
- ACL wiedzy: tylko grupa `simplybot` (D-62).
- Threat model i abuse: [threat-model.md](threat-model.md). Retencja: [ops-rodo-retention.md](ops-rodo-retention.md).
