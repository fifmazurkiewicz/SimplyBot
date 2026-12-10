# Smoke TTS PCM — raport antytrzeszczenia

## Werdykt analizy (potwierdzony)

1. **Gateway** wysyłał surowe `aiter_bytes` z ElevenLabs → granice kawałków HTTP nie były wyrównane do 2 B (PCM16).
2. **UI** `playPcm24` odrzucał nieparzyste ramki (`isValidPcm16Frame`) i planował każdy chunk osobnym `AudioBufferSourceNode` po `await ctx.resume()` → dziury / klik.

## Fix

| Warstwa | Zmiana |
|---------|--------|
| Gateway | `Pcm16FramePacker` — wyrównanie do próbki + ramki 4800 B (~100 ms @ 24 kHz) |
| UI | `TtsPcmPlayer` — sekwencyjna kolejka, prefill ~180 ms, fade-in 5 ms, `stop()` barge-in, resampling gdy `sampleRate ≠ 24 kHz` |

## Metoda smoke (WAV / nieciągłość)

1. Zbierz surowe kawałki HTTP TTS (`pcm_24000`) albo syntetyczny PCM pocięty jak `aiter_bytes` (1, 17, 99… B).
2. Przepuść przez `pack_pcm16_frames` → sklej ramki.
3. Zapisz WAV mono s16le 24 kHz.
4. Policzenia **max \|Δ\|** między ostatnią próbką ramki *N* a pierwszą *N+1* (krok 4800 B).
5. Próg regresji: `< 12_000` (pół skali int16). Ciągła sinusoida / naturalna mowa: skok rzędu setek–tysięcy, nie „rozcięcie próbki”.

Testy: `voice/gateway/tests/test_tts_pcm_smoke.py`  
- Offline zawsze: packer + sinusoida.  
- Live: `VOICE_GATEWAY_ELEVENLABS_API_KEY` (+ opcjonalnie `VOICE_GATEWAY_ELEVENLABS_VOICE_ID`), tekst ~jedno zdanie (budżet ≪ 0,05 USD). WAV → `.agent/context/changes/voice-tts-crackle/smoke-tts-packed.wav`.

## Wynik tego przebiegu

- Offline: **pass** (packer odd chunks, sine boundary jump).
- Live ElevenLabs: **pominięty** — brak `VOICE_GATEWAY_ELEVENLABS_API_KEY` w środowisku agenta (bez odczytu `.env`). Właściciel: `uv run pytest voice/gateway/tests/test_tts_pcm_smoke.py -q` z eksportowanym kluczem.
