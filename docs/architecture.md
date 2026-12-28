# Architektura SimplyBot

Źródło prawdy o granicach i kontraktach: [ADR 0001](adr/0001-granice-kontrakty-latencja.md).
Spis wszystkich diagramów: [architecture/diagrams.html](architecture/diagrams.html).
Diagramy (edytowalne `*.architecture.json` + zwalidowany HTML, Archify browser-check):

- [System (overview)](architecture/overview.html) — UI, bot-core, mock-bank, voice gateway, Ragger, Langfuse, harness
- [Przepływ tury](architecture/turn-flow.html) — Gemini Decisions → (niska pewność → wiedza) → przepisanie ostatniego pytania → Ragger `/search` (próg 0.55) → 10 dokumentów → odpowiedź/odmowa
- [Głos / własny stos](architecture/voice.html) — UI ↔ gateway ↔ bot-core (PCM, VAD, barge-in, VA-10)
- [Golden-20: ocena odpowiedzi (D-137)](architecture/golden20-eval.html)
- D-138 (zasada właściciela): po wyszukaniu nie ma bramki dopytującej o produkt; model wymienia warianty z dokumentów, każdy z nazwą produktu/usługi, nie miesza stawek i zaznacza, że opłaty mogą się różnić (pełny zapis: `docs/vision.md`)
- [CORE-14 — konta i dostęp do API](architecture/core-14-accounts.html)
- [Grupy dokumentów użytkowników (D-125)](architecture/doc-groups.html) — Moje grupy, członkostwo, grupa rozmowy, scope `groups`
- [Trwały zapis rozmów (D-123)](architecture/conversation-persistence.html) — SQLite, redakcja, retencja 30 dni

Stan sync (po #269 na `main`, 2026-12-21): MVP Done; Debug (D-105) z czasami etapów
i `timeout:<etap>`; miękki budżet wiedzy (D-103); polityka produktu (D-106); klasyfikator
intencji Gemini Decisions (D-132); trwałe rozmowy w SQLite (D-123); grupy dokumentów
użytkowników (D-125); głos z diagnostyką, barge-in i ustawieniami ElevenLabs.

Bot-core trzyma przy turze ślad w zakładce Debug (produkt, dopytanie, Ragger,
mock-bank). Gateway przekazuje sesję, CSRF i token serwisowy VA-10.

## Komponenty

| Komponent | Odpowiada za | Stan |
|---|---|---|
| UI SimplyBot (React + Vite, port 5173) | czat + Źródła/clarification, „Zadzwoń”, wybór grupy, Moje grupy, Dokumenty grupy, **Debug** (admin), Ustawienia / głos / użytkownicy / rozmowy | na `main` |
| voice gateway (`voice/gateway`, port 8002) | audio WebSocket, ElevenLabs STT/TTS, VAD, barge-in, filler; ustawienia głosu z bot-core | S3 + #220; [voice-gateway.md](voice-gateway.md) |
| **bot-core** (`services/bot-core`; lokalnie **`:8080`**) | intencje, trasy knowledge/action/meta/escalation, flowy, Debug API, trwałe rozmowy (SQLite), retencja RODO, voice-settings, grupy dokumentów, upload grupy, interrupt | MVP + I/J |
| mock-bank (`services/mock-bank`, port 8001) | fikcyjne persony i akcje `prepare` / `commit` | S2 Done |
| Ragger (osobne repo) | `POST /v1/simplybot/search` (D-146), `POST /v1/documents` (upload), `/v1/groups` (scope `groups`); API ma też `/answer` — **bot go nie woła** (D-39); ACL = grupa rozmowy (domyślnie `simplybot`) | S4 Done |
| OpenRouter, Langfuse | klasyfikator + answerer; trace'y (EVAL-04) | Langfuse wyłączony bez kluczy |

## Przebieg tury

Skrót (pełny diagram: [turn-flow.html](architecture/turn-flow.html)):

```
UI / gateway / CLI ──POST /v1/conversations/{id}/turns──► bot-core
   klasyfikacja: Gemini Decisions (D-132); niepewność lub awaria → dopytanie
     ├─ reformat_request (D-154/D-158) → najnowsza odpowiedź z treścią w innej formie; w głosie zwykłymi zdaniami (D-161)
     ├─ action / escalation → FlowEngine / konsultant
     ├─ knowledge → produkt sesji (D-106; także nazwany przez bota i potwierdzony przez klienta, D-159) → polityka produktu (D-138: po wyszukaniu bez bramki; model wymienia warianty per produkt, bez mieszania)
     │     ├─ brak produktu przy opłacie zależnej → dopytanie (bez Raggera)
     │     └─ HttpRaggerClient → POST Ragger /v1/simplybot/search (budżet miękki D-103)
     │           └─ rewrite (guard D-106/D-159; wariant „za granicą”) → answerer + answer_rules → cytaty / „nie wiem” / clarification
   ◄── SSE: filler · delta/retract (czat, D-165) · sentence… · final (+ citations / product_id / clarification); kanał głosu: plain_markdown przed TTS i zapisem (D-161)
   ślad tury i czasy etapów (llm_request_ms D-160, answer_ttft_ms / rewrite_ttft_ms D-162) → Debug admin (`GET …/debug`, D-105) · rozmowa w SQLite, retencja 30 dni (D-123)
```

Głos: UI → PCM WS → gateway (STT) → ta sama tura bot-core → TTS; barge-in /
interrupt — [voice-gateway.md](voice-gateway.md).

Upload (F1): „Dokumenty grupy” → Ragger `POST /v1/documents` (`group:<id>`; PDF, DOCX za flagą).
Grupa rozmowy (D-125) wyznacza `scope.group_ids` wyszukiwania; dostęp jest sprawdzany co turę.
Wyszukiwanie, upload, lista dokumentów i status ingestu przechodzą przez jeden
`HttpRaggerClient`; warstwa ma typowane wyniki/błędy i zachowuje `trace_id` Raggera.

## Zasady

- Decyzje biznesowe tylko w bot-core; gateway bez logiki; Ragger bez kontekstu rozmowy; mock-bank bez dialogu (D-77).
- Bot nigdy nie pyta o PIN, hasło, CVV ani pełny numer karty (D-05).
- Produkt sesji tylko z jawnej, jednoznacznej wzmianki (D-106).
- ACL wiedzy: grupa bazowa `simplybot` (D-62) oraz grupy, w których użytkownik jest właścicielem lub członkiem (D-125).
- Threat model i abuse: [threat-model.md](threat-model.md). Retencja: [ops-rodo-retention.md](ops-rodo-retention.md).
