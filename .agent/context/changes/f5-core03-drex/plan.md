# CORE-03: porównanie Drex z LLM

Cel właściciela: Drex Max choice równolegle/best-effort, LLM decyduje, obie decyzje w logach; mocki, PR → CI → merge. Bez roadmapy.

Decyzja: wrapper istniejącego klasyfikatora, maksymalnie 4 zadania Drex naraz (bez kolejki), daemon threads, timeout HTTP 2 s. Wariant best-effort: zadanie Drex startuje dopiero po poprawnym wyniku LLM, aby nie zabrać środków dla jego bieżącego wywołania. LLM nigdy nie czeka na Drex; para wyników trafia do jednego logu również po zakończeniu tury. Log zawiera wyłącznie lokalne etykiety, pewności i statusy. Brak zmian API/Sentry. Istniejący trace LLM pozostaje bez zmian; późny wynik tylko do logu (ADR §5).

Źródła: D-32, D-47, D-81; ADR 0001 §3, §5; docs/testing-strategy.md R-09/R-11/R-12/R-16; https://openrouter.ai/docs/guides/features/decisions (2026-11-30). Endpoint POST /api/alpha/decisions, model nace-ai/drex-max, state, questions.intent type choice, criteria, answers.intent.choice/confidence, usage.cost.

Trade-off: brak oczekiwania na zakończenie zadań przy zamknięciu procesu; dane porównania są best-effort. Nie zmieniamy promptu/klasyfikacji LLM ani pomiaru trafności. Brak nowych zależności.

| Ryzyko / oczekiwane zachowanie | Wpływ | Prawdopodobieństwo | Test |
|---|---|---|---|
| Rozbieżny Drex kieruje klienta do złej akcji; zawsze zachowujemy wynik LLM (D-47/R-12) | wysoki | średnie (nowa integracja, zał.) | mock obu dostawców, niezmienione wszystkie pola wyniku, ostatnia dostępna rezerwa przypada LLM |
| Wolny/niedostępny Drex zatrzymuje rozmowę (D-81/R-11) | średni | średnie (zał.) | Event: LLM wraca przed zwolnieniem Drex; timeout/500/błędna odpowiedź |
| Nadużycie: PII lub sekret w wejściu/odpowiedzi/błędzie dostawcy trafia do logów (R-09) | wysoki | średnie (zał.) | redakcja syntetycznego PAN, odrzucenie etykiety spoza katalogu, brak body błędu w logach |
| Nadużycie: równoległe tury przekraczają limit kosztu lub mnożą zadania (R-16) | wysoki | średnie (zał.) | rezerwa przed POST; budżet wyczerpany/brak usage; limit równoległości |

Oceny konserwatywne, bez obniżenia głębokości testów.

1. RED: testy granicy HTTP i wrappera (obserwowalny wynik i log).
2. Implementacja klienta Drex i wrappera; konfiguracja istniejącej fabryki.
3. GREEN i celowe uszkodzenie; lint/format/types/tests/build.
4. Niezależny implementation-review, PR, CI, merge i CI main.
