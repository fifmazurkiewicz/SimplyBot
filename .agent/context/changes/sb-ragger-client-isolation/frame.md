# SB-ragger-client-isolation

## Cel

Cały ruch HTTP bot-core → Ragger przechodzi przez jeden klient i jeden moduł,
bez zmiany zachowania rozmowy ani panelu dokumentów.

## Kryteria akceptacji

- jeden `HttpRaggerClient` obsługuje search, upload, listę dokumentów i status joba;
- wyniki są typowane, a błędy klienta mają zamknięty zbiór kodów;
- trace ID odpowiedzi search pozostaje zachowany;
- brak retry i fallbacku do fake;
- bieżące mapowanie odpowiedzi API bot-core pozostaje bez zmian;
- przyszłe RG-ERROR-CONTRACT i RG-CITATION-SCHEMA można podłączyć w module klienta.

## Granice

W zakresie: `services/bot-core`, testy i dokumentacja zmiany. Bez zmian kontraktu
Raggera, UI, portów, sekretów, deploymentu i zachowania produktowego.
