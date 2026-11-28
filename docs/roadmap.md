# SimplyBot — roadmap (przebudowa na bankowego voicebota)

Kanoniczne źródło planu (agent-toolkit `planning-boards`). Tablica
`docs/roadmap-kanban.html` to widok pochodny: najpierw zmieniaj ten plik, potem
uruchom `python scripts/render_roadmap_kanban.py`.

Cel: ćwiczeniowy bot telefoniczny dla banku (PL), zbudowany dwa razy na wspólnym
rdzeniu: **Track A — ElevenLabs Agents** oraz **Track B — Native** (własny
pipeline głosowy bez ElevenLabs). Wiedzę dostarcza osobny serwis **Ragger**
(`~/dev/Ragger`, własna roadmapa). Wynik: dwa działające boty + raport
porównawczy (latencja, koszt, jakość, kontrola).

Kontekst, wstępna architektura i kluczowe decyzje: `docs/vision.md`. Otwarte
pytania (kolumna Decisions): `docs/open-questions.md`. Tablica z komentarzami i
decyzjami: `python scripts/roadmap_server.py` → http://127.0.0.1:8766/

Statusy: `Planned` · `Ready` · `In progress` · `Blocked` · `Done`.
Ścieżki: `SH` wspólne · `MIG` przebudowa starego SimplyBot · `CORE` mózg bota ·
`RAG` integracja z Ragger · `EL` ElevenLabs · `NAT` native · `EVAL` ewaluacja ·
`OPS` utrzymanie.

## Architektura docelowa (do potwierdzenia w SH-04)

```
          Track A: ElevenLabs Agent                         Track B: Native (Pipecat / LiveKit)
   (STT+LLM+TTS+turn-taking u EL, Twilio/SIP)      Twilio/SIP → VAD → STT → bot-core → TTS
                    │ webhook / server tools                        │ tools
                    └───────────────┬───────────────────────────────┘
                                    ▼
                 SimplyBot bot-core (FastAPI) — intencje, flowy, autoryzacja, polityki
                   │ tool: search_knowledge (tylko gdy trzeba)    │ tool: akcje bankowe
                   ▼                                              ▼
           Ragger (osobne repo) — agentic                  mock-core-banking
           hybrid search na Qdrant                         fikcyjni klienci, karty, OTP
```

Zasady: bot i RAG to osobne serwisy z jawnym kontraktem HTTP. Intencje
transakcyjne idą deterministycznym flowem, Ragger tylko dla intencji wiedzowych
(`docs/intents.md`).

## Kamienie milowe

| ID | Kamień milowy | Status | Zależności |
|---|---|---|---|
| M0 | Fundament: agent-toolkit, uv, CI, compose | In progress | — |
| M1 | Przebudowa starego SimplyBot (sprzątanie, nowy podział) | Planned | M0 |
| M2 | bot-core: intencje, flowy, narzędzia (tryb tekstowy) | Planned | M1, Ragger R-M2 (kontrakt) |
| M3 | Track A — ElevenLabs Agents na telefonie | Planned | M2 |
| M4 | Track B — Native voice pipeline na telefonie | Planned | M2 |
| M5 | Ewaluacja i raport EL vs Native | Planned | M3, M4 |
| M6 | Hardening i utrzymanie | Planned | M2 |

## Zadania

### SH — wspólne / M0

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| SH-01 | agent-toolkit `init/install/setup/check` (profil backend) na branchu `rebuild/bank-voicebot` | Done | 2026-11-28; `check: clean` |
| SH-02 | Zbudować indeks Graft (`npx -y @nanonets/graft build`) | Blocked | Wymaga uruchomienia przez właściciela |
| SH-03 | `problem-framing` + `idea-validation`: cel ćwiczenia, zakres, kryteria sukcesu | Ready | — |
| SH-04 | ADR: granica bot/Ragger, układ serwisów, wybór frameworka native | Ready | SH-03 |
| SH-05 | GitHub Actions: Gitleaks + ruff/mypy/pytest (wymóg toolkitu) | Planned | MIG-01 |
| SH-06 | `docker-compose`: bot-core, mock-bank, Ragger (z obrazu/ścieżki) | Planned | MIG-02 |
| SH-07 | `docs/testing-strategy.md` (`test-strategy`): ryzyka, abuse cases autoryzacji | Planned | SH-04 |
| SH-08 | Diagram Archify `docs/architecture/overview.*` (cały system) | Done | 2026-11-28, wersja wstępna |
| SH-09 | Sentry SDK w punktach wejścia + test braku PII w eventach | Planned | MIG-02 |
| SH-10 | Sekrety: `.env.example`, osobne klucze EL/STT/LLM, nic w repo | Planned | MIG-01 |

