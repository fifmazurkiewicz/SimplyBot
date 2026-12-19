# OPS-02 — Retencja i RODO (transkrypty, Debug, głos, logi)

Polityka przechowywania danych rozmów SimplyBot oraz prawa dostępu/usunięcia
dla admina. Decyzja produktowa: **D-108** (prowizoryczna); potwierdzenie okresów
u właściciela: **Q-56** (wcześniej D-72 = bez retencji).

## Co faktycznie zapisujemy (minimalizacja)

| Dane | Gdzie | Po co | Uwagi |
|---|---|---|---|
| Transkrypt (user/bot) | `ConversationStore` (RAM procesu) | Dashboard, eskalacja, ewaluacja | Tekst tur; PII redagowane przy Langfuse (D-83) |
| Tury admin + cytaty / odpowiedź Raggera | to samo | CORE-12 podgląd | Bez sekretów API |
| Ślad Debug (#212 / D-105) | `StoredTurn.debug_trace` | Zakładka Debug | Sekrety maskowane; ta sama retencja co rozmowa |
| Nagranie audio (PCM/wav) | `Conversation.recording` | Odsłuch VA-08 | Niezredagowane — tylko dane fikcyjne w MVP |
| Transkrypt Gemini Live (`live_speech`) | to samo | Tury z mowy użytkownika i modelu (`POST /v1/live/{id}/transcript`) | Tury z narzędzia `ask_simplybot` mają ślad Debug; transkrypt mowy nie. Brak nagrania audio po stronie bot-core |
| Eskalacje | `EscalationStore` | Kolejka konsultanta | Kopia krótkiego transcriptu |
| Stan flow | `FlowStateStore` | prepare/commit | Własny TTL ~30 min |
| Konta / sesje | SQLite | Auth | Osobne timeouty sesji |
| Logi aplikacji | stdout | Ops | Redakcja (`logging_redaction`); brak magazynu PII |
| Langfuse | zewnętrzny | Trace | Retencja po stronie konta Langfuse; u nas tylko zredagowane |

**Nie zapisujemy:** PIN, CVV, haseł w jasnym tekście do trwałego magazynu; pełnych
sekretów API; treści cookie; surowego audio poza nagraniem rozmowy VA-08.

## Tryb Gemini Live: drugi odbiorca danych (Google)

Przy `voice_mode=gemini_live` przeglądarka łączy się **bezpośrednio z Google Gemini Live**
(token efemeryczny, `docs/voice-gateway.md`). Konsekwencje dla RODO:

| Temat | Stan |
|---|---|
| Co trafia do Google | Dźwięk z mikrofonu (PCM 16 kHz), głos modelu, prompt i wyniki narzędzia `ask_simplybot` (fragmenty z dokumentów banku, odpowiedź bota). Nie idzie tą drogą klucz API ani sesja konta |
| Rola Google | Podmiot przetwarzający / odbiorca poza naszą infrastrukturą; retencja i trening po stronie Google wg warunków używanego planu API (**do potwierdzenia przez właściciela, Q-56**) |
| Co zapisujemy u siebie | Tylko transkrypt (`live_speech` + tury narzędzia). Nagranie audio nie powstaje (brak bramki), więc nie ma TTL 30 dni; transkrypt ma TTL 90 dni jak reszta |
| Czego nie usuniemy | Danych już przetworzonych u Google: usunięcie rozmowy w SimplyBot kasuje tylko naszą kopię |
| Informowanie użytkownika | Wybór „Gemini Live” w Ustawienia → Głos jest świadomy; UI powinno wprost mówić, że dźwięk trafia do Google (UI mówi to w Ustawienia → Głos i przy łączeniu) |
| Dane w MVP | Wyłącznie fikcyjne; przed danymi prawdziwymi wymagane: umowa/DPA z Google, decyzja o regionie i retencji, zgoda lub inna podstawa prawna |

Eksport (`GET /v1/admin/accounts/{id}/data-export`) pokazuje `voice_mode` rozmowy, więc
widać, które rozmowy szły przez Google. Usunięcie, purge TTL i eksport rozmów Live działają jak
dla innych rozmów (testy: `test_gemini_live_rodo.py`).

## Okresy retencji (propozycja D-108)

| Klasa | Domyślnie | Env |
|---|---|---|
| Transkrypt, Debug, eskalacje | **90 dni** | `BOT_CORE_RETENTION_TRANSCRIPT_DAYS` |
| Nagrania audio | **30 dni** | `BOT_CORE_RETENTION_RECORDING_DAYS` |
| Logi procesu | życie procesu | — |
| Langfuse | wg konta LF | — |

`0` = wyłącza TTL (zostaje tylko limit FIFO ~1000 rozmów). Po odpowiedzi na Q-56
okresy można zmienić bez zmiany kodu.

## Automatyczne usuwanie

- Lazy: przy `GET/POST` admin rozmów, create rozmowy oraz `POST /v1/admin/retention/purge`.
- Po TTL transkryptu: rozmowa znika (wraz z Debug i nagraniem).
- Po TTL nagrania (wcześniej): zerowane jest tylko `recording`; transkrypt zostaje.
- Eskalacje wygasają z tym samym TTL co transkrypt; osierocone po usunięciu rozmowy też.

## Eksport i usunięcie na żądanie (admin)

| Operacja | Endpoint |
|---|---|
| Eksport rozmów konta | `GET /v1/admin/accounts/{account_id}/data-export` |
| Usunięcie jednej rozmowy | `DELETE /v1/admin/conversations/{conversation_id}` |
| Usunięcie wszystkich rozmów konta | `DELETE /v1/admin/accounts/{account_id}/conversations` |
| Jawny purge | `POST /v1/admin/retention/purge` |

Eksport zawiera wyłącznie rozmowy `owner_account_id` wskazanego konta (oraz
eskalacje tych rozmów). Usunięcie kasuje nagranie, Debug, eskalację i stan flow
(kaskada).

## Relacja do wcześniejszych decyzji

- **D-65 / D-72 / Q-39:** wcześniej „bez retencji”. OPS-02 wprowadza TTL z możliwością
  `0` (stary model) albo 90/30 (rekomendacja historyczna z Q-39).
- **D-83 / D-105:** PII i Debug bez zmian jakościowych; retencja wspólna z rozmową.
