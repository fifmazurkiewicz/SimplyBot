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

## D-106 (decyzja właściciela 2026-12-07) — ten sam branch

Polityka: zawsze dopytujemy, nigdy nie strzelamy (docs/vision.md D-106). Cofnięta reguła „konto rozstrzyga”.

- `products.mentions/detect`: jeden jawny produkt ustawia sesję; dwa produkty / ogólna „karta debetowa” / sygnały — nie. Ambiguity czyści produkt i dopytuje (`responder.clarify_which_product`).
- `knowledge.product_hint`: „euro”, „oszczędnościowe” → tylko podpowiedź („Czy chodzi o …?”).
- `turns`: opłata bez produktu → zawsze dopytanie (także z `fee_detail` i z LLM); wyjątek `products.fees_identical` (te same liczby w wierszu czynności w każdym dokumencie).
- `Conversation.product_source` / `mentioned_products` — dane pod Debug (#212).
- Macierz/scenariusze: id 2, 3, 7 = `clarify`; 8 = `answer` (wyjątek identycznej opłaty).

Niezrobione (zależne od niezmergowanych PR): pkt 5 (odpowiedź na dopytanie wypełnia pending, #211) i pkt 7 (Debug UI, #212) — po ich merge rebase + test.

## Po merge origin/main (#209/#211/#212/#213/#214)

- Konflikty: `turns.py`, `conversations.py`, `vision.md`, `roadmap.md` (+ kanban przerenderowany).
- Pkt 5: krótka odpowiedź uzupełnia pending (#211); odpowiedź z jednym jawnym produktem ustawia sesję i daje odpowiedź; ogólna „karta debetowa (mastercard)” wypełnia pending, ale bramka D-106 dalej dopytuje (bez zapętlenia komunikatu „kart jest kilka”). Testy: `test_dialog_context.py` (przepisane pod D-106), `test_d106_debug_dialog.py`.
- Pkt 7: Debug `product` (`session_product_id`, `source`, `mentioned`, `hint`, `answered_pending`) + `outcome.clarify_reason` (`product_missing` / `product_ambiguous` / `fee_differs_by_product`); UI: blok „Produkt sesji (D-106)”.
- Nieweryfikowane: UI lokalnie (brak node_modules; sprawdza CI).
