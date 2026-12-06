# ADR 0002 — Track B: dwa dostawcy głosu (Gemini Live + ElevenLabs Agents)

- **Status:** Propozycja architektury (wymóg właściciela D-97; otwarte Q-51…Q-55)
- **Data:** 2026-12-06
- **Zadanie:** S5 / `docs/track-b-dual-provider` · kontekst: `.agent/context/changes/track-b-dual-provider/`
- **Opiera się na:** `docs/vision.md` D-08, D-14, D-22, D-23 (część Track A), D-24,
  D-43, D-61, D-65, D-72, D-83, D-93, D-97; ADR 0001 §4 (prepare/commit, zgoda);
  `docs/elevenlabs-track-b.md` (EB-01)
- **Sprawdzenie dokumentacji dostawców:** 2026-12-06 (linki w §7; bez zgadywania
  z pamięci)

## Kontekst

Dotychczas Track B miał być „całość w ElevenLabs Agents, bez naszych serwisów”
(D-23/D-25). Właściciel (2026-12-06) wymaga, by **Track B działał na dwóch
dostawcach z przełączaniem**: Gemini Live (Google Live API) oraz ElevenLabs
Agents. To oznacza kod w SimplyBocie (przełącznik, mint tokenów, integracja
Gemini Live, wspólny most narzędzi), a nie wyłącznie panel EL.

Track A (własny stos + STT/TTS ElevenLabs) pozostaje bez zmian (D-23 w części A,
D-24).

## Decyzja (rekomendacje ADR; otwarte → Q-xx)

### 1. Przełącznik dostawcy — gdzie żyje

| Wariant | Opis | Zalety | Wady |
|---|---|---|---|
| A. Per rozmowa (UI przed „Zadzwoń”) | Select: Gemini Live / ElevenLabs | Najłatwiejsze porównanie A/B/B′ w jednej sesji | Łatwo pomylić w ewaluacji bez oznaczenia kanału |
| B. Ustawienia konta (domyślny) | Jak F3 `voice_settings` | Stabilny wybór na konto | Trudniej szybko przełączać w demo |
| C. Tylko konfiguracja serwera / env | `TRACK_B_PROVIDER=…` | Zero UI | Nie da się porównać bez redeploy |

**Rekomendacja:** **A + B** — domyślny dostawca w ustawieniach konta, nadpisanie
przed rozmową w UI Track B; w magazynie rozmów i Langfuse zapis `provider`
(`gemini_live` | `elevenlabs_agents`). Rozstrzygnięcie granulacji: **Q-51**.

### 2. Połączenie przeglądarki z dostawcą

| Wariant | Opis | Zalety | Wady |
|---|---|---|---|
| A. Bezpośrednio + token efemeryczny | Backend mintuje krótkożyjący token; audio idzie UI ↔ dostawca | Niższa latencja; Google i EL to zalecają dla klienta | Tool calls muszą wracać do naszego API z przeglądarki lub webhookiem |
| B. Nasz gateway (proxy audio) | Cały strumień przez SimplyBot | Pełna kontrola nagrań / redakcji w torze | Wyższa latencja, koszt utrzymania, drugi „voice gateway” |

**Rekomendacja:** **A** dla obu dostawców.

- **Gemini Live:** backend `POST` auth token → klient łączy się WSS do
  `BidiGenerateContentConstrained` z `access_token` (ephemeral; tylko Live API).
- **ElevenLabs Agents:** backend wydaje conversation token (WebRTC) lub signed
  URL (WS); klient SDK / widget — **bez** `xi-api-key` w przeglądarce.

**Sekrety (tylko serwer, nigdy w UI):**

| Zmienna | Rola | Decyzja |
|---|---|---|
| `GEMINI_API_KEY` | Mint tokenu efemerycznego Gemini Live (Track B) | Nowa; właściciel ustawia lokalnie (`.env.example`) |
| `VOICE_GATEWAY_ELEVENLABS_API_KEY` | Track A STT/TTS **oraz** mint conversation/signed tokenu ElevenLabs Agents (Track B) | **Ten sam klucz** — reużycie istniejącej zmiennej; bez drugiej nazwy `ELEVENLABS_API_KEY` w runtime SimplyBota |

