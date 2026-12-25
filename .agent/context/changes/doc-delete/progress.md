# doc-delete: „Usuń z grupy” (D-156)

- [x] bot-core `DELETE /v1/group-documents/{doc_id}`, UI z dialogiem, testy (ryzyko R-44)
- [x] Przegląd: drugi przebieg w tej samej sesji (nie jest niezależny)
  - poprawione: 429 z listy dokumentów Raggera dawał 502; UI gubiło `Retry-After`
- [ ] Ragger (osobne zlecenie): odpięcie od grupy; kosz w trakcie ingestu i przy błędzie indeksu
- Bez zmian w Raggerze i bez wywołań prawdziwego Raggera ani płatnych API

Weryfikacja: pytest bot-core, ruff, mypy, vitest, Biome, tsc, Playwright (34/34 z czystą bazą kont
w osobnym `TMPDIR`; z bazą po poprzednich przebiegach testy tworzące grupy padają na limicie 10).
