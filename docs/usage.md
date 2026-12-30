# Użycie SimplyBot

Stan po MVP + F1–F5 / G1–G3 oraz fazach I/J: czat i głos na żywym Raggerze
(`HttpKnowledgeClient`, grupa `simplybot`). Offline/CI: jawne
`BOT_CORE_KNOWLEDGE_CLIENT=fake` z fixture'ami
(`services/bot-core/src/bot_core/fixtures/knowledge.json`, D-85).

## Czat w przeglądarce

Uruchom bot-core na **`:8080`** (proxy UI) i UI ([instalacja](installation.md)),
otwórz http://127.0.0.1:5173. Zaloguj się (sesja + CSRF). Bot wita się, odpowiada
strumieniowo (SSE; tekst odpowiedzi płynie w trakcie zdania, D-165), pokazuje **Źródła** / stan dopytania i frazę „Chwileczkę,
sprawdzam.”, gdy szuka dłużej.

Rozmowa ma wybraną **grupę dokumentów** (domyślnie `simplybot`; własne grupy i grupy, do
których ktoś Cię dodał, w **Moje grupy**). Wyszukiwanie sięga tylko do wybranej grupy, a utrata
członkostwa cofa je do `simplybot`. Rozmowy są zapisywane trwale (SQLite) i wygasają po 30 dniach
(D-123).

Admin: **Dokumenty grupy** (upload PDF, DOCX po fladze), **Rozmowy** (cytaty, `trace_id`, surowa odpowiedź
Raggera, link do **Debug**), zakładka **Debug** (ślad tury: prompty, klasyfikator,
Ragger, mock-bank, outcome — D-105), **Użytkownicy**, prompty/profile.
Wszystkie role: **Ustawienia → Głos** przed „Zadzwoń” (lista głosów ElevenLabs z odsłuchem,
suwak tempa, ustawienia tylko dla bieżącej rozmowy).

## Czat w terminalu

```bash
uv run --package bot-core bot-core-chat
```

## Przez API

```bash
uv run --package bot-core uvicorn bot_core.main:create_app --factory --host 127.0.0.1 --port 8080
```

Tura wymaga sesji; zwraca strumień SSE (`filler`, `delta`, `retract`, `sentence`, `final`). Kontrakt:
[api-reference.md](api-reference.md). Demo ↔ Ragger: [demo-ragger.md](demo-ragger.md).

## Eval / harness

Macierze TOiPA i harness N× (H4/EVAL-03): [eval/README.md](eval/README.md).
Smoke offline (stub) jest w CI; pełne N× na żywym Raggerze + LLM uruchamia właściciel.

## Głos

1. Uruchom bot-core `:8080`, UI i `uv run python -m voice_gateway` (`:8002`).
2. W UI: **Ustawienia → Głos**, potem **Zadzwoń** i zgoda na mikrofon.
3. PCM 16 kHz → gateway (VAD / barge-in) → ta sama tura bot-core → TTS.
4. W trybie Gemini Live po pożegnaniu („dzięki”, „to wszystko”) bot jeszcze 3 s nasłuchuje i dopiero
   wtedy się rozłącza; jeśli się odezwiesz, rozmowa trwa dalej (D-168).

Szczegóły protokołu, VA-10 i diagnostyki: [voice-gateway.md](voice-gateway.md).

## ElevenLabs (zakładka demo, D-169)

Zakładka **ElevenLabs** (dla zalogowanych) rozmawia bezpośrednio z agentem ElevenLabs, bez SimplyBota:
odpowiada tylko ten agent, bez bot-core, Raggera i mock-banku, a rozmowa nie jest zapisywana.
Wymaga `VITE_ELEVENLABS_AGENT_ID` ([installation.md](installation.md)); bez niej zakładka pokazuje instrukcję.

## Co jeszcze nie jest „Done”

Pełna ewaluacja golden/bench — właściciel. H3 (retrieval „poza EOG”) i pełne wyniki
N× harnessu — [roadmap.md](roadmap.md). Ontologia produktów (CORE-17) — P1.