Uzasadnienie reużycia: jeden workspace/konto ElevenLabs właściciela obsługuje i
gateway (STT/TTS), i Agents; osobny sekret dublowałby rotację i `.env` bez
zysku bezpieczeństwa. Endpoint mint Track B (TB-02) czyta
`VOICE_GATEWAY_ELEVENLABS_API_KEY`. CLI ElevenLabs (`EB-02`) może wymagać
`ELEVENLABS_API_KEY` w shellu jako konwencja ich CLI — to **ta sama wartość**
wyeksportowana ad hoc, nie osobny wpis w produkcyjnym `.env` aplikacji.

Nagrania: tam gdzie dostawca nie oddaje PCM do nas — zbierać transkrypt +
metadane; pełne audio tylko gdy API na to pozwala (doprecyzowanie przy GL-*).

### 3. Wiedza (Ragger vs KB dostawcy)

| Wariant | Opis |
|---|---|
| A. Ragger przez tool / function calling | Jeden korpus `simplybot`; cytowania jak w Track A |
| B. Knowledge Base dostawcy | EL: KB/RAG w panelu (D-41); Gemini: brak natywnego KB EL — tylko tools / grounding |
| C. Hybryda | EL: KB na „czysty” wariant; Gemini: zawsze Ragger; opcja webhook Ragger też w EL |

**Rekomendacja:** **C z domyślnym Raggerem w path porównawczym** — spójność z
Track A i D-62; osobny przebieg „czyste ElevenLabs KB” opcjonalnie dla lock-in.
Szczegóły: **Q-53**.

### 4. Akcje bankowe (mock-bank)

Obowiązuje ADR 0001 §4 i D-93: odczyty i `prepare` jako narzędzia; `commit`
tylko po klasyfikacji **zgody rozmówcy** w maszynie stanów / po stronie mostu
narzędzi; nigdy `commit` jako „LLM sam potwierdził”.

| Dostawca | Mechanizm zaufany | Nie używać do mutacji |
|---|---|---|
| Gemini Live | Function calling → nasz backend (sesja konta) → mock-bank | Wynik „zaufany” z samego klienta bez weryfikacji sesji |
| ElevenLabs | **Webhook tools** (serwer EL → nasz endpoint z sekretem) | Client tools w przeglądarce do prepare/commit (EL: nie ufać wynikom z urządzenia) |

Code tools EL (sandbox JS) mogą zostać w EB-06 jako **symulacja bez mock-banku**
dla wariantu „poza naszymi serwisami”; wariant z mock-bankiem wymaga webhooków
→ **częściowe odejście od D-25**.

### 5. PII, logowanie, obserwowalność

Bez zmian względem D-83 / D-22:

- Transkrypt do Langfuse i magazynu rozmów **po redakcji PII**.
- Sentry: tylko metadane techniczne (allowlista).
- Nagrania audio: polityka D-65/D-72 (fikcyjne dane); OPS-02 bez zmian.
- Każda rozmowa Track B: `track=B`, `provider`, `conversation_id`, bez sekretów.

### 6. Koszt

Szacunki z cenników oficjalnych (2026-12-06) — do limitu budżetu właściciela
(**Q-54**):

