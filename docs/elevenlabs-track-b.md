# Track B — ElevenLabs Agents: notatki z nauki platformy (EB-01)

Stan: 2026-12-01 (H0 2026-12-06: bez zmian kodowych). **EB to praca właściciela w
panelu ElevenLabs** — w repo nie ma aktywnych zadań kodowych Track B; statusy EB
nie blokują Track A / faz H. EB-01 pozostaje **In progress** do potwierdzeń w
panelu (polski, TTS, LLM, region). Źródło notatek: oficjalna dokumentacja
ElevenLabs (`elevenlabs.io/docs/eleven-agents/…`; produkt bywa nazywany
„ElevenAgents”, stary adres `agents-platform` przekierowuje). Notatki powstały
**bez konta, klucza i płatnych wywołań**: opisują, co mówi dokumentacja, nie to,
co sprawdziliśmy w panelu. Pozycje **[niepotwierdzone]** — weryfikacja ręczna
przed EB-02. Decyzje: D-23, D-25, D-43 (`docs/vision.md`).

## 1. Różnice: Track A vs Track B

| | Track A (SimplyBot) | Track B (ElevenLabs Agents) |
|---|---|---|
| Pętla rozmowy | nasza: voice gateway → bot-core (klasyfikator, router, guardrails) → Ragger | platforma: ASR → LLM → TTS + własny model turn-taking |
| ElevenLabs używamy do | tylko streaming STT i TTS (`voice/gateway`) | całego agenta (prompt, głos, narzędzia, KB) |
| Wiedza | Ragger (`/v1/search`, grupa `simplybot`) | Knowledge Base w panelu, te same dokumenty wgrywane ręcznie (EB-03, Q-24) |
| Akcje banku | bot-core + mock-bank | code/webhook tools na danych w kodzie (EB-06) — bez naszych serwisów (D-25) |
| Intencje, guardrails | kod + testy | prompt systemowy i workflow (EB-04/05) |
| Kontrola, koszt, lock-in | pełna / nasz LLM / niski | ograniczona / koszt per minuta + LLM / wysoki — to porównuje EVAL-05 |

## 2. Elementy agenta

- **Architektura:** ASR + LLM (hostowany lub własny) + TTS + własny model turn-taking; dostępny jest też tryb realtime zamiast kaskady.
- **System prompt:** do 2 MB łącznie z treścią KB. Poradnik promptowania (`best-practices/prompting-guide`) **[nieprzeczytany]** — przeczytać przed EB-04.
- **First message:** osobna strona nieczytana **[niepotwierdzone]**; przy wielu językach tłumaczona automatycznie, nadpisywalna w `language_presets`.
- **Język:** domyślnie angielski (Flash v2, tylko EN); dodanie języków przełącza na v2.5 Multilingual. Konfiguracja: `conversation_config.agent.language` + `language_presets`; „All” = 31 języków; język stały w trakcie rozmowy. **Polski nie jest wymieniony na przeczytanych stronach — [niepotwierdzone], czy jest wśród 31; to blokada dla EB-02, sprawdzić w panelu jako pierwsze.**
- **LLM hostowany:** modele ElevenLabs, Google, OpenAI, Anthropic (lista zmienia się i ma daty wycofania, np. Gemini 2.5 Flash do 2026-11-30). Ustawienia: temperature, backup LLM (nie wyłączać), reasoning. Modele ElevenLabs działają w infrastrukturze US/enterprise; część niedostępna przy EU data residency (istotne dla RODO). Własny LLM: endpoint + sekrety **[strona nieczytana]**.
- **Głos PL:** voice per język (najlepiej z Voice Library), tempo 0,7–1,2×, słownik wymowy (IPA/CMU; fonemy tylko we Flash v2), tryb expressive (v3 Conversational). Domyślny TTS: Flash v2. **Który model TTS obsługuje polski — [niepotwierdzone]**; sprawdzić w liście modeli agenta.

## 3. Turn-taking

| Ustawienie | Wartość |
|---|---|
| `turn.turn_timeout` (cisza do przejęcia tury) | 1–30 s |
| `turn.turn_eagerness` | `eager` / `normal` / `patient` |
| `turn.soft_timeout_config` (filler przy wolnym LLM) | wyłączony (-1) domyślnie; 0,5–8 s, zalecane 3 s; statyczna fraza lub generowana przez LLM |
| `conversation.max_duration_seconds` | domyślnie 600, zakres 60–7200 |
| Przerywanie (barge-in) | zdarzenie klienta „interruption”; wyłączać dla tekstów prawnych |
| ASR | przykład: `scribe_realtime`, `quality: high`, `pcm_16000`; filtr mowy w tle; pełna lista opcji **[niepotwierdzone]** |

Odpowiedniki w Track A: filler = VA-06, barge-in = VA-05, latencja per etap = VA-07.

## 4. Narzędzia

