# progress — h1-toipa-parity

## Status

In progress. Smoke live (own bot-core :8090, Ragger lokalny): id 1, 2, 7, 8 = cytat właściwej pozycji; id 3 = dopytanie (taryfa różni się per produkt) — wymaga decyzji właściciela (H3/H4). Nie Done.

## Diagnoza (dowody z `/v1/search`)

- id 1: dokument Konta za Zero na 4. miejscu Raggera; bot dostawał top-3 i filtr produktu nie miał na czym działać. Zapytanie z „TOiP tabela 1 … prowadzenie rachunku” nie zwracało go wcale.
- id 2: „karta debetowa” + „Konto za Zero” = dwa produkty → produkt sesji nie ustawiony.
- id 3: wiersz ATM za granicą jest jeden (EOG i poza); zapytanie „poza EOG” trafiało w inne tabele.
- id 7: zapytanie „Opłata za kartę …” zagłuszało przewalutowanie.
- id 8: kanał („serwis internetowy”) nie trafiał do zapytania; Inteligo wypierało ROR.

## Zmiany

- `llm_classifier`: fee_detail `abroad`, `online`; ogólnik „kartę” znika przy konkretnej czynności; brzmienie „prowadzenie konta - opłata miesięczna” przy znanym produkcie.
- `products`: `detect` — ogólna karta debetowa nie unieważnia konta; `prefer_detail_hits` (dowód czynności w tekście, pełny dowód odrzuca resztę).
- `turns`: pytania o opłaty `top_k=10` → porządkowanie → 3 do odpowiadacza (`FEES_SEARCH_K`).
- Testy: `tests/test_h1_toipa_parity.py` (id 1, 2, 3, 7, 8 + kontrole), `test_router_turns` (top_k opłat = 10).

## Wynik live (smoke, 5 tur, 2 serie)

| id | wynik | cytat |
|---|---|---|
| 1 | answer 0 zł | 02-…-pko-konto-za-zero s. 1 |
| 2 | answer 0 zł | 02-…-pko-konto-za-zero s. 2 |
| 3 | clarify (produkt) | brak — ROR 0 zł / Junior 5 zł / Inteligo 3,5% min 5 zł |
| 7 | answer 4% | 03/04/06 ROR (Junior 2%, Inteligo 3,5% w TOiPA — odpowiedź nie wymienia wariantów) |
| 8 | answer 4,99 zł | 03-…-rachunki… s. 1 |

## Ryzyka / nieweryfikowane

- id 3 i 7: kierunek zależy od polityki F4 (H3/H4) — decyzja właściciela.
- Losowe „problem techniczny” (klasyfikator, limit 8 s) w 1. serii bazowej — poza zakresem; #209 niezmergowany.
- Pełne ewaluacje/golden/bench — właściciel.