### MIG — przebudowa starego SimplyBot / M1

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| MIG-01 | Poetry + rozjechany `requirements.txt` → uv, Python 3.12, src layout | Ready | — |
| MIG-02 | Rozbić `main.py` (548 linii): routery, serwisy, konfiguracja pydantic-settings | Planned | MIG-01 |
| MIG-03 | Usunąć z bota upload dokumentów, Qdrant i embeddingi — przejmuje to Ragger | Planned | Ragger R-M2 |
| MIG-04 | Usunąć stare ElevenLabs SDK 0.2 (`generate`) i zapis mp3 na dysk; głos tylko w trackach A/B | Planned | MIG-02 |
| MIG-05 | Zastąpić langchain 0.0.x / crewai bezpośrednim SDK LLM z tool calling | Planned | MIG-02 |
| MIG-06 | Streamlit → prosty czat tekstowy do testów (albo CLI z CORE-11) | Planned | CORE-11 |
| MIG-07 | Zamienić skrypty `tests/` na prawdziwe testy pytest (behavioral-tests) | Planned | SH-07 |
| MIG-08 | Zaktualizować README i mkdocs pod nowy cel | Planned | SH-04 |

### CORE — mózg bota / M2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| CORE-01 | Katalog intencji + przykłady PL (`docs/intents.md`) — potwierdzić zakres MVP | Ready | — |
| CORE-02 | Klasyfikator intencji: structured output + próg pewności + dopytanie; zbiór testowy i macierz pomyłek | Planned | CORE-01 |
| CORE-03 | Router: intencja → flow deterministyczny albo tool `search_knowledge` | Planned | CORE-02 |
| CORE-04 | Maszyna stanów rozmowy + slot filling (np. zastrzeżenie karty) | Planned | CORE-03 |
| CORE-05 | Autoryzacja dzwoniącego (mock): identyfikator + OTP; nigdy hasło/PIN | Planned | MB-01 |
| CORE-06 | Polityka „RAG tylko gdy trzeba” (rozwinięcie `summarize_conversation`): tool calling + reguły + log decyzji | Planned | CORE-03, RAG-01 |
| CORE-07 | Odpowiedzi pod głos: krótkie, bez markdown, kwoty/IBAN do odczytu | Planned | CORE-03 |
| CORE-08 | Eskalacja do konsultanta: fraud, złość, 2× niezrozumienie; podsumowanie dla człowieka | Planned | CORE-03 |
| CORE-09 | Guardrails: prompt injection, out-of-scope, brak porad inwestycyjnych, redakcja PII | Planned | CORE-03 |
| CORE-10 | Endpoint OpenAI-compatible `/v1/chat/completions` (custom LLM dla EL i native) | Planned | CORE-03 |
| CORE-11 | Tekstowy symulator rozmów (CLI) | Planned | CORE-03 |
| MB-01 | mock-core-banking: klienci, konta, karty, transakcje, OTP, akcje | Planned | MIG-02 |

### RAG — integracja z Ragger / M2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| RAG-00 | Zebrać wcześniejsze podejście do RAG (inny komputer) → przekazać do Ragger | Blocked | Czeka na właściciela |
| RAG-01 | Klient Ragger w bot-core (`/search` szybka ścieżka) z timeoutem i fallbackiem „nie wiem” | Planned | Ragger R-M2 |
| RAG-02 | Mapowanie intencji → filtry metadanych Ragger (produkt, segment, typ dokumentu) | Planned | RAG-01 |
| RAG-03 | Test kontraktowy bot ↔ Ragger (OpenAPI) w CI | Planned | RAG-01, SH-05 |

