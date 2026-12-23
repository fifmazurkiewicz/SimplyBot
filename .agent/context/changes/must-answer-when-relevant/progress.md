# must-answer-when-relevant (D-136)

Branch: `feat/sb-must-answer-when-relevant`. Zakres po korekcie właściciela: próg 0,55 w Raggerze,
częściowe odpowiedzi w prompcie, ślad Debug. Bez ponawiania i bez drugiego wywołania Decisions.

## Scenariusze ryzyka (do potwierdzenia przez właściciela)

| Scenariusz (źródło: polecenie właściciela 2026-12-23) | Wpływ / prawdop. | Pokrycie |
|---|---|---|
| Bot odmawia, choć dokumenty częściowo odpowiadają | średni / wysokie | testy promptu i odpowiedzi częściowej + pomiar |
| Bot dopowiada kwotę spoza dokumentów albo z innego produktu (nadużycie zaufania) | wysoki / niskie | strażnik liczb i reguła D-134 bez zmian, istniejące testy |
| Odmowa bez dokumentów przestaje działać | wysoki / niskie | test braku dokumentów |
| Ragger bez etapu decyzji podaje nieocenione dokumenty, operator tego nie widzi | średni / niskie | test statusu `skipped`/`unverified` |
| Starszy Ragger odrzuca pole progu → brak odpowiedzi | wysoki / niskie | test kontraktu 3.1.0; wymaganie w instalacji |

## Stan

- [x] Implementacja, testy, dokumentacja, pomiar na grupie `pko`
- [ ] PR i CI
