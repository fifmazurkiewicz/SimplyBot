# SB-uvicorn-factory

## Cel

Bot-core startuje przez fabrykę Uvicorn, a import `bot_core.main` nie tworzy aplikacji.

## Kryteria

- brak modułowego `app` i `__getattr__` tworzącego aplikację;
- aktywne komendy lokalne i Docker używają `bot_core.main:create_app --factory`;
- test procesu odróżnia bezpieczny import od jawnego wywołania fabryki.