Rodzaje: client tools (w aplikacji, nie ufać przy sprawdzaniach), webhook tools (serwer wywoływany przez ElevenLabs), **code tools** (sandboxowany JS na ich infrastrukturze — pasuje do EB-06), MCP tools, system tools.
System tools: end call, language detection, agent transfer, transfer to number (Twilio/SIP), skip turn, DTMF, voicemail detection, update state. Przekazanie do konsultanta w demo (EB-07) ma być **symulowane**, bez prawdziwego numeru. Schematy i limity czasu webhooków/client tools **[niepotwierdzone]**.

## 5. Knowledge Base i RAG

- Pliki PDF, DOCX, TXT, MD, HTML, EPUB do 20 MB; także URL i tekst. Tryby: `auto` (RAG, gdy zindeksowane) i `prompt`; pełny kontekst ok. 300 tys. znaków.
- RAG: tryby „every turn” / „on demand” / „prompt only”, ok. +250 ms latencji; indeksowanie przez `compute_rag_index`.
- Limit zindeksowanego rozmiaru na workspace zależy od planu (Free 1 MB … Business 1 GB). **Korpus `simplybot` to 127 PDF-ów — sprawdzić, czy mieści się w planie, zanim EB-03 zacznie wgrywanie (Q-24).**

## 6. Workflows i multi-agent

Graf w polu `workflow`: węzły start, subagent (nadpisuje prompt/LLM/głos/KB/narzędzia), say, dispatch tool, update state, procedure, transfer, end. Krawędzie: bezwarunkowe, warunek LLM, wyrażenie deterministyczne; dozwolone pętle. Pasuje do EB-05 (karty / wiedza / bezpieczeństwo / eskalacja). Limity **[niepotwierdzone]**.

## 7. Agent jako kod (EB-02)

- CLI: `npm i -g @elevenlabs/cli` (lub brew); auth `elevenlabs auth login` lub `ELEVENLABS_API_KEY` w CI.
- Komendy: `agents init | add | push [--dry-run] | pull | list | status | test <id>`, `tools add --type webhook|client`, `agents widget embed <id>`.
- Układ w repo: `agents.json`, `tools.json`, `tests.json`, `agent_configs/`, `tool_configs/`, `test_configs/`.
- SDK: `conversational_ai.agents.create/update` (Python), `@elevenlabs/elevenlabs-js` (TS). Ścieżki REST **[niepotwierdzone]**.

## 8. Widget (EB-08)

`<elevenlabs-convai agent-id="…">` + skrypt `@elevenlabs/convai-widget-embed` z unpkg (przy wdrożeniu przypiąć wersję). Wymaga publicznego agenta bez uwierzytelniania; ograniczać domeny listą Allowlist. Atrybuty override (prompt, first message, voice, language) oraz `signed-url`. Tryby: głos, głos+tekst, czat.

## 9. Testy i ewaluacja (EB-09)

Typy testów: Simulation (symulowany użytkownik, 1–50 tur), Next Reply, Tool Call. Uruchamianie: panel, `elevenlabs agents test <id>`, API `run_tests` z powtórzeniami (pass rate: zielony 100%, bursztyn ≥80%). Kryteria sukcesu i data collection — **[niepotwierdzone]** na tej stronie; nazwa endpointu symulacji rozmowy też. Wyniki trzeba będzie sprowadzić do wspólnych metryk EVAL-03/EVAL-05.

## 10. Koszt

Rozliczenie za minutę rozmowy; koszt LLM zewnętrznych dostawców przechodzi 1:1 (wybrane modele Gemini/Claude +10%); cisza z ograniczoną inferencją liczona po 5% stawki. Stawek **[nie znaleziono]**. Każdy przebieg Track B jest płatny, więc wymaga akceptacji właściciela i limitu (jak `budget.py` w EVAL-02).

## Checklista przed EB-02

- [ ] Konto/klucz ustawia właściciel lokalnie (nie w czacie); zmienna do `.env.example` dopiero w EB-02.
- [ ] Polski: czy jest wśród języków agenta i który model TTS go obsługuje.
- [ ] Wybór hostowanego LLM i region danych (EU?) — decyzja właściciela, wpływ na RODO i koszt.
- [ ] Głos PL z Voice Library (licencja do użycia komercyjnego/demo).
- [ ] Pobrać stronę prompting-guide, custom LLM, client/webhook tools i uzupełnić pozycje **[niepotwierdzone]**.
- [ ] Limit kosztu i akceptacja pierwszego płatnego przebiegu.
- [ ] Układ `voice/elevenlabs/` (pliki z §7), `push --dry-run` jako pierwszy krok; sekrety nigdy w repo.
- [ ] Czy korpus mieści się w limicie KB planu (EB-03).
- [ ] Plan porównania A vs B na tych samych scenariuszach SC-01…SC-06 (EVAL-05).
