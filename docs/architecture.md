# Architektura SimplyBot

Źródło prawdy o granicach i kontraktach: [ADR 0001](adr/0001-granice-kontrakty-latencja.md).
Diagramy (edytowalne źródło `*.architecture.json` + zwalidowany HTML):

- [System: Track A i Track B](architecture/overview.html)
- [Track A — własny stos](architecture/track-a.html)
- [Track B — ElevenLabs Agents](architecture/track-b.html)
- [CORE-02 — klasyfikacja i odpowiedź](architecture/core-02-classification.html)
  ([edytowalne źródło](architecture/core-02-classification.json)); workflow
  zweryfikowany przez Archify, w tym browser-check. Bez osobnej oceny wizualnej.
- [CORE-14 — konta i dostęp do API](architecture/core-14-accounts.html)
  ([edytowalne źródło](architecture/core-14-accounts.json)); logowanie, sesja,
  CSRF, wymuszona zmiana hasła oraz kontrola właściciela i roli. Stałe kontrolki
  przeglądarki diagramu są angielskie. Walidacja, kontrola artefaktu i browser-check
  przeszły; bez osobnej oceny wizualnej.

Stan sync (H0, po F1–F5 / G1–G3 na `main`): Track A MVP (S0–S4) Done; upload PDF
do grupy `simplybot`, grounding kwot z cytatów, ustawienia głosu per konto,
`answer_rules` + dopytanie, UI clarification/Źródła. Track B (`EB`) — poza kodem,
prace właściciela w panelu ElevenLabs ([elevenlabs-track-b.md](elevenlabs-track-b.md)).

## Komponenty (Track A)

| Komponent | Odpowiada za | Stan |
|---|---|---|
| UI SimplyBot (React + Vite, port 5173) | czat tekstowy + Źródła/clarification, „Zadzwoń (Track A)”, Dokumenty grupy (admin), Ustawienia / głos / użytkownicy / rozmowy | MIG-06 + F1–F5 / VA na `main` |
| voice gateway (`voice/gateway`, port 8002) | audio WebSocket, ElevenLabs STT/TTS, turn-taking, barge-in; efektywne ustawienia głosu z bot-core | S3 Done (VA-01…09) |
| **bot-core** (`services/bot-core`, port 8000; lokalnie często `:8080` przy Raggerze na `:8000`) | intencje, trasy `knowledge` / `action` / `meta` / `escalation`, flowy, potwierdzenia, odpowiedzi z cytatem + `answer_rules`, konta, profile, voice-settings, proxy uploadu grupy | Track A MVP Done |
| mock-bank (`services/mock-bank`, port 8001) | fikcyjne persony i akcje przez narzędzia `prepare` / `commit`, `audit_log` | S2 Done |
| Ragger (osobne repo) | fragmenty z dokumentów z cytatami (`POST /v1/search`, grupa ACL **`simplybot`**); ingest PDF (`POST /v1/documents`) | S4 Done: domyślnie `HttpKnowledgeClient` (`BOT_CORE_KNOWLEDGE_CLIENT=http`); `fake` tylko jawnie / CI |
| OpenRouter, Langfuse | LLM (klasyfikator + answerer), trace'y (EVAL-04) | Langfuse Cloud: wysyłka w tle, wyłączony bez kluczy |
| Sentry (bot-core, mock-bank) | błędy techniczne bez treści rozmów (SH-09, `docs/monitoring.md`) | wycofany z zakresu; kod do usunięcia osobną zmianą |

## Przebieg tury (CORE-02, aktualny)

```
UI / gateway / CLI ──POST /v1/conversations/{id}/turns──► bot-core
   klasyfikacja (OpenRouter, structured function tool; stub offline)
     ├─ wiele intencji / confidence < 0.75 → pytanie lokalne, bez wiedzy i akcji
     ├─ meta (powitanie, podziękowanie, pożegnanie) → szablon, bez wiedzy (D-84)
     ├─ action / escalation → FlowEngine / eskalacja (CORE-05/06/09)
     └─ knowledge → safe_query (+ opcjonalnie fee_detail / produkt sesji) → KnowledgeClient
           ├─ HttpKnowledgeClient → POST Ragger /v1/search, scope.group_ids=["simplybot"], top_k=3 (opłaty: 10 → lokalne porządkowanie po dowodzie czynności/produkcie → 3 do answerera)
           ├─ FakeKnowledgeClient → fixture'y (jawne `BOT_CORE_KNOWLEDGE_CLIENT=fake` / testy)
           ├─ fragmenty → answerer + answer_rules; kwoty tylko z cytowanych fragmentów (F2)
           ├─ needs_clarification → dopytanie bez cytatów (F4/F5)
           ├─ brak dowodów → „nie mam tej informacji” + konsultant
           └─ timeout / błąd → przeprosiny
   filler po 0,7 s obejmuje klasyfikację i wiedzę
   ◄── SSE: [filler] · sentence… · final (+ citations / product_id / clarification_needed;
         admin: ragger_response w podglądzie rozmów)
```

Upload PDF (F1): admin UI „Dokumenty grupy” → `POST /v1/admin/group-documents` →
Ragger `POST /v1/documents` z `target=group:simplybot` (klucz write).

Docelowa trasa `action`: LLM wybiera odczyt lub `prepare`; `commit` woła
wyłącznie maszyna stanów bot-core po „tak” w kolejnej turze (ADR 0001 §4).

## Zasady

- Decyzje biznesowe tylko w bot-core; gateway bez logiki; Ragger bez kontekstu
  rozmowy; mock-bank bez dialogu (D-77).
- Bot nigdy nie pyta o PIN, hasło, CVV ani pełny numer karty (D-05).
- LLM widzi tylko zamaskowane wyniki narzędzi z bieżącej tury (D-71).
- Bez celu latencji w MVP — mierzymy etapy; timeouty w ADR 0001 §5 (D-35, D-81).
- ACL wiedzy: tylko grupa `simplybot` (D-62); bot nie wyszukuje poza nią.
