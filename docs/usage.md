# Użycie SimplyBot

Stan po MVP + F1–F5 / G1–G3 oraz fazach I/J: czat i głos na żywym Raggerze
(`HttpKnowledgeClient`, grupa `simplybot`). Offline/CI: jawne
`BOT_CORE_KNOWLEDGE_CLIENT=fake` z fixture'ami
(`services/bot-core/src/bot_core/fixtures/knowledge.json`, D-85).

## Czat w przeglądarce

Uruchom bot-core na **`:8080`** (proxy UI) i UI ([instalacja](installation.md)),
otwórz http://127.0.0.1:5173. Zaloguj się (sesja + CSRF). Bot wita się, odpowiada
strumieniowo (SSE), pokazuje **Źródła** / stan dopytania i frazę „Chwileczkę,
sprawdzam.”, gdy szuka dłużej.

Admin: **Dokumenty grupy**, **Rozmowy** (cytaty, `trace_id`, surowa odpowiedź
Raggera, link do **Debug**), zakładka **Debug** (ślad tury: prompty, klasyfikator,
Ragger, mock-bank, outcome — D-105), **Użytkownicy**, prompty/profile.
Wszystkie role: **Ustawienia → Głos** przed „Zadzwoń”.

## Czat w terminalu

```bash
uv run --package bot-core bot-core-chat
```

## Przez API

```bash
uv run --package bot-core uvicorn bot_core.main:app --host 127.0.0.1 --port 8080
```

Tura wymaga sesji; zwraca strumień SSE (`sentence`, `filler`, `final`). Kontrakt:
[api-reference.md](api-reference.md). Demo ↔ Ragger: [demo-ragger.md](demo-ragger.md).

## Eval / harness

Macierze TOiPA i harness N× (H4/EVAL-03): [eval/README.md](eval/README.md).
Smoke offline (stub) jest w CI; pełne N× na żywym Raggerze + LLM uruchamia właściciel.

## Głos

Voice gateway i „Zadzwoń”: [voice-gateway.md](voice-gateway.md) (aktualizacja w toku: PR #220).

## Co jeszcze nie jest „Done”

Pełna ewaluacja golden/bench — właściciel. H3 (retrieval „poza EOG”) i pełne wyniki
N× harnessu — [roadmap.md](roadmap.md). Ontologia produktów (CORE-17) — P1.
