# Plan

| Scenariusz | Wpływ | Prawdopodobieństwo | Test | Źródło |
|---|---|---|---|---|
| Import testu uruchamia konfigurację z lokalnego `.env` | średni | średnie | subprocess import z invalid production env | karta, testing strategy |
| Komenda startowa nie znajduje fabryki | średni | niski | Uvicorn `Config(..., factory=True).load()` | karta |
| Docker nadal używa starego `main:app` | średni | średnie | przegląd aktywnych komend + build pakietu | Dockerfile |

1. Dodać testy procesu/fabryki.
2. Usunąć lazy app i zaktualizować komendy.
3. Pełne bramki, review, push i stacked PR.
