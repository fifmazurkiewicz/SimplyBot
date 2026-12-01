# Voice gateway Track A (VA-01 design, VA-02 szkielet)

Status: VA-06 — `filler` z bot-core (`BOT_CORE_FILLER_AFTER_S`) idzie tym samym
kanałem co `sentence` (tekst WS + TTS, z barge-in z VA-05). Stuby bez sieci;
ElevenLabs: VA-03/VA-04. Granice: ADR 0001 §1–§2, §6.

## Rola

`UI ──audio WS──► voice gateway (port 8002) ──tekst tury (SSE)──► bot-core`

Gateway tłumaczy audio na tekst tury i zdania bota na audio. **Nie podejmuje
decyzji biznesowych** (D-04). Transkrypt trafia do bot-core w turze; nagranie
audio sesji (VA-08) wysyła po zakończeniu WS jako `PUT …/recording`.
Rozmowa ma kanał `voice` (D-73).

## Protokół WebSocket `/v1/voice/ws`

Handshake musi mieć nagłówek `Origin` z `VOICE_GATEWAY_ALLOWED_ORIGINS` oraz
cookie sesji (D-61). Inaczej zamknięcie `1008` przed `accept`; sesja siedzi w
cookie, więc bez sprawdzenia originu każda strona mogłaby otworzyć gniazdo
(cross-site WebSocket hijacking). Gateway nie waliduje sesji sam: przekazuje
cookie i `X-CSRF-Token` do bot-core, który jest jedynym rozstrzygającym.

| Kierunek | Ramka | Znaczenie |
|---|---|---|
| UI → GW | text `{"type":"start","csrf_token","persona_id?"}` | pierwsza wiadomość; tworzy rozmowę `channel=voice` |
| GW → UI | text `{"type":"ready","conversation_id"}` | rozmowa gotowa; zaraz potem powitanie jako `sentence` + audio |
| UI → GW | binary | fragment audio wypowiedzi (limit ramki i wypowiedzi) |
| UI → GW | text `{"type":"end_of_speech"}` | koniec wypowiedzi: STT → tura bot-core |
| GW → UI | text `{"type":"transcript","text","confidence"}` | wynik STT |
| GW → UI | text `{"type":"sentence"\|"filler","text"}` + binary | zdanie / fraza wypełniająca; ramka binarna zaraz po tekstowej to jego audio |
| GW → UI | text `{"type":"final","intent","route","end_conversation","escalation_reason"}` | koniec tury; reszta pól `final` z bot-core nie jest przekazywana |
| GW → UI | text `{"type":"barge_in"}` | użytkownik przerwał odtwarzanie TTS; UI przerywa playback |
| UI → GW | text `{"type":"end"}` | UI kończy rozmowę (zamknięcie `1000`) |
| GW → UI | text `{"type":"error","code"}` | `invalid_start`, `unauthenticated`, `conversation_unavailable`, `audio_too_large`, `session_limit`, `empty_utterance` (niekrytyczny), `unknown_message` (niekrytyczny), `speech_unavailable`, `bot_core_unavailable` |

Zamknięcia: `1000` normalne (w tym `end_conversation` z bot-core), `1008`
polityka (origin, sesja, zły start, limit rozmowy), `1009` za duże audio,
`1011` błąd bot-core. Strumień tury bez `final` to błąd, nie sukces.

## Format audio i stuby (szkielet)

Format audio nie jest jeszcze ustalony (Q-49). Stub STT traktuje bajty jako
UTF-8 tekst, stub TTS zwraca zdanie jako UTF-8. Dzięki temu pion testuje się
bez mikrofonu i bez sieci. Backend inny niż `stub` kończy się błędem startu.

## VA-01: przycisk „Zadzwoń (Track A)” — projekt, bez kodu UI

1. UI prosi o mikrofon (`getUserMedia`) po kliknięciu, nie wcześniej.
2. Otwiera `ws(s)://<origin>/v1/voice/ws` (ten sam origin; w dev proxy Vite
   `/v1/voice` → `127.0.0.1:8002` z `ws: true`), wysyła `start` z tokenem CSRF
   odczytanym z cookie `sb_csrf`.
3. Strumieniuje audio ramkami; koniec wypowiedzi: przycisk / cisza w UI
   (`end_of_speech`) albo `VOICE_GATEWAY_UTTERANCE_END=vad` (PCM 16 kHz, Q-49).
4. Odtwarza ramki binarne w kolejności; na `barge_in` zatrzymuje audio.
   Stany: łączenie, rozmowa, błąd, brak zgody na mikrofon.

## Turn-taking i barge-in (VA-05)

- Gateway czyta gniazdo w tle; ramki audio w trakcie TTS przerywają odtwarzanie
  i wołają `POST /v1/conversations/{id}/interrupt` z listą niewypowiedzianych
  zdań (bot-core może zwrócić 404 — gateway kontynuuje).
- UI może wysłać kolejne audio + `end_of_speech` zaraz po barge-in; gateway
  uruchamia STT i następną turę.

## Frazy wypełniające (VA-06)

- Po `transcript` gateway otwiera strumień SSE tury w bot-core. Gdy klasyfikacja
  lub wiedza trwa dłużej niż `BOT_CORE_FILLER_AFTER_S` (domyślnie 0,7 s), bot-core
  emituje co najwyżej jedno `event: filler` z tekstem „Chwileczkę, sprawdzam.”
  (ten sam kontrakt co czat tekstowy, ADR 0001 §5).
- Gateway mapuje je na `{"type":"filler","text"}` i syntezuje audio jak dla
  `sentence` (w tym barge-in z VA-05). UI pokazuje filler w statusie rozmowy,
  zanim pojawi się pierwsze zdanie odpowiedzi.
- Gateway **nie** emituje własnych fillerów podczas STT — cisza do `transcript`
  jest akceptowalna w MVP (Q-49).

## Latencja (VA-07)

- Gateway mierzy `stt_ms` (pierwsza ramka audio → transkrypt) i `tts_ms` (synteza w turze).
- W `POST /turns` idzie `client_latency_ms` (tylko klucze `*_ms`, bez PII); bot-core dokłada
  `classify_ms`, `ragger_ms`, `llm_ms`, `turn_total_ms` w SSE `final` i w turach admina.
- Ramka WS `final` zawiera złączone `latency_ms`; gateway loguje je przy `INFO`.

## Nagranie (VA-08)

- Gateway buforuje ramki audio wejściowe i TTS; po zamknięciu sesji woła
  `PUT /v1/conversations/{id}/recording` (właściciel, kanał `voice`).
- Brak polityki retencji w MVP (D-72): nagranie żyje w magazynie procesu jak transkrypt.
- Admin: `GET /v1/admin/conversations/{id}/recording` + odtwarzacz w UI (CORE-12).

## Ograniczenia
- Brak tokenu serwisowego gateway → bot-core (Q-48).
- Pełny zapis `/interrupt` w bot-core — osobne zadanie (ADR §2).
