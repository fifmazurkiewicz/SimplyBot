# Review decisions — EVAL-02

Review: drugi przebieg w tej samej sesji (**nie niezależny**, brak fresh reviewera).

| ID | Ustalenie | Dyspozycja | Status |
|---|---|---|---|
| REV-001 | Klient CORE-02 ma stałą nazwę funkcji `classify_intents`; rozmówca używa jej z własnym schematem/promptem. | Accept (bot-core nie wolno zmieniać); wrócić do tematu, gdy klient dostanie ogólny punkt wejścia. | Accepted |
| REV-002 | „goal_achieved” to deklaracja rozmówcy (`verified=false`), bez stanu mock-banku. | Defer do integracji CORE-05/06 + mock-bank; raport to oznacza. | Open (trigger: merge feat/s1-answer / CORE-08) |
| REV-003 | Płatny przebieg 5 scenariuszy nie wykonany. | Defer na decyzję koordynatora: po scaleniu z feat/s1-answer (CORE-08). Skip nie dotyczy testów. | Open |
| REV-004 | Nieudane żądanie zostawia rezerwację budżetu, kolejne mogą być odrzucone. | Accept: konserwatywne (stop przy niepewności kosztu). | Accepted |
