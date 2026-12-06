# progress — voice-d94-d96

## Status

Verification (2026-12-06) — wdrożone D-94/D-95/D-96; testy offline zielone; PR w toku.

## Zakres

- `docs/` (roadmap, voice-gateway, installation, open-questions, vision, kanban)
- `.env.example`
- `voice/gateway` (domyślne VAD, testy kontraktu/behawioralne)
- `ui/src` (PCM 16 kHz mono 16-bit AudioWorklet; UI bez zależności od `end_of_speech`)

## Poza zakresem

- Restart bramki na `:8002`
- Token serwisowy w kodzie (tylko VA-10 Planned)
- Merge do main

## Kroki

| # | Krok | Status |
|---|---|---|
| 1 | D-94: VA-10 Planned w roadmap (token serwisowy przed deployem) | done |
| 2 | D-95: kontrakt PCM + UI AudioWorklet + docs | done |
| 3 | D-96: default `utterance_end=vad` + testy behawioralne | done |
| 4 | `.env.example` + `docs/installation.md` | done |
| 5 | Testy offline, push, PR, CI | in progress |

## Evidence

- Gateway: `uv run pytest voice/gateway/tests/test_utterance_end.py voice/gateway/tests/test_ws_session.py voice/gateway/tests/test_voice_gateway.py` → 30 passed
- UI: `npm test -- src/VoiceCall.test.tsx src/pcmCapture.test.ts src/voiceGateway.test.ts` → 12 passed

## Co było zgodne vs zmienione

| Decyzja | Było | Zrobione |
|---|---|---|
| D-94 | Sesja cookie już w gateway; brak zadania na token | Tylko VA-10 Planned w roadmap — bez kodu |
| D-95 | Gateway/ElevenLabs już PCM 16 kHz; UI wysyłało UTF-8 stub + przycisk | UI: AudioWorklet → PCM; docs/kontrakt/testy |
| D-96 | `utterance_end` default `signal` | Default `vad`; UI bez `end_of_speech`; testy ciszy/pauzy/barge-in |