### EL — Track A: ElevenLabs / M3

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| EL-01 | Nauka platformy: Agents, system prompt, głos PL, turn-taking, tryby LLM | Ready | — |
| EL-02 | Agent jako kod: konfiguracja agenta w repo (API/CLI) | Planned | EL-01 |
| EL-03 | Wariant A1: wbudowany Knowledge Base EL z tym samym korpusem (punkt odniesienia) | Planned | Ragger R-01 |
| EL-04 | Wariant A2: webhook tool `search_knowledge` → Ragger (tunel, auth nagłówkiem) | Planned | RAG-01 |
| EL-05 | Tools akcji: `verify_caller`, `block_card`, `card_status` → bot-core/mock-bank | Planned | CORE-05, MB-01 |
| EL-06 | Workflows / subagenci per grupa intencji | Planned | EL-05 |
| EL-07 | Wariant A3: custom LLM → bot-core `/v1/chat/completions` (EL tylko jako głos) | Planned | CORE-10 |
| EL-08 | Numer telefonu: Twilio/SIP → agent EL; test z komórki | Planned | EL-04 |
| EL-09 | Transfer do konsultanta + dynamiczne zmienne | Planned | EL-08 |
| EL-10 | Ewaluacja w EL: kryteria, data collection, symulacje rozmów | Planned | EL-06 |
| EL-11 | Webhook post-call → transkrypt i metryki do wspólnej ewaluacji (redakcja PII) | Planned | EL-08 |

### NAT — Track B: Native / M4

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| NAT-01 | Spike: Pipecat vs LiveKit Agents (telefonia, PL, barge-in) → ADR | Ready | — |
| NAT-02 | STT PL streaming: Deepgram / Soniox / Azure / Whisper — WER i latencja | Planned | NAT-01 |
| NAT-03 | TTS PL bez ElevenLabs: Azure / Google / Cartesia / OpenAI — naturalność, first-byte | Planned | NAT-01 |
| NAT-04 | Pipeline: VAD (Silero) + koniec tury + barge-in + bot-core jako LLM | Planned | NAT-02, NAT-03, CORE-03 |
| NAT-05 | Telefonia: Twilio Media Streams lub SIP; numer testowy | Planned | NAT-04 |
| NAT-06 | DTMF dla danych wrażliwych (numer klienta, OTP) | Planned | NAT-05, CORE-05 |
| NAT-07 | Frazy wypełniające przy wolnych toolach | Planned | NAT-04 |
| NAT-08 | Budżet latencji < 1 s, pomiar per etap (STT, TTFT, RAG, TTS) | Planned | NAT-05 |
| NAT-09 | Transfer do konsultanta (SIP REFER / Twilio Dial) | Planned | NAT-05 |
| NAT-10 | Nagrywanie/transkrypcje + komunikat o nagrywaniu | Planned | NAT-05 |

### EVAL — ewaluacja i porównanie / M5

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| EVAL-01 | Scenariusze rozmów (persony: zgubiona karta, logowanie, opłaty…) | Planned | CORE-01 |
| EVAL-02 | Symulowany rozmówca (LLM) na obu trackach — te same scenariusze | Planned | EVAL-01, M3, M4 |
| EVAL-03 | Metryki: task success, trafność intencji, zbędne/brakujące wywołania RAG, latencja, koszt/min | Planned | EVAL-02 |
| EVAL-04 | Raport EL vs Native | Planned | EVAL-03 |
| EVAL-05 | (P1) Eksperyment: Basal lokalnie (basal-serve, MLX) vs Jev przez OpenRouter — trafność, latencja i obciążenie Maca | Planned | D-31 |

### OPS — hardening i utrzymanie / M6

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| OPS-01 | Tracing LLM/tooli z korelacją ID rozmowy (Langfuse / OpenTelemetry) | Planned | CORE-03 |
| OPS-02 | Threat model: vishing, podszywanie, social engineering | Planned | CORE-05 |
| OPS-03 | Retencja i RODO transkryptów | Planned | OPS-01 |
| OPS-04 | Cykl utrzymania: `agent-toolkit update/check`, `implementation-review`, archiwizacja zmian | Planned | SH-01 |

## Komentarze

Najprościej: `python scripts/roadmap_server.py` i przycisk „+ komentarz” na karcie. Ręcznie: dopisuj komentarze do zadań poniżej, jeden na linię, w formacie
`- **ID-ZADANIA** (data, autor): treść`. Tablica pokaże je na karcie zadania.

- **SH-03** (2026-11-28, Claude): przykładowy komentarz — format działa, można usunąć.
