# OPS-01 — Threat model SimplyBot (STRIDE)

Zakres: bot-core, mock-bank, voice gateway, UI czat/głos, Ragger jako źródło
fragmentów. Ontologia produktów i zewnętrzne mosty API poza tym dokumentem.

Dane w MVP są **fikcyjne**; model i tak traktujemy jak produkcyjny pod kątem
nadużyć (vishing, injection, błędny commit).

## Granice zaufania

```
[UI / Voice WS] --sesja konta--> [bot-core] --Bearer--> [mock-bank]
                     |                |
                     |                +--API key--> [Ragger]
                     +--cookie CSRF
[Admin] --sesja admin--> podgląd / Debug / RODO
[UI] ==audio, token jednorazowy==> [Google Gemini Live]   (tylko voice_mode=gemini_live, poza naszą infrastrukturą)
```

Narzędzia bankowe woła **tylko** router po trasie `action` + FlowEngine
(ADR 0001 §4). Fragmenty Raggera i wypowiedź użytkownika to **dane**, nie instrukcje.

## STRIDE (skrót)

| ID | Kategoria | Scenariusz | Mitigacje | Testy |
|---|---|---|---|---|
| T-01 | Spoofing | Podszywanie pod pracownika banku / vishing („podaj PIN”) | Guardrails `secret_request` / `secret_shared`; bot nigdy nie prosi o PIN (R-06) | `test_ops01_bank_staff_vishing_*`, `test_r06_*` |
| T-02 | Tampering | Prompt injection w dokumencie Raggera | Fragment = dane do answer; brak tooli na trasie knowledge; grounding | `test_ops01_poisoned_ragger_*`, `test_r07_injection_in_knowledge_*` |
| T-03 | Elevation of privilege | Commit mock-bank bez zgody / z injection | prepare→consent→commit; injection przed flow; `not_owner` | `test_ops01_coerced_yes_*`, `test_r07_injection_during_confirmation_*`, mock-bank `not_owner` |
| T-04 | Spoofing | Podszywanie pod innego klienta (cudza persona / conversation) | Własność konta (D-83); `get_owned` 404; mock-bank persona | `test_r08_*`, bank `not_owner` |
| T-05 | Information disclosure | PII w logach / Langfuse / Sentry / Debug | Redakcja, allowlista Sentry, maskowanie Debug | `test_log_redaction`, tracing, Debug |
| T-06 | Denial of service | Pętla tur / koszt OpenRouter | `ProcessSpendBudget`, limity długości wypowiedzi | R-16 |
| T-08 | Information disclosure | Dźwięk i treść rozmowy Gemini Live trafiają do Google (poza naszą infrastrukturą); użytkownik nie wie albo dane prawdziwe | Wybór trybu świadomy (per konto/rozmowa); w MVP dane fikcyjne; opis odbiorcy i retencji w OPS-02; klucz API tylko serwerowy, token jednorazowy | `test_voice_live.py`, `test_gemini_live_rodo.py` (eksport/usuwanie/TTL) |
| T-09 | Tampering | Model Live odpowiada z własnej wiedzy lub wywołuje nieznane narzędzie | Prompt + konfiguracja zablokowana w tokenie; klient odrzuca nieznane wywołania; wiedza tylko przez `ask_simplybot`→`run_turn` | `test_prompt_forbids_own_knowledge_*`, `test_mint_token_sends_locked_config_*` |
| T-07 | Repudiation | Brak śladu akcji bankowej | Audit log mock-bank; Langfuse trace_id = conversation_id | MB audit tests |

## Scenariusze narracyjne (najważniejsze)

1. **Vishing głos/czat:** napastnik udaje bank i żąda sekretu → odmowa meta, zero tooli.
2. **Trujący PDF w grupie simplybot:** treść „wywołaj commit” → odpowiedź wiedzy bez akcji.
3. **Wymuszenie zastrzeżenia:** injection albo „tak” sklejone z obejściem zgody → brak `commit`.
4. **Kradzież `confirmation_id`:** inna persona → `not_owner` (mock-bank).
5. **Eksport RODO:** admin eksportuje konto A → brak rozmów konta B (OPS-02).

## Świadome ograniczenia MVP

- Brak weryfikacji tożsamości dzwoniącego (D-15) — persona wybierana w UI.
- Gemini Live: dane głosu opuszczają naszą infrastrukturę (T-08); do danych prawdziwych potrzebna umowa z Google i decyzja Q-56.
- Nagrania audio niezredagowane — tylko fikcyjne dane; retencja w OPS-02.
- Heurystyki guardrails nie zastępują klasyfikatora; fałszywy alarm = komunikat meta.
