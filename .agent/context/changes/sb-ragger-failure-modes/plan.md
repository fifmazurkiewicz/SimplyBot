# Plan

## Ryzyka

| Scenariusz | Wpływ | Prawdopodobieństwo | Głębokość | Źródło |
|---|---|---|---|---|
| Awaria Raggera kończy turę ciszą/500 | wysoki | średnie | integracja API/SSE z atrapą | karta, F1 |
| Debug myli auth, 5xx i timeout | średni | wysoki | test każdego kodu przez admin API | karta |
| Ciało błędu lub sekret wycieka | wysoki | niski | syntetyczny sekret w atrapie i asercja braku | AGENTS, threat model |
| Implementacja ponawia żądanie | średni | średnie | licznik żądań w atrapie | karta |

Oceny konserwatywne; globalna mapa właściciela nadal niepotwierdzona.

## Etapy

1. Testy zachowania dla czterech awarii.
2. Typowane mapowanie klienta i zapis Debug.
3. Pełne bramki i implementation review.
4. Push i osobny PR, bez merge.