| Dostawca | Co liczymy | Orientacja |
|---|---|---|
| ElevenLabs Agents | Minuta połączenia + LLM osobno | Dodatkowe minuty **$0.08**/min; cisza >10 s −95%; burst **$0.16**/min; tekst **$0.01**/msg ([pricing/agents](https://elevenlabs.io/pricing/agents)) |
| Gemini Live | Tokeny audio/tekst (paid) | np. `gemini-2.5-flash-native-audio-preview-12-2025`: audio in **$3**/1M, audio out **$12**/1M; nowsze `gemini-4-live` / `gemini-3.8-live`: ok. **$0.005**/min in, **$0.018**/min out audio ([pricing](https://ai.google.dev/gemini-api/docs/pricing)) |

Każdy płatny przebieg wymaga limitu (jak `budget.py` w EVAL-02) i akceptacji
właściciela.

### 7. Dowody z dokumentacji (sprawdzone 2026-12-06)

#### Gemini Live (Google)

| Temat | Fakt z docs | Źródło |
|---|---|---|
| Protokół | Stateful WSS; audio PCM 16 kHz in / 24 kHz out | [Live overview](https://ai.google.dev/gemini-api/docs/live) |
| Modele (przykłady w docs/cenniku) | `gemini-4-live`, `gemini-3.8-live`, `gemini-3.1-flash-live-preview`, `gemini-2.5-flash-native-audio-preview-12-2025` | [live-guide](https://ai.google.dev/gemini-api/docs/live-guide), [pricing](https://ai.google.dev/gemini-api/docs/pricing) |
| Polski | `pl` na liście języków Live (99 języków) | [live-guide §Supported languages](https://ai.google.dev/gemini-api/docs/live-guide#supported-languages) |
| Function calling | Tool call / tool response w sesji Live; asymchron / blocking zależnie od modelu | [live-guide](https://ai.google.dev/gemini-api/docs/live-guide), [WS API](https://aistudio.google.com/api-reference/live) |
| Tokeny efemeryczne | Backend tworzy token (`uses`, `expire_time` ~30 min, `new_session_expire_time` ~1 min); klient → `BidiGenerateContentConstrained`; tylko Live API | [ephemeral tokens](https://ai.google.dev/gemini-api/docs/live-api/ephemeral-tokens) |
| Limit sesji | Audio-only ~15 min bez technik przedłużenia; okno 128k (native audio); `sessionResumption` / kompresja kontekstu | [live-guide §Session duration](https://ai.google.dev/gemini-api/docs/live-guide) |
| Cennik | Patrz §6; strona pricing aktualizowana (w footerze docs: 2026-10-30 UTC przy sprawdzeniu) | [pricing](https://ai.google.dev/gemini-api/docs/pricing) |

**Wybór modelu startowego:** otwarte **Q-52** (rekomendacja ADR: najpierw
`gemini-2.5-flash-native-audio-preview-12-2025` albo aktualny GA `gemini-4-live`
po smoke PL — decyzja właściciela).

#### ElevenLabs Agents (web)

| Temat | Fakt z docs | Źródło |
|---|---|---|
| Web SDK | JS/React; prywatny agent: conversation token (WebRTC) lub signed URL; klucz API tylko na serwerze | [JS SDK](https://elevenlabs.io/docs/eleven-agents/libraries/java-script) |
| Tools | Client tools (UI) vs webhook (zaufane mutacje); code tools w sandboxie | [Client tools](https://elevenlabs.io/docs/eleven-agents/customization/tools/client-tools) |
| Knowledge Base | Pliki do 20 MB; RAG ~+250 ms; limity indeksu wg planu (Free 1 MB … Business 1 GB) | [KB](https://elevenlabs.io/docs/eleven-agents/customization/knowledge-base), [RAG](https://elevenlabs.io/docs/eleven-agents/customization/knowledge-base/rag) |
| Sesja | `conversation.max_duration_seconds` domyślnie 600 (60–7200) — EB-01 | `docs/elevenlabs-track-b.md` |
| Polski | W notatkach EB-01: **[niepotwierdzone]** w panelu; wymaga EB-01 Done | `docs/elevenlabs-track-b.md` |
| Cennik | $0.08 / min ponad quota; LLM osobno; Free 15 min | [How much does ElevenAgents cost?](https://elevenlabs.io/docs/help-center/product/eleven-agents/how-much-does-eleven-agents-cost), [pricing/agents](https://elevenlabs.io/pricing/agents) |

## Diagram

Źródło Archify: `docs/architecture/track-b.architecture.json` →
`docs/architecture/track-b.html` (dwa dostawcy + przełącznik + most narzędzi).

## Konsekwencje

- S5 obejmuje zadania kodowe: wspólny przełącznik (`TB-01`), Gemini Live (`GL-*`),
  rozszerzenie EB-08 (token serwerowy, nie tylko publiczny widget).
- EB-* w panelu zostają; nota „poza kodem” przestaje być absolutna.
- D-23/D-25 częściowo zastąpione przez D-97 (tylko Track B).
- EVAL-05 / S6: czy raport obejmuje oba warianty B — **Q-55**.

## Otwarte (pytania do właściciela)

Q-51 granulacja przełącznika · Q-52 model Gemini Live · Q-53 źródło wiedzy ·
Q-54 budżet kosztów · Q-55 zakres porównania S6.
