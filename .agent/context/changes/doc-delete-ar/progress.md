# doc-delete-ar: „Usuń z grupy” przy istniejącej analizie (D-157)

- [x] bot-core: `GET …/{doc_id}/analysis`, `DELETE …?discard=` (usunięcie/rollback, potem kosz)
- [x] UI: ostrzeżenia w dialogu, komunikaty błędów częściowych
- [x] Ryzyko R-44 (oceny bez zmian, do potwierdzenia przez właściciela): utrata analizy bez zgody,
  cofnięcie publikacji innych dokumentów bez ostrzeżenia, stan częściowy bez informacji
- [x] Przegląd: drugi przebieg w tej samej sesji (nie jest niezależny)
  - poprawione: błąd „już w koszu” po usunięciu analizy był opisywany jako „dokument został”
- Bez wywołań prawdziwego Raggera i płatnych API; scenariusz błędu w e2e podmienia odpowiedź bot-core

Weryfikacja: pytest bot-core, ruff, mypy, vitest, Biome, tsc, Playwright 37/37 (atrapa, własne porty).
