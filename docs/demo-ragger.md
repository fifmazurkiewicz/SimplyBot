# Demo lokalne SimplyBot ↔ Ragger

Krótka checklista: seed wiedzy w Raggerze → zmienne (same nazwy) → smoke.
Domyślny wiring po S4: `HttpKnowledgeClient` (`BOT_CORE_KNOWLEDGE_CLIENT=http`).
Szerszy opis: [installation.md](installation.md). Kontrakt: ADR 0001 §3 +
[api-reference.md](api-reference.md) (`/v1/search`, upload F1).

**Poza zakresem:** pełny `ragger-bench` / golden QA-22 — nie uruchamiaj.

## 1. Seed (Ragger)

Repo Ragger osobno (np. `~/dev/Ragger`). Port Raggera **inny** niż bot-core
`:8000` (ADR: bot-core 8000, mock-bank 8001; Ragger → `RAGGER_BASE_URL`).

- [ ] Qdrant: w katalogu Raggera `docker compose up -d qdrant` (OrbStack/`PATH`)
- [ ] Lokalny `.env` Raggera z `QDRANT_URL`, `RAGGER_DATA_DIR`,
      `RAGGER_API_KEY_PEPPER` (≥32 znaki) — wartości tylko lokalnie, nie w czacie
- [ ] Backend Raggera na wybranym porcie (np. `127.0.0.1:8010`)
- [ ] Grupa **`simplybot`** (D-62): w `backend/`
      `uv run ragger-admin group create simplybot`
- [ ] Klucz API aplikacji SimplyBot (pokazany raz):
      `uv run ragger-admin key create --app simplybot --group simplybot --scope read`
- [ ] Wgraj **jeden** PDF (fikcyjny TOiP / regulamin) do grupy `simplybot`
      (Ragger UI, `POST /v1/documents`, **albo** SimplyBot admin → Dokumenty grupy /
      `POST /v1/admin/group-documents` — F1) i poczekaj na koniec joba ingestu

Szczegóły admina/kluczy: `docs/development.md` w repo Raggera.

## 2. Env (nazwy — bez sekretów)

W SimplyBot: `cp .env.example .env`, potem lokalnie uzupełnij. Do dema HTTP:

| Zmienna | Po co |
|---|---|
| `BOT_CORE_KNOWLEDGE_CLIENT` | `http` (domyślne; `fake` tylko do testów offline) |
| `RAGGER_BASE_URL` | baza Raggera, lokalnie `http://127.0.0.1:<port>` (alias `RAGGER_URL`) |
| `RAGGER_API_KEY` | klucz z kroku seed — tylko `.env`; bot-core wysyła `Authorization: Bearer` (+ `X-API-Key`) |
| `OPENROUTER_API_KEY` | klasyfikacja i odpowiedź w bot-core (oraz embeddingi po stronie Raggera) |
| `BOT_CORE_TIMEOUT_KNOWLEDGE_S` | timeout `/v1/search` (domyślnie 3 s) |

Opcjonalnie mock-bank: `BOT_CORE_MOCK_BANK_URL`, wspólny token
`BOT_CORE_MOCK_BANK_TOKEN` / `MOCK_BANK_TOKEN`. Bez URL → fake bank.

Nie commituj `.env`. Puste placeholdery w `.env.example` zostaw bez wartości.

## 2b. Auth i grupy (MVP ścieżki 3–4)

Live Ragger OpenAPI: `Authorization: Bearer <RAGGER_API_KEY>` (nie `X-API-Key`).
Upload R0 zapisuje dokumenty z pustym `group_ids` — search z `scope.group_ids=["simplybot"]`
nie zobaczy chunków, dopóki dokument ma grupę `simplybot` (UI/admin albo poprawka payloadu).
Bot-core na porcie **8080**, gdy Ragger zajmuje **8000**; UI (`vite.config.ts`) proxy `/v1` → `:8080`.

Jeśli live `/v1/search` zwraca `abstain` mimo trafień BM25/RRF: sprawdź `?debug=true`
i pole odrzuconych kandydatów etapu decyzji (od Raggera 1.3.0 Gemini Decisions, D-132; wcześniej `drex_rejected[].p_yes`). Lokalnie decider bywa zbyt ostry względem FID/taryf
(progi poniżej 0,3 przy `P_YES_THRESHOLD=0.75`) — bez obniżenia progu / pominięcia etapu decyzji
czat nie dostanie Źródeł (obszar E).

## 3. Smoke (bez bench)

- [ ] `curl -s http://127.0.0.1:8000/health` → `status: ok` (Ragger)
- [ ] `curl -s http://127.0.0.1:8080/health` → `status: ok` (bot-core)
- [ ] Jedno `POST /v1/search` w Raggerze z `scope.group_ids: ["simplybot"]`
      i pytaniem o opłatę rachunku oszczędnościowego → fragmenty (nie cichy abstain)
- [ ] Login admina (`ADMIN_LOGIN` / `ADMIN_PASSWORD` z `.env`, #68)
- [ ] Jedna tura wiedzowa w SimplyBot (UI `:5173` albo SSE przez proxy):
      „Jakie są opłaty za rachunek oszczędnościowy?” → odpowiedź + przycisk **Źródła**
      / `final.citations`
- [ ] Trackowalność: admin **Rozmowy** → detal z `citations` + `trace_id`; link
      **Otwórz w Langfuse** (API `langfuse_url` przy kluczach, inaczej UI z `trace_id`)
- [ ] **Nie** uruchamiaj pełnego `ragger-bench run` ani live golden QA-22

Offline bez Raggera: ustaw jawnie `BOT_CORE_KNOWLEDGE_CLIENT=fake` ([usage.md](usage.md)).
Test kontraktu bez sieci: [installation.md](installation.md) → RAG-04.
