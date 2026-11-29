# API bot-core

Kontrakt tury wspólny dla czatu i głosu (ADR 0001 §2, D-78). Stan: S0 —
klasyfikator stub, wiedza z `FakeKnowledgeClient` (D-85), bez kont (tryb
deweloperski tylko w `local`/`test`, D-83). Pełny schemat: `http://127.0.0.1:8000/docs`.

Monitoring błędów (Sentry) nie jest jeszcze włączony — znana luka gotowości
produkcyjnej do SH-09 (S2). Stary prototyp usunięty w MIG-03 — zob.
`docs/development.md` (notka historyczna).

## `GET /health`

`200 {"status": "ok", "service": "bot-core"}`

## `POST /v1/conversations`

Body: `{"channel": "text" | "voice", "persona_id"?: string ≤ 64, "profile_id"?: string ≤ 64}`.
Kanał jest stały dla rozmowy (D-73). Brak `persona_id` → domyślna persona z katalogu (D-71).

`201 {"conversation_id": "<uuid4 hex>", "greeting": "Dzień dobry, tu SimplyBot. W czym mogę pomóc?", "persona_id": "pers_lena"}` ·
`422` przy złym lub brakującym `channel` albo nieznanym `persona_id`.

## `GET /v1/personas`

Lista person do wyboru „dzwonię jako” (D-28, D-66). Bez e-maila/telefonu — tylko metadane UI.

`200 {"personas": [{"id", "name", "persona_key", "default"}], "default_persona_id": "pers_lena"}`

## `GET /v1/escalations`

Zgłoszenia eskalacji w pamięci procesu (CORE-09, D-46; podgląd UI → CORE-12). Dev/test.

`200 {"escalations": [{"escalation_id", "conversation_id", "reason", "summary", "transcript": [{"role", "text"}], "channel", "persona_id", "created_at"}]}`

Powody m.in. `fraud_report`, `caller_anger`, `misunderstanding`, `human_agent`. Transkrypt po redakcji PII.

## `POST /v1/conversations/{conversation_id}/turns`

Body: `{"text": string 1…2000 znaków (po przycięciu spacji), "asr_confidence"?: 0…1}`.

Błędy przed strumieniem: `404` nieznana rozmowa, `409` rozmowa zakończona,
`422` niepoprawne body.

Odpowiedź `200 text/event-stream`, zdarzenia w kolejności:

| Zdarzenie | Ile | `data` (JSON) |
|---|---|---|
| `filler` | 0–1, przed zdaniami | `{"text": "Chwileczkę, sprawdzam."}` — gdy odpowiedź nie jest gotowa po `BOT_CORE_FILLER_AFTER_S` |
| `sentence` | ≥ 1 | `{"text": "..."}` — jedno zdanie, bez markdown, gotowe do TTS |
| `final` | dokładnie 1, ostatnie | `{"intent", "route", "citations": [{"doc_id", "title", "locator"}], "end_conversation", "escalation_reason"}` |

- `route`: `knowledge` | `meta` | `action` | `escalation` (S1: router CORE-05).
- `intent` w S0 jest **tymczasowy** (stub): `greeting` / `thanks` / `goodbye` (meta) albo
  `unclassified` (knowledge); od S1 (CORE-02) etykiety z katalogu `docs/intents.md`.
- Kwoty i numery w formie do odczytu (np. słownie) dochodzą z generowaniem odpowiedzi w S1 (CORE-08);
  w S0 zdania pochodzą wprost z fikcyjnych dokumentów.
- Nieoczekiwany błąd w turze → przeprosiny „problem techniczny” i `final` (strumień nigdy nie urywa się bez `final`).
  Gdy zawiedzie sama klasyfikacja, `final` ma `intent: "unclassified"` i `route: "meta"` (bez wiedzy i akcji).
- Brak dowodów → zdania „Nie mam tej informacji…” + propozycja konsultanta, `citations: []`.
- Wolna lub niedostępna wiedza → `filler`, potem przeprosiny; `final` zawsze przychodzi.
- `end_conversation: true` po pożegnaniu; kolejne tury → `409`.

Przykład:

```bash
cid=$(curl -s -X POST 127.0.0.1:8000/v1/conversations \
  -H 'content-type: application/json' -d '{"channel":"text"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["conversation_id"])')
curl -N -X POST 127.0.0.1:8000/v1/conversations/$cid/turns \
  -H 'content-type: application/json' -d '{"text":"Ile kosztuje wypłata z bankomatu za granicą?"}'
```
