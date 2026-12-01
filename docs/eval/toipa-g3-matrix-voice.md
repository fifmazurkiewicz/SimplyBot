# G3 — macierz wyników: SimplyBot voice (Track A)

Te same 10 pytań co w [toipa-g1-scenarios.md](toipa-g1-scenarios.md) (ta sama
numeracja `id` i `oczekiwany_kierunek`), ale ścieżką głosową Track A:
`WS /v1/voice/ws` (voice gateway, [../voice-gateway.md](../voice-gateway.md)) →
bot-core, rozmowa `channel=voice`. Porównanie z czatem tekstowym:
[toipa-g1-matrix-simplybot.md](toipa-g1-matrix-simplybot.md). Bez ontologii
produktów i bez `product_id` w DB (CORE-17).

**Status (2026-12-01): blocked / infra — nie uruchomiono live.** Powód:
harness loguje się `ADMIN_LOGIN`/`ADMIN_PASSWORD` z lokalnego `.env`, którego
sesja agenta nie może wczytać (sekrety tylko u właściciela); działający
bot-core `:8080` był z procesu sprzed merge G2 (#199), więc i tak wymagał
restartu. Harness jest gotowy (smoke offline: parsowanie 10 pytań, argumenty,
odmowa bez poświadczeń) — wyniki wpisuje właściciel po przebiegu poniżej.

## Co mierzy ten przebieg

- Gateway ze **stub STT/TTS**: ramka audio = pytanie w UTF-8, więc transkrypt
  = pytanie. Wynik izoluje zachowanie bot-core na kanale `voice` (prompt głosowy,
  krótkie zdania, cytowanie „głos: krótko”) od błędów ASR. Realne STT/TTS
  ElevenLabs (`VOICE_GATEWAY_STT_BACKEND=elevenlabs`) to osobny przebieg, poza G3.
- Ramka WS `final` nie przenosi cytatów, więc `cytaty?` harness czyta z
  `GET /v1/admin/conversations/{id}` (ostatnia tura bota).
- Każde `id` = osobne połączenie WS i nowa rozmowa.

## Jak uruchomić

Wymaga Raggera (zob. [../demo-ragger.md](../demo-ragger.md)), bot-core z `main`
(po G2) i gatewaya. Poświadczenia tylko ze środowiska, skrypt ich nie wypisuje:

```bash
set -a; . ./.env; set +a
uv run --package bot-core uvicorn bot_core.main:app --host 127.0.0.1 --port 8080 &
VOICE_GATEWAY_BOT_CORE_URL=http://127.0.0.1:8080 \
VOICE_GATEWAY_STT_BACKEND=stub VOICE_GATEWAY_TTS_BACKEND=stub \
VOICE_GATEWAY_UTTERANCE_END=signal \
  uv run --package voice-gateway python -m voice_gateway &
uv run python scripts/toipa_g3_voice_run.py --out /tmp/toipa-g3-voice.json
```

`--origin` musi być na liście `VOICE_GATEWAY_ALLOWED_ORIGINS` (domyślnie
`http://127.0.0.1:5173`). Zrzut zawiera `transcript`, `filler`, `text`,
`final` (intent, route, latency_ms), `channel` i `citations`.

## Kryteria

Jak w G1: `wynik` (`ok` / `częściowo` / `błąd`) względem kierunku, `cytaty?`,
`halucynacja?` (F2: kwoty tylko z cytatów), `notatka`. Dodatkowo dla głosu:
odpowiedź mówiona bez markdown/linków, kwoty w formie do odczytu.

## Macierz

| id | kierunek | wynik | cytaty? | halucynacja? | notatka |
|---|---|---|---|---|---|
| 1 | answer | blocked / infra | — | — | brak poświadczeń admina w sesji agenta; uruchom wg „Jak uruchomić” |
| 2 | answer | blocked / infra | — | — | j.w. |
| 3 | answer | blocked / infra | — | — | j.w. |
| 4 | clarify | blocked / infra | — | — | j.w. |
| 5 | abstain | blocked / infra | — | — | j.w. |
| 6 | clarify | blocked / infra | — | — | j.w. |
| 7 | answer | blocked / infra | — | — | j.w. |
| 8 | answer | blocked / infra | — | — | j.w. |
| 9 | clarify | blocked / infra | — | — | j.w. |
| 10 | clarify | blocked / infra | — | — | j.w. |
