# sb-voice-start (P1): progress

Branch `fix/sb-voice-start`. Source: owner report, conversation `bdf3577da59c41119fc74cf95db0b26b`.

## Diagnosis (from the stored debug trace and code)

- `Halo?`: classified `banking_general` at 0.59, searched because of the `?`, `timeout:ragger` after 10005 ms.
- `Halo, halo?`: `banking_general` at 0.37; Ragger answered in 3730 ms with no documents.
- Greeting: the UI stopped TTS on a single loud mic frame and sent mic audio while it played;
  the AudioContext was created outside the click.
- `empty_utterance`: VAD fired and STT returned nothing; shown as a red alert. Which sound triggered it is not recorded.
- `stt_too_long`: every frame, silence and playback time included, went to STT and counted to 30 s.
- Truncated transcripts: no evidence in this trace. Client-side frame dropping during bot turns could chop speech (fixed).

## Verification

- pytest 1247 passed, 2 skipped (no live keys); ruff, mypy clean; vitest 230 passed; tsc, biome, build OK.
- Real Gemini Decisions, 7 utterances, 0.0004 USD: line checks `connection_check` >= 0.98.
- Not verified: real microphone and speakers with ElevenLabs.

## Risk scenarios

R-39, R-40, R-41 in `docs/testing-strategy.md` (ratings await owner confirmation).

## Review

Second pass by the authoring session, not independent. No open findings.

## Follow-ups (not in this change)

- Audio dropped by the gateway while a filler phrase plays is lost, including real speech.
- VAD has a fixed energy threshold and no minimum speech length.
