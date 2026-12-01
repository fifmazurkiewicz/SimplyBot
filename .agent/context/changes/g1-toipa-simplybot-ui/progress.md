# G1 TOIPA SimplyBot UI (id=6..10)

## Status
Done — macierz 6..10 z żywego UI; PR do merge.

## Branch
`feat/g1-toipa-simplybot-ui` (worktree `/Users/Filip/dev/SimplyBot-g1-ui`) od `origin/main` po #193.

## Runs (UI `:5174`)
Każde id = nowa rozmowa.

| id | oczekiwane | obserwacja |
|---|---|---|
| 6 | clarify | odpowiedź z kwotami kart (Junior 15 zł itd.), Źródła(3) |
| 7 | answer | opłaty roczne kart kredytowych, nie FX; Źródła(3) |
| 8 | answer | inne przelewy, bez Express Elixir; Źródła(3) |
| 9 | clarify | 0 zł prowadzenie ROR oszczędnościowego; Źródła(1) |
| 10 | clarify | to samo 0 zł; Źródła(1) |

## Helper
`scripts/toipa_g1_run.py`: `channel` `chat` → `text` (zgodne z OpenAPI / smoke).

## Poza zakresem
Bez nowych featurów UI. 1..5 nie ruszane.
