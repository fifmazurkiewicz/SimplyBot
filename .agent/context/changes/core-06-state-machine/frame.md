# Frame — core-06-state-machine (CORE-06)

## Observed problem

Bot-core ma personę i klienta mock-banku (CORE-07), a mock-bank ma
`list_cards` / `block_card` prepare-commit (MB-01), ale brakuje maszyny
stanów, która prowadzi dialog akcyjny jako dane i jest **jedynym**
wywołującym `commit` po jawnej zgodzie w kolejnej turze (ADR 0001 §4, D-12).

## Affected

- Użytkownik czatu (S1): zastrzeżenie karty bez samopotwierdzenia przez LLM.
- bot-core `flows/` (nowy); minimalny styk z `turns.py`.
- Router CORE-05 (równolegle, poza zakresem) — konsumuje `start_flow`.

## Constraints

- Worktree `.worktrees/cursor`, branch `feat/s1-persona-flow`.
- Nie edytować `classifier.py` ani routera; w `turns.py` tylko minimalny hook.
- `confirmation_id` w stanie flow, nigdy w prompcie LLM.
- Podwójna kontrola właściciela: mock-bank + bot-core na wyniku `list_*`.
- Graft niedostępny (Permission denied) → `rg` + docs.

## Success criteria

1. `start_flow(intent, conversation)` uruchamia flow `block_card` dla
   `card_lost_stolen`.
2. Ścieżka: list_cards → wybór karty → prepare → potwierdzenie → commit.
3. Odmowa, TTL/`confirmation_expired`, `not_owner`, `invalid_state`,
   idempotencja commit obsługiwane komunikatem użytkownika.
4. Testy behawioralne całego flow z mock-bankiem ASGI (R-04, R-10 podstawy).

## Assumptions

- Wybór karty: jedna aktywna → auto; wiele → dopytanie po last4 / typie.
- Zgoda/odmowa: deterministyczny matcher PL (tak/nie…), bez LLM w S1.
- Router CORE-05 podłączy start; tu tylko API + kontynuacja aktywnego flow.
