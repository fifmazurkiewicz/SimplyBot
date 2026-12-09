# fix-dialog-context-voice — progress

## 1. Kontekst dialogu (D-104)
- Przyczyna: klasyfikator dostaje samo `text` (bez historii), a po dopytaniu bota nic nie pamiętało pytania →
  „karta debetowa” = `unclear` → „Nie zrozumiałem…”; „aha” tak samo.
- Zmiana: `Conversation.pending_clarification`; krótka odpowiedź łączona z pytaniem i klasyfikowana ponownie;
  wtrącenia (aha/ok) → `responder.acknowledge`. Testy: `tests/test_dialog_context.py` (7 scenariuszy wielotur).
- Powtórka pytania → timeout wiedzy: naprawione w PR #209 (D-103).

## 2. Głos Track A
- Zmierzone (Chrome + fałszywy mikrofon, Playwright z cache npx; WS-klient z prawdziwą sesją):
  Vite :5173 → /v1/voice → bramka :8002 działa (start → `ready`, powitanie + audio). Brak wejścia WS do bramki w
  zgłoszeniu nie odtworzony (możliwe: bramka wstała dopiero po zgłoszeniu; logi uvicorn WS są na INFO).
- Znalezione realne defekty:
  1. Bramka :8002 działa z `VOICE_GATEWAY_STT/TTS_BACKEND=elevenlabs` (lokalny `.env`), nie jako stub; STT dostaje
     syntetyczny ton → `speech_unavailable`.
  2. Stub STT dekodował PCM jako UTF-8 → śmieci → bot-core 422 → `bot_core_unavailable`; rozmowa stub z mikrofonem
     była niemożliwa. Fix: PCM → wypowiedź demo (`STUB_PCM_TRANSCRIPT`).
  3. UI przy zamknięciu 1011 zastępował przyczynę z ramki `error` komunikatem „bot-core niedostępny”. Fix: `serverErrorRef`.
- Live stub (własna bramka :8012, bot-core :8080 bez restartu): ready → powitanie → transcript → filler → odpowiedź → final.
- Właściciel: żeby użyć stub na :8002, ustaw `VOICE_GATEWAY_STT_BACKEND=stub` i `VOICE_GATEWAY_TTS_BACKEND=stub` i zrestartuj bramkę.


## 3. Aktualizacja koordynatora (live)
- Głos: bramka na ElevenLabs. Diagnostyka tą samą ścieżką kodu (klucz tylko z env, nie wypisany): STT OK (połączenie,
  commit), **TTS → HTTP 401 `detail.status=quota_exceeded`** — wyczerpany limit/kredyty TTS konta; klucz i voice_id poprawne
  (`/v1/voices` 200). To nie konfiguracja/model/format. Akcja właściciela: doładować/odnowić limit ElevenLabs (lub stub).
- Zmiana: `SpeechError.reason` (slug: etap + klasa wyjątku + kod HTTP/WS + kod dostawcy `[a-z_]`, bez treści/nagłówków/klucza);
  log bramki `speech provider unavailable reason=tts_http:401:quota_exceeded`. UI: przyczyna z ramki `error` nie jest
  zasłaniana „bot-core niedostępny” (wcześniej w tym PR).
- Dialog: „karta debetowa mastercard” → klasyfikator bez historii dał `unclear`. Dodano fallback: pending trzyma pierwotną
  klasyfikację; gdy odpowiedź wskazuje opcję z dopytania (wspólny rdzeń słowa lub produkt z katalogu), zostajemy przy
  intencji pierwotnego pytania. Śmieci („yyy znowu”) nadal → „nie zrozumiałem”.
- Live bot-core działa na starym kodzie — poprawki dialogu wymagają restartu po merge.
