# VA-11 — Gemini Live (tryb rozmowy per rozmowa)

Status: implementacja gotowa, PR otwarty (nie zmergowany). Decyzja: D-109.

## Zakres
- bot-core: `gemini_live.py` (token efemeryczny `auth_tokens`, prompt, narzędzie `ask_simplybot`),
  `routers/voice_live.py` (`/v1/live/sessions|ask|transcript`), `voice_mode` w ustawieniach konta
  (migracja kolumny) i w rozmowie (admin: lista, szczegóły, Debug), `GEMINI_API_KEY`,
  `GEMINI_LIVE_MODEL`, `VOICE_GATEWAY_MAX_CALL_S`.
- UI: `live/liveSession.ts` (rdzeń, testowalny), `livePcmPlayer.ts`, `useGeminiLive.ts`,
  przełącznik w Ustawienia → Głos, tryb w Rozmowy/Debug.
- Diagram: `docs/architecture/voice.html` (węzeł Gemini Live).

## Weryfikacja
- pytest 649 zielone, ruff, mypy; vitest 150, tsc, biome.
- Live (własny bot-core :18766, Gemini Live `gemini-4-live`, wejście tekstowe): pytanie o opłatę →
  narzędzie → dopytanie o produkt → odpowiedź „nie wiem, przekażę konsultantowi”; transkrypty w rozmowie.

## Nie zweryfikowane / do zrobienia
- Ścieżka audio z mikrofonu przez przeglądarkę (AudioWorklet → Gemini) — test ręczny właściciela.
- Selektor trybu w zakładce „Rozmowa głosowa” i przycisk „Zadzwoń” — po merge `feat/voice-tab` (rebase).
- Gateway `chained` czyta `voice_mode` z konta przy tworzeniu rozmowy (`POST /v1/conversations`);
  przekazanie jawnego trybu z UI wymaga dopisania pola w kliencie gateway (po voice-tab).
- RODO: audio i treść rozmowy trafiają do Google (Q-56).
