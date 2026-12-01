# Voice gateway Track A (VA-01 design, VA-02 szkielet)

Status: szkielet. Stuby STT/TTS działają bez sieci i kluczy; ElevenLabs to
VA-03 / VA-04, turn-taking i barge-in to VA-05. Granice: ADR 0001 §1–§2, §6.

## Rola

`UI ──audio WS──► voice gateway (port 8002) ──tekst tury (SSE)──► bot-core`

Gateway tłumaczy audio na tekst tury i zdania bota na audio. **Nie podejmuje
decyzji biznesowych** (D-04), nie loguje transkryptów ani nie zapisuje audio
(VA-08 to osobne zadanie). Rozmowa ma kanał `voice` (D-73).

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
| UI → GW | text `{"type":"end"}` | UI kończy rozmowę (zamknięcie `1000`) |
| GW → UI | text `{"type":"error","code"}` | `invalid_start`, `unauthenticated`, `conversation_unavailable`, `audio_too_large`, `session_limit`, `empty_utterance` (niekrytyczny), `unknown_message` (niekrytyczny), `bot_core_unavailable` |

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
3. Strumieniuje audio ramkami; do VA-05 koniec wypowiedzi zgłasza przyciskiem
   albo prostym progiem ciszy po stronie UI (Q-50).
4. Odtwarza ramki binarne w kolejności. Stany: łączenie, rozmowa, błąd,
   brak zgody na mikrofon; fokus i etykiety dostępne z klawiatury.

## Ograniczenia znane w szkielecie

- Tura blokuje czytanie ramek: audio wysłane w trakcie odpowiedzi bota trafia
  do bufora następnej wypowiedzi. Barge-in wymaga równoległego czytania (VA-05).
- Brak metryk latencji (VA-07), nagrań (VA-08) i fraz wypełniających po
  stronie gateway (VA-06; `filler` pochodzi z bot-core).
- Brak tokenu serwisowego gateway → bot-core (Q-48).
