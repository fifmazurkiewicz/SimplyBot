# Decisions — core-06-state-machine

| ID | Decyzja | Rationale |
|---|---|---|
| C06-D1 | Moduł `bot_core/flows/`: definicje danych + `FlowEngine` + store stanu per rozmowa | D-12; izolacja od classifier/router |
| C06-D2 | Publiczne API: `start_flow` / `continue_flow`; `turns.py` tylko gdy aktywny stan | CORE-05 równolegle; minimalny hook |
| C06-D3 | Flow `block_card` dla intent `card_lost_stolen`, mode=permanent (A-01) | roadmap S1 |
| C06-D4 | Zgoda/odmowa: deterministyczny matcher (tak/nie…), bez LLM | S1; ADR wymaga klasyfikacji zgody — matcher spełnia kontrakt kodowy |
| C06-D5 | `confirmation_id` i `card_ref` tylko w `FlowState`; szablony zdań w flow | ADR 0001 §4 |
| C06-D6 | Przed prepare: card_ref musi pochodzić z list_cards tej rozmowy | podwójna kontrola właściciela |
| C06-D7 | BankClient + `get_confirmation`; TTL lokalnie i z mock-banku | R-10, ADR §4 |
| C06-D8 | FakeBankClient: prepare/commit w pamięci dla local; testy ASGI z HttpBankClient | spójność z CORE-07 |

## Plan-review (self, non-interactive P0)

Accepted: zakres A-01 only; brak zmian classifier/router; R-04/R-10 depth.
Open: pełny LLM consent classifier → CORE-05/02; temporary block → osobny flow.
