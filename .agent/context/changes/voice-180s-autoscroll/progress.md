# voice-180s-autoscroll — progress

Decyzja: D-116 (docs/vision.md). Zakres: limit rozmowy 180 s, autoprzewijanie czatu/transkrypcji,
poprawki z rozmowy właściciela (2026-12-12).

## Scenariusze ryzyka (oceny do potwierdzenia przez właściciela)

| Scenariusz (język użytkownika) | Wpływ | Prawdop. | Test |
|---|---|---|---|
| Klient pyta, bot mówi „Chwileczkę”, a odpowiedź nigdy nie pada (szum/echo zabiło turę) | wysoki | wysokie | `test_ws_session::test_filler_is_not_interrupted_by_noise…` |
| Limit mija w trakcie odpowiedzi — klient słyszy ucięcie bez wyjaśnienia | średni | wysokie | `test_voice_gateway::test_call_limit_during_answer_…` |
| Zablokowana odpowiedź przedłuża rozmowę (koszt) | średni | niskie | `test_call_limit_grace_is_bounded…` |
| „Chwileczkę, sprawdzam” przy odpowiedzi lokalnej (fałszywa obietnica) | niski | wysokie | `test_voice_filler_and_pending::test_out_of_scope…` |
| Błąd STT przy dopytaniu o produkt → „nie dosłyszałem” bez kontekstu | średni | wysokie | `test_misheard_answer_to_product_question…` |
| Czytnik ekranu zalewany strumieniem / użytkownik wyrywany z czytania | średni | średnie | `ui/src/autoScroll.test.tsx` |

## Wynik
- ruff, ruff format, mypy, pytest (900), vitest (170), biome ci, tsc, build UI: zielone lokalnie.
- Smoke live: niewykonany (brak kluczy w tej sesji; zasada: nie czytamy `.env*`).
- `/interrupt` w bot-core nie istnieje (ADR 0001 §2, osobne zadanie); gateway toleruje 404.
