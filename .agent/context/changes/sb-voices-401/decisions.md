# Decyzje

- `401` z voice gateway jest błędem funkcji pomocniczej, nie dowodem wygaśnięcia
  sesji bot-core. Komponent listy głosów obsługuje go jak `403`/`502` lokalnie.
- Fallback zachowuje wartość głosu z profilu lub bieżące ręczne ID; błąd listy
  nie blokuje formularza ani zapisu.
- Kontrakt jest kopiowany dokładnie z `Ragger/main:docs/api/search.openapi.yaml`.
- Usuwamy kompatybilność wsteczną z polami `drex*`, ponieważ kontrakt 2.0.0
  jawnie je usuwa.
- Nie zmieniamy architektury ani przepływu danych, więc diagram Archify nie jest
  potrzebny.

