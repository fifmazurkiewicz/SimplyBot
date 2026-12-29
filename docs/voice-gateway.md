# Voice gateway

## Rola

`UI ──audio WS──► voice gateway (port 8002) ──tekst tury (SSE)──► bot-core (:8080 lokalnie)`

Gateway tłumaczy audio na tekst tury i zdania bota na audio. **Nie podejmuje
decyzji biznesowych** (D-04). Transkrypt trafia do bot-core w turze; nagranie
audio sesji (VA-08) wysyła po zakończeniu WS jako `PUT …/recording`.
Rozmowa ma kanał `voice` (D-73).

## Protokół WebSocket `/v1/voice/ws`

Handshake musi mieć nagłówek `Origin` z `VOICE_GATEWAY_ALLOWED_ORIGINS` oraz
cookie sesji (D-61). Inaczej zamknięcie `1008` przed `accept`; sesja siedzi w
cookie, więc bez sprawdzenia originu każda strona mogłaby otworzyć gniazdo
(cross-site WebSocket hijacking). Gateway nie waliduje sesji sam: przekazuje
cookie i `X-CSRF-Token` do bot-core, który jest jedynym rozstrzygającym
(D-94, VA-10: w deployu także token serwisowy, konfiguracja w [instrukcji instalacji](installation.md#token-serwisowy-va-10)).

| Kierunek | Ramka | Znaczenie |
|---|---|---|
| UI → GW | text `{"type":"start","csrf_token","persona_id?","profile_id?","voice_mode?","elevenlabs_voice_id?","speech_rate?"}` | pierwsza wiadomość; tworzy rozmowę `channel=voice`; `voice_mode` per rozmowa (`chained_elevenlabs` \| `gemini_live`, domyślnie z Ustawienia → Głos) |
| GW → UI | text `{"type":"ready","conversation_id","max_call_s"}` | rozmowa gotowa; `max_call_s` z `VOICE_GATEWAY_MAX_CALL_S` (domyślnie 180); zaraz potem powitanie jako `sentence` + audio |
| UI → GW | binary | fragment audio wypowiedzi — **PCM 16 kHz mono s16le** (D-95) |
| UI → GW | text `{"type":"end_of_speech"}` | opcjonalny koniec wypowiedzi (`VOICE_GATEWAY_UTTERANCE_END=signal`); przy domyślnym `vad` UI go nie wymaga |
| GW → UI | text `{"type":"transcript","text","confidence"}` | wynik STT |
| GW → UI | text `{"type":"sentence"\|"filler","text"}` + binary | zdanie / fraza wypełniająca; ramki binarne zaraz po tekstowej to jego audio (TTS: PCM 24 kHz mono s16le) |
| GW → UI | text `{"type":"final","intent","route","end_conversation","escalation_reason"}` | koniec tury; reszta pól `final` z bot-core nie jest przekazywana |
| GW → UI | text `{"type":"barge_in"}` | użytkownik przerwał odtwarzanie TTS; UI przerywa playback |
| UI → GW | text `{"type":"end"}` | UI kończy rozmowę (zamknięcie `1000`) |
| GW → UI | text `{"type":"error","code"}` | `invalid_start`, `unauthenticated`, `conversation_unavailable`, `audio_too_large`, `session_limit`, `empty_utterance` (niekrytyczny), `unknown_message` (niekrytyczny), `speech_unavailable` (ogólny), jawne kody STT/TTS (`stt_too_long`, `pcm_odd_bytes`, `stt_closed_early`, `stt_bad_event`, `stt_event:*`, `tts_empty`, `tts_too_large`, `tts_http:*`, `stt_*:Exc` / `tts_*:Exc`), `bot_core_unavailable` |

Zamknięcia: `1000` normalne (w tym `end_conversation` z bot-core), `1008`
polityka (origin, sesja, zły start, limit rozmowy), `1009` za duże audio,
`1011` błąd bot-core. Strumień tury bez `final` to błąd, nie sukces.

## Lista głosów `GET /v1/voice/voices`

Wybór głosu w Ustawieniach → Głos i w grupie „Głos” na ekranie Rozmowa głosowa.
Wymaga sesji (cookie jest sprawdzane przez `GET /v1/bot-profiles` w bot-core; 401/403 przechodzą dalej,
inna awaria → 502). Klucz `VOICE_GATEWAY_ELEVENLABS_API_KEY` zostaje w gateway; lista z ElevenLabs
(`/v1/voices`) jest cache'owana 10 min, polskie głosy pierwsze, `preview_url` tylko `https://`.
Bez klucza lub przy awarii dostawcy: `{"source": "profiles"}` z unikalnymi głosami profili bota (bez próbek).
Odpowiedź: `{"source": "elevenlabs"|"profiles", "voices": [{id, name, language, preview_url}]}`.
Zapis wyboru jak dotąd: `PUT /v1/me/voice-settings` (per konto); `GET /v1/bot-profiles` zwraca też
`elevenlabs_voice_id` i `speech_rate` profilu (wartości „z profilu”).

## Ręczne ID głosu i nadpisania rozmowy

`GET /v1/voice/voices/{voice_id}` sprawdza ID przez ElevenLabs (`GET /v1/voices/{id}`) i zwraca
`{id, name, language, preview_url}`. ID: 10–40 liter i cyfr. Wymaga sesji; limit 20 sprawdzeń na
minutę na sesję (`429`, wspólny ze sprawdzaniem przy `start`). Błędy w `detail.code`: `invalid_voice_id` (422), `voice_not_found` (404),
`voice_no_access` (422), `voice_check_unavailable` (503: brak klucza, klucz bez prawa odczytu głosów lub awaria dostawcy). Odmowa
dostawcy nigdy nie daje 401, więc nie wylogowuje.

`start` przyjmuje opcjonalne `elevenlabs_voice_id` i `speech_rate` (0.5–2.0) tylko na tę rozmowę:
brak pola = ustawienia konta, `null` = wartość z profilu. Podane ID jest sprawdzane przed
utworzeniem rozmowy (`error` z kodem jak wyżej); gdy nie da się go sprawdzić, rozmowa rusza, a błąd
zgłosi TTS. Zapis na koncie nadal przez `PUT /v1/me/voice-settings`, które sprawdza tylko format
(bot-core nie ma klucza ElevenLabs); istnienie głosu sprawdza UI i bramka.

## Format audio (D-95)

| Kierunek | Format |
|---|---|
| UI → gateway | surowe **PCM signed 16-bit little-endian, mono, 16 kHz**, bez WAV/WebM; pełne próbki (parzysta liczba bajtów) w każdej ramce |
| gateway → UI (TTS ElevenLabs) | PCM16 LE mono **24 kHz**; gateway **przepakowuje** `aiter_bytes` na ramki wyrównane do próbki, zwykle **4800 B ≈ 100 ms**, ostatnia reszta na końcu zdania (niepełna próbka odrzucana) |
| stub STT/TTS | tryb developerski: bajty UTF-8 jako tekst; prawdziwe PCM z mikrofonu → stała wypowiedź demo „Ile kosztuje wypłata z bankomatu za granicą?” — **nie** zastępuje kontraktu PCM |

UI przechwytuje mikrofon przez AudioWorklet, resampluje do 16 kHz i wysyła
ramki binarne. Gateway (VAD, ElevenLabs STT) zakłada ten sam kontrakt wejściowy.

## VA-01: zakładka „Rozmowa głosowa” i przycisk „Zadzwoń”

Zakładka **Rozmowa głosowa** w górnym menu (obok Czat / Rozmowy / Debug) zbiera
przycisk **Zadzwoń**, wybór profilu bota, status połączenia, transkrypt na żywo
(klient, bot, filler, barge-in) i komunikaty błędów. Zakładka **Czat** jest
wyłącznie tekstowa; surowy JSON śladu (chunki Raggera) nie pojawia się w Czacie —
tylko w **Debug** (link „zobacz w Debug” przy turze z wiedzą).

1. UI prosi o mikrofon (`getUserMedia`) po kliknięciu, nie wcześniej.
2. Otwiera `ws(s)://<origin>/v1/voice/ws` (ten sam origin; w dev proxy Vite
   `/v1/voice` → `127.0.0.1:8002` z `ws: true`), wysyła `start` z tokenem CSRF
   odczytanym z cookie `sb_csrf`.
3. Strumieniuje PCM 16 kHz; koniec wypowiedzi wykrywa gateway (VAD, D-96).
   Opcja `VOICE_GATEWAY_UTTERANCE_END=signal` przyjmuje `end_of_speech` z UI.
4. Odtwarza ramki binarne w kolejności; na `barge_in` zatrzymuje audio.
   Stany: łączenie, rozmowa, błąd, brak zgody na mikrofon.
5. Przy awarii STT/TTS gateway loguje `speech provider unavailable reason=<slug>`
   i wysyła ten slug jako `error.code` (UI mapuje na konkretny komunikat PL).
6. Limit rozmowy: `VOICE_GATEWAY_MAX_CALL_S` (domyślnie 180). Od `ready` odlicza
   się czas. Jeśli limit minie w trakcie odpowiedzi bota, gateway dokańcza ją
   (do `VOICE_GATEWAY_CALL_GRACE_S`, domyślnie 20 s), potem mówi „Minął limit czasu
   rozmowy. Dziękuję za rozmowę. Do usłyszenia.” i zamyka WS (`final` z
   `intent=call_limit`, `end_conversation=true`). UI pokazuje licznik pozostałego
   czasu w zakładce **Rozmowa głosowa**.

## Tryb Gemini Live (VA-11 / D-109)

Tryb rozmowy jest wybierany **per rozmowa** (domyślnie z Ustawienia → Głos) i zapisany w
rozmowie bot-core (`voice_mode`, widoczny w Rozmowy/Debug). `chained_elevenlabs` to opisany wyżej tor
przez gateway. `gemini_live` **omija gateway**: przeglądarka łączy się bezpośrednio z Gemini
Live, a bot-core jest jedynym źródłem wiedzy.

```
UI ──POST /v1/live/sessions──► bot-core ──mint token──► Gemini (klucz tylko tu)
UI ◄──────── token 1×, model, prompt, narzędzie ────────┘
UI ══ audio PCM 16 kHz ↔ PCM 24 kHz ══► Gemini Live
Gemini ──toolCall ask_simplybot(query)──► UI ──POST /v1/live/{id}/ask──► bot-core (run_turn)
UI ──POST /v1/live/{id}/transcript──► bot-core (to, co padło głosem)
```

* `POST /v1/live/sessions` (sesja konta + CSRF; opcjonalnie `{"profile_id"}` dla tej rozmowy):
  tworzy rozmowę `voice` z `voice_mode=gemini_live` i wydaje token efemeryczny
  (`uses=1`, konfiguracja sesji — model, prompt, narzędzie — zablokowana w tokenie).
  Limit 6 sesji/min na konto. Brak `GEMINI_API_KEY` → 503 `gemini_not_configured`.
* `POST /v1/live/{id}/ask` `{"query"}` — narzędzie modelu: ta sama tura co czat (produkt i
  dopytanie D-106, Ragger, cytaty, eskalacje). Zwraca `answer`, `clarification_needed`,
  `end_conversation`, `escalated`, `sources`. Max 40 wywołań na rozmowę.
* `POST /v1/live/{id}/transcript` `{"role","text"}` — transkrypt wypowiedzi (STT/TTS Gemini),
  zapisany jako tura z `intent=live_speech` obok tur z narzędzia (które mają ślad Debug).
* Dostęp tylko do rozmów `live` swojego konta (obce, tekstowe i zwykłe głosowe → 404);
  po `VOICE_GATEWAY_MAX_CALL_S` (+15 s zapasu) → 409.
* **Zasada krytyczna:** prompt zabrania odpowiedzi z własnej wiedzy; przy braku wyniku
  narzędzia model mówi „nie wiem, przekażę sprawę konsultantowi”. Prompt to nie jedyna
  bariera: model nie ma żadnego innego narzędzia, a klient odrzuca nieznane wywołania.
* Ograniczenia: token pozwala połączyć się wprost z Gemini, więc zawartość rozmowy trafia do
  Google (RODO — opis w `docs/ops-rodo-retention.md`, decyzja Q-56); model może w teorii powiedzieć coś spoza wyniku
  narzędzia — prompt to ogranicza, ale nie gwarantuje; ścieżka audio z mikrofonu wymaga
  testu ręcznego (smoke automatyczny używa wejścia tekstowego).

### Zasady rozmowy, `end_call` i zakończenie (D-161, D-167, D-168)

* **`end_call`.** Model ma jedno narzędzie poza `ask_simplybot`: `end_call`. Wołany jest, gdy
  `ask_simplybot` zwróci `end_conversation=true`, gdy klient odpowie „nie” / „nie, dziękuję” lub się
  żegna („to wszystko, dziękuję”), i zawsze, gdy sam model mówi „Do widzenia”. Samo podziękowanie po
  odpowiedzi („dzięki”, „Jasne. Super, dziękuję.”) model przekazuje do `ask_simplybot`; bot-core
  rozpoznaje zamknięcie bez klasyfikatora i Raggera i w głosie zwraca `end_conversation=true`
  (w czacie samo podziękowanie rozmowy nie kończy). „Dziękuję” w środku prośby nie kończy rozmowy.
* **Okno nasłuchu po pożegnaniu (D-168).** Po `end_call`, `end_conversation` albo krótkim „Do widzenia”
  UI (`ui/src/live/liveSession.ts`, `closeAfterFarewell`) dogrywa audio bota i trzyma mikrofon
  otwarty jeszcze `FAREWELL_GRACE_MS` = 3 s, liczone od końca odtwarzania. Niepusta transkrypcja
  mowy klienta w oknie anuluje rozłączenie i rozmowa toczy się dalej; cisza lub sam szum → zapis
  zakończenia i rozłączenie. Gdy model nie domknie tury po `end_call`, rozłączenie następuje
  po 10 s. Tor ElevenLabs i czat bez zmian.
* **Bez formatowania i bez czytania źródeł.** Prompt Live zakazuje tabel, list, punktorów,
  numeracji i Markdown; na prośbę o tabelę model przekazuje słowa klienta do `ask_simplybot` i czyta
  zwróconą treść zwykłymi zdaniami. Nie czyta „Źródło:”. Zastrzeżenie, że opłaty różnią się między
  kontami, pada tylko raz i tylko przy wariantach kilku produktów, gdy klient nie wskazał swojego.

### Ustawienia Live (D-127)

* `GET/PUT /v1/me/voice-settings` niesie `live` (`voice_name`, `language_code`, `silence_ms`,
  `start_sensitivity`, `end_sensitivity`, `pace`; `null` = domyślne). `POST /v1/live/sessions`
  przyjmuje `{"live": {...}}` na tę rozmowę (wygrywa z kontem). Pola spoza listy (np. `model`,
  `systemInstruction`, `tools`) → 422 i brak tokenu; wartości spoza białej listy → 422.
* `GET /v1/live/options` — biała lista dla UI (głosy, języki, zakres ciszy, możliwości modelu).
* Odpowiedź sesji zwraca `speech_config`, `realtime_input_config` itd. — dokładnie to, co jest
  zablokowane w tokenie; klient łączy się z tymi wartościami.
* Admin (profil bota, `PUT /v1/admin/settings/bot-profiles`): `live_temperature`,
  `live_affective_dialog`, `live_proactive_audio` — wysyłane tylko, gdy model je wspiera
  (`live_capabilities` w odpowiedzi admina). `GEMINI_LIVE_LANGUAGE` (domyślnie `pl-PL`, puste =
  bez `languageCode`).

Smoke płatny: `scripts/gemini_live_smoke.mts` (instrukcja w nagłówku pliku; ~0,01–0,03 USD).

## Turn-taking i barge-in (VA-05 / D-96)

- Domyślnie `VOICE_GATEWAY_UTTERANCE_END=vad`: po wykryciu mowy cisza dłuższa niż
  `VOICE_GATEWAY_VAD_SILENCE_MS` (domyślnie 600 ms, próg energii
  `VOICE_GATEWAY_VAD_ENERGY_THRESHOLD=400`) kończy wypowiedź → STT → tura.
- UI **nie zależy** od sygnału końca; `end_of_speech` działa nadal przy
  `utterance_end=signal` albo jako jawny commit.
- Gateway czyta gniazdo w tle; w trybie VAD ramki PCM powyżej progu energii w trakcie TTS przerywają odtwarzanie
  i wołają `POST /v1/conversations/{id}/interrupt` z listą niewypowiedzianych
  zdań (bot-core może zwrócić 404 — gateway kontynuuje).
- Po barge-in kolejne audio wchodzi w następną wypowiedź; VAD zamyka ją po ciszy.
- Do STT trafia tylko wypowiedź: audio od wykrycia mowy plus ok. 500 ms sprzed progu.
  Cisza i czas odtwarzania odpowiedzi nie liczą się do limitu 30 s. Gdy wypowiedź dojdzie do
  limitu (np. szum stale powyżej progu), gateway zamyka ją i rozpoznaje to, co ma, bez błędu.
- UI nie wysyła mikrofonu, dopóki gra powitanie. Gdy bot ma głos (odpowiada lub audio jeszcze
  gra), przerywa mu dopiero ok. 200 ms mowy; początek wypowiedzi jest buforowany i dosyłany.
- `empty_utterance` (szum, echo) UI pokazuje w statusie, nie jako błąd.

## Frazy wypełniające (VA-06)

SSE tury kanału `voice` nie niesie `delta` ani `retract` (D-165 dotyczy tylko czatu); gateway
przekazuje do TTS wyłącznie `sentence` i `filler`.


- Po `transcript` gateway otwiera strumień SSE tury w bot-core. Gdy klasyfikacja
  lub wiedza trwa dłużej niż `BOT_CORE_FILLER_AFTER_S` (domyślnie 0,7 s), bot-core
  emituje co najwyżej jedno `event: filler` z tekstem „Chwileczkę, sprawdzam.”
  (ten sam kontrakt co czat tekstowy, ADR 0001 §5).
- Gateway mapuje je na `{"type":"filler","text"}` i syntezuje audio jak dla
  `sentence` (w tym barge-in z VA-05). UI pokazuje filler w statusie rozmowy,
  zanim pojawi się pierwsze zdanie odpowiedzi.
- Gateway **nie** emituje własnych fillerów podczas STT — cisza do `transcript`
  jest akceptowalna w MVP.

## Latencja (VA-07)

- Gateway mierzy `stt_ms` (pierwsza ramka audio → transkrypt) i `tts_ms` (synteza w turze).
- W `POST /turns` idzie `client_latency_ms` (tylko klucze `*_ms`, bez PII); bot-core dokłada
  `classify_ms`, `ragger_ms`, `llm_ms`, `turn_total_ms` w SSE `final` i w turach admina.
- Ramka WS `final` zawiera złączone `latency_ms`; gateway loguje je przy `INFO`.
- D-142: `tts_first_sentence_ms` (wysłanie tury do bot-core → pierwsze zdanie odpowiedzi przekazane
  do TTS) i `tts_first_audio_ms` (to zdanie → pierwsza ramka audio). Wypełniacz się nie liczy.
- Po `final` (i po barge-in) gateway woła `PUT /v1/conversations/{id}/turn-latency` z `request_id`
  tury i czasami `tts_*`; bot-core dopisuje je do Debug i Langfuse. Best-effort, limit 2 s: błąd
  nie przerywa rozmowy, w Debug po prostu nie ma tych pozycji.

## Nagranie (VA-08)

- Gateway buforuje ramki audio wejściowe i TTS; po zamknięciu sesji woła
  `PUT /v1/conversations/{id}/recording` (właściciel, kanał `voice`).
- Retencja nagrań: OPS-02 / D-108 (domyślnie 30 dni; `BOT_CORE_RETENTION_RECORDING_DAYS`; wcześniej D-72 bez TTL — Q-56).
- Admin: `GET /v1/admin/conversations/{id}/recording` + odtwarzacz w UI (CORE-12).

## Ograniczenia
- Przed deployem skonfiguruj sekret VA-10 w obu usługach.
- Pełny zapis `/interrupt` w bot-core — osobne zadanie (ADR §2).

## Diagnostyka krótkiej próby PL

Po zalogowaniu otwórz zakładkę **Rozmowa głosowa** i wybierz **Zadzwoń**.
Powitanie powinno być słyszalne. Zapytaj „Ile kosztuje prowadzenie Konta za
Zero?” i zrób pauzę. Sprawdź transkrypt i odpowiedź audio. W zakładce **Debug**
administrator może potwierdzić wywołanie Raggera i cytat dla tej tury. Aby
sprawdzić barge-in, zacznij mówić w trakcie odpowiedzi i sprawdź, czy
odtwarzanie ucichło i kolejna wypowiedź dotarła w całości.

| Objaw | Gdzie sprawdzić |
|---|---|
| Brak zgody na mikrofon | Uprawnienia witryny w przeglądarce |
| Brak lub niedostępność urządzenia | Wybrany mikrofon i ustawienia systemu |
| Konkretny komunikat STT/TTS w UI | Log gateway: `reason=` (`stt_too_long`, `pcm_odd_bytes`, `stt_closed_early`, `stt_bad_event`, `tts_empty`, …); klucz, głos, format PCM |
| Bot-core jest niedostępny | Adres bot-core widziany przez gateway i jego endpoint zdrowia |
| Baza wiedzy jest niedostępna | Ślad tury w Debug i wynik wyszukania w grupie `simplybot` |
