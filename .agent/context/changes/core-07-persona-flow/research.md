# Research — core-07-persona-flow

**Graft:** niedostępny w tej sesji (ograniczenie środowiska); fakty z `rg` i docs.

## Fakty z repozytorium

| Fakt | Źródło |
|---|---|
| CORE-07 Planned: persona → narzędzia mock-banku, maskowanie, nigdy PIN/hasło/CVV | `docs/roadmap.md` |
| D-05 / D-66 / D-71: brak PIN/hasła/CVV; seed person; LLM widzi tylko zamaskowane wyniki narzędzi, nie profil persony | `docs/vision.md` |
| Nagłówki bot-core→mock-bank: `X-Conversation-Id`, `X-Persona-Id`, `Bearer` | ADR 0001 §4 |
| Maskowanie: mock-bank zwraca zamaskowane; bot-core maskuje ponownie | ADR 0001 §4 |
| Timeout `tool_call` 2 s | ADR 0001 §5 |
| Seed: `pers_lena` (default), `pers_marek`, `pers_anna`, `pers_tomasz`; karty z `last4` | `services/mock-bank/.../seed.yaml` |
| mock-bank wymaga wszystkich trzech nagłówków; `list_cards` po `customer_id` | `dependencies.py`, `tools/list_cards.py` |
| bot-core ma już opcjonalne `persona_id` przy tworzeniu rozmowy, bez domyślnej i bez walidacji | `routers/conversations.py` |
| Wzorzec portu: `KnowledgeClient` Protocol + Fake | `bot_core/knowledge.py` |
| `httpx` jest w group `dev`, nie w runtime bot-core | root `pyproject.toml` |
| `.env.example` ma `BOT_CORE_MOCK_BANK_URL` i `MOCK_BANK_TOKEN` | `.env.example` |
| R-06 (wysoki/wysokie): testy behawioralne odmowy PIN/CVV — podstawy w S1 | `docs/testing-strategy.md` |

## Nieznane / poza zakresem

- Pełna polityka `security_refusal` (CORE-10, S2) — tu tylko maskowanie wyników narzędzi.
- Endpoint listy person w mock-banku — nie istnieje; katalog w bot-core wystarczy dla UI.

## Alternatywy (bez wyboru)

1. Katalog person lokalny w bot-core vs. nowe API mock-banku.
2. `httpx` jako zależność runtime vs. stdlib `urllib`.
3. `FakeBankClient` gdy brak URL vs. twardy wymóg mock-banku przy starcie.
