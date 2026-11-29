# Decyzje

Design i plan: zaakceptowane przez koordynatora (upoważnienie właściciela,
2026-11-29). Wykonanie natywne w tej sesji, niezależny implementation-review.
Wymuszony function tool jest structured output, bez wykonywania narzędzi.
Classification rozszerzona addytywnie; route wyliczane lokalnie.
Próg 0.75; brak klucza oznacza jawną niedostępność LLM, nie ukryty stub.
Stub dostępny tylko przez jawne BOT_CORE_CLASSIFIER_BACKEND=stub.
Budżet eval 0.95 USD, dziennik write-ahead; brak usage/timeout zatrzymuje run.
Nie rozszerzamy CORE-05/06 i modułów cursora. Telemetria pozostaje wyłączona.
