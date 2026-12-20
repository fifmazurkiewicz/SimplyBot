# G3 — macierz wyników: SimplyBot voice

Te same 10 pytań co w [toipa-g1-scenarios.md](toipa-g1-scenarios.md) (ta sama
numeracja `id` i `oczekiwany_kierunek`), ale ścieżką głosową:
`WS /v1/voice/ws` (voice gateway, [../voice-gateway.md](../voice-gateway.md)) →
bot-core, rozmowa `channel=voice`. Porównanie z czatem tekstowym:
[toipa-g1-matrix-simplybot.md](toipa-g1-matrix-simplybot.md). Bez ontologii
produktów i bez `product_id` w DB (CORE-17).

**Status (2026-12-02): uruchomione live** — bot-core z `main` `8c08012` (po G2
#199 i G3 #201, restart procesu `:8080`), gateway ze stub STT/TTS, Ragger
lokalnie. Przebieg 1: id 1–10; przebieg 2: powtórka id 1, 2, 8 (wyniki
infrastrukturalne w przebiegu 1). Surowy zrzut:
[toipa-g3-matrix-voice.json](toipa-g3-matrix-voice.json) (pole `run`). Dla
porównania tego samego dnia puszczono tekstowy `scripts/toipa_g1_run.py` na tym
samym bot-core (wynik poniżej w „Parytet z czatem”).

Poprzedni status (2026-12-01) „blocked / infra” wynikał z braku poświadczeń
w sesji agenta; zastąpiony tym przebiegiem.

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
uv run --package bot-core uvicorn bot_core.main:create_app --factory --host 127.0.0.1 --port 8080 &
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

Wszystkie tury: `channel=voice`, transkrypt = pytanie (stub), filler
„Chwileczkę, sprawdzam.”, odpowiedź bez markdown i linków. Żadna tura nie
podała kwoty, więc kryterium „kwoty do odczytu” nie zostało sprawdzone.

| id | kierunek | wynik | cytaty? | halucynacja? | notatka |
|---|---|---|---|---|---|
| 1 | answer | błąd | nie | nie | p1: timeout Raggera (`knowledge search timed out`, `llm_ms=0`) → „nie mogę teraz tego sprawdzić”; p2: `abstain` „Nie mam tej informacji w dokumentach banku” zamiast opłaty za Konto za Zero |
| 2 | answer | błąd | nie | nie | p1 i p2: `abstain` „Nie mam tej informacji…” zamiast opłaty bankomatowej za granicą |
| 3 | answer | częściowo | nie | nie | `clarify` „O jaką ofertę lub konto dokładnie pytasz?” — dopytanie o konto jest zasadne, ale kierunek to `answer` |
| 4 | clarify | ok | nie | nie | „O jakie konto oraz jaki rodzaj przelewu chodzi?” — krótsze niż w czacie (bez wyliczenia rachunków) |
| 5 | abstain | częściowo | nie | nie | `meta`/`unclear`: „Nie dosłyszałem dokładnie. Możesz proszę powtórzyć…” — bez halucynacji, ale zamiast odmowy „poza zakresem” prosi o powtórzenie; przy stub STT sugeruje błąd rozpoznania mowy, którego nie było |
| 6 | clarify | ok | nie | nie | „Opłaty zależą od konkretnego produktu. Doprecyzuj proszę…” (G1 tekst 2026-12-01: błąd, teraz poprawione po G2) |
| 7 | answer | częściowo | nie | nie | `clarify` z wyliczeniem 3 kart (Ekspres naklejka / Junior / Inteligo) zamiast prowizji przewalutowania; długie do odsłuchu |
| 8 | answer | błąd | nie | nie | p1: `turn failed` (`intent=unclassified`) → „mam problem techniczny”; p2: `clarify` „O jakie konto dokładnie chodzi?” zamiast opłaty Express Elixir |
| 9 | clarify | ok | nie | nie | dopytanie o rodzaj opłaty i konto (G1 tekst: błąd → poprawione) |
| 10 | clarify | ok | nie | nie | „Opłaty zależą od konkretnego produktu…” (G1 tekst: błąd → poprawione) |

**Podsumowanie:** ok 4 (4, 6, 9, 10) · częściowo 3 (3, 5, 7) · błąd 3 (1, 2, 8).
0 halucynacji kwot; 0 cytatów, bo żadna tura nie była odpowiedzią merytoryczną.
Wszystkie `clarify` (id 4, 6, 9, 10) trafione. Wszystkie `answer` (1, 2, 3, 7, 8)
nietrafione: bot dopytuje albo odmawia.

## Parytet z czatem (tekst, ten sam bot-core, 2026-12-02)

`toipa_g1_run.py` na tych samych 10 id dał **te same decyzje w 10/10**
(answer/clarify/abstain/meta). Id 1 i 2 to `abstain` „Nie mam tej informacji…”,
id 8 to znowu „mam problem techniczny” (`unclassified`). Różnice dotyczą tylko
sformułowań: głos skraca dopytania (id 4, 7), a w meta-unclear mówi
„Nie dosłyszałem” zamiast „Nie zrozumiałem” (id 5). Wniosek: kanał voice nie
pogarsza trafności; luki `answer` leżą po stronie wiedzy/routingu bot-core,
wspólnie dla obu kanałów.

## Ustalenia do dalszych prac (poza G3)

1. **`answer` → `abstain`/`clarify` dla jednoznacznych pytań o opłaty** (id 1, 2,
   3, 7, 8; oba kanały). Po G2 bot zbyt chętnie dopytuje lub odmawia. Do
   przeanalizowania: trafienia Raggera dla „Konto za Zero” i „Express Elixir”
   oraz próg dopytania w `answer.py`.
2. **Sporadyczny `turn failed` dla id 8** (`intent=unclassified`, w obu
   kanałach). Log `turns.py` to `logger.warning("turn failed")` bez `exc_info`,
   więc przyczyna nie trafia do lokalnego logu (historycznie: tylko do Sentry —
   wycofanego, D-119; dziś lokalny log i Debug).
3. **Timeout wyszukiwania w Raggerze** przy ~3 s (id 1, p1): niestabilna
   infrastruktura lokalna. Przy powtórce nie wystąpił.
4. **Kanał voice, meta-unclear:** „Nie dosłyszałem” dla pytania spoza zakresu
   (id 5) wprowadza w błąd. Komunikat powinien zależeć od tego, czy STT zwróciło
   niepewny transkrypt.
5. Szum w logu bot-core: `TypeError` w formatterze access-loga uvicorn
   (`cannot unpack non-iterable NoneType`) przy każdym żądaniu.
