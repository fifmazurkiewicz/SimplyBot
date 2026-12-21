# SB conversation persistence — frame

## Problem

`ConversationStore` przechowuje rozmowy wyłącznie w `OrderedDict`, więc restart bot-core
usuwa listę Rozmowy, transkrypt, Debug i metadane nagrania.

## Oczekiwany rezultat

- rozmowy tekstowe i głosowe, zredagowany transkrypt, Debug, kanał, czasy i nagranie
  przeżywają restart procesu;
- dotychczasowe API i limity pozostają zgodne;
- retencja rozmów ma jawny limit 30 dni i działa przy starcie oraz okresowo/lazy;
- admin nadal może usunąć rozmowę wraz z nagraniem i Debug;
- konfiguracja i dokumentacja przestają opisywać rozmowy jako stan procesu.

## Poza zakresem

- zmiana formatu audio;
- trwałość eskalacji i flow (pozostają osobnymi magazynami);
- migracja historycznych danych z RAM, których po restarcie nie da się odzyskać.
