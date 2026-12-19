# Research

- `main.py` ma leniwy `__getattr__("app")`, który nadal pozwala importowi atrybutu tworzyć app.
- README, installation, usage, instrukcja eval i Dockerfile używają `main:app`.
- testy już używają `create_app`; nie znaleziono aktywnego importu `app`.
- Graft niedostępny; użyto celowanego `rg`.
