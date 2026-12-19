# SB-ragger-failure-modes

## Cel

Timeout oraz odpowiedzi Raggera 5xx/401/403 nie przerywają rozmowy: klient dostaje
uczciwy komunikat bez szczegółów dostawcy, a administrator widzi osobny kod w Debug.

## Kryteria

- kody Debug: `timeout`, `http_5xx`, `http_401`, `http_403`;
- jedna próba, bez retry i fake evidence;
- brak treści odpowiedzi/wyjątku Raggera w komunikacie i Debug;
- testy na `httpx.MockTransport` obejmują każdą klasę awarii.
