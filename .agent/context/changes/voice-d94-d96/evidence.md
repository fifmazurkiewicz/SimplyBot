# evidence — voice-d94-d96

## Regression table (behavioral)

| Test | Behavior | Catches | Would fail if |
|---|---|---|---|
| `test_default_utterance_end_is_vad` | Domyślnie VAD | Powrót do `signal` jako default | `utterance_end` default ≠ `vad` |
| `test_vad_ends_utterance_after_configured_silence` | Koniec po ciszy ≥ threshold | Zbyt agresywny/leniwy VAD | Cisza 600 ms nie zamyka |
| `test_vad_ignores_short_pause_inside_speech` | Krótka pauza ≠ koniec | Fałszywy koniec przy pauzie | 200 ms ciszy zamyka turę |
| `test_vad_ends_turn_without_end_of_speech_signal` | WS tura bez sygnału UI | UI wymagany do końca | Brak transcript bez `end_of_speech` |
| `test_vad_short_pause_does_not_start_turn` | Integracja: krótka pauza | Fałszywa tura | Turn po 200 ms ciszy |
| `test_speak_with_barge_stops_before_second_chunk` | Barge-in VA-05 | Regresja barge-in | Audio nie przerywa TTS |
| `test_audio_contract_pcm_16khz_mono_s16le_constants` | Kontrakt 16 kHz s16le | Rozjazd formatu | Złe stałe próbkowania |
| UI `pcmCapture` / `UPLINK_PCM` | Ten sam kontrakt po stronie UI | Rozjazd UI↔docs | Inne Hz/kanały/bity |
| UI VoiceCall PCM bez `end_of_speech` | UI nie zależy od sygnału | Powrót formularza stub | Przycisk „Koniec wypowiedzi” wraca |

## Commands (offline, $0)

```text
uv run pytest voice/gateway/tests/test_utterance_end.py \
  voice/gateway/tests/test_ws_session.py \
  voice/gateway/tests/test_voice_gateway.py -q
# 30 passed

cd ui && npm test -- src/VoiceCall.test.tsx src/pcmCapture.test.ts src/voiceGateway.test.ts
# 12 passed
```
