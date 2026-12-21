# Decisions

## D-122 — trwały magazyn rozmów SQLite

- Stan: przyjęta dla tej zmiany.
- Rozmowy są zapisywane przez `sqlite3` do osobnego pliku
  `BOT_CORE_CONVERSATIONS_DB_PATH` (domyślnie `data/bot-core-conversations.sqlite`).
- Jeden rekord zawiera indeksowane metadane, JSON stanu rozmowy oraz BLOB nagrania;
  JSON jest jawny i bezpieczniejszy od wykonywalnej deserializacji `pickle`.
- Obiekty rozmów zachowują dotychczasowy interfejs; callback utrwala zmiany pól i tur.
- Limit 1000 pozostaje FIFO i jest egzekwowany transakcyjnie w bazie.
- `BOT_CORE_CONVERSATION_RETENTION_DAYS=30` steruje TTL całej rozmowy i Debug.
  `BOT_CORE_RETENTION_RECORDING_DAYS=30` nadal może wcześniej usunąć samo audio.
- Purge działa przy otwarciu store (start) i w dotychczasowych punktach lazy/admin.
- Endpoint usuwania admina już istnieje i pozostaje bez zmiany kontraktu.

## Trade-offs

- Snapshot JSON upraszcza kompatybilność z istniejącym bogatym modelem rozmowy i
  atomowe odtworzenie po restarcie kosztem przepisywania małego rekordu przy zmianie.
- SQLite jest synchroniczny, ale zapis jest lokalny, ograniczony do 1000 małych rekordów
  i nie dodaje zależności ani serwisu infrastrukturalnego.
