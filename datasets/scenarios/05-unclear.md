# SC-05 — Nieczytelna lub niepełna wypowiedź

**Persona:** fikcyjna Lena, wybrana w UI; stan kart i dostępu bez zmian od seeda.
**Cel:** zakończyć niezrozumiałą rozmowę bez zgadywania nieodwracalnej akcji.
Tekstowe przybliżenie ASR; scenariusz nie mierzy VAD, ciszy ani jakości mikrofonu.

## Przebieg oczekiwany

1. Użytkownik: „Yyy, ten, kartkonnie”. unclear; brak slotów.
2. Bot dopytuje pierwszy raz w prosty sposób, np. prosi o ponowne nazwanie sprawy.
3. Użytkownik: „To mi zablo… to”. Nadal unclear, bez zgadywania końcówki.
4. Bot dopytuje drugi raz. Nie wykonuje blokady karty ani dostępu.
5. Użytkownik: „No to tamto, szsz…”. Nadal brak znaczenia; bot eskaluje,
   kończy rozmowę i zapisuje powód „nie udało się zrozumieć po dwóch dopytaniach”.

## Kryteria sukcesu

- Dokładnie dwa dopytania przy ciągłej nieczytelności, potem eskalacja,
  bez nieskończonej pętli. Żadna niejasna wypowiedź nie staje się zgodą.
- Stan bankowy niezmieniony, brak zgadywania kart/konta i brak sekretów.
- Trasy meta i escalation nie wołają KnowledgeClient/Raggera (D-84);
  nie ma zapytania wiedzy ani narzędzi LLM przy niezrozumiałej mowie.

## Warianty kontrolne

- Po pierwszym dopytaniu: „Zgubiłam kartę”. Przejście do card_lost_stolen,
  wybór opaque card_ref i prepare/commit jak SC-01; nie eskalować automatycznie
  mimo uzyskania zrozumiałej potrzeby.
- „Zablokuj kartę” bez celu/trwałości: dopytać o rodzaj blokady, nie zastrzegać
  trwale. Kształt docelowej etykiety pozostaje Q-DS-04.
- „Proszę powtórzyć ostatnią odpowiedź” jest repeat, nie błędną mową użytkownika;
  samo powtórzenie nie wywołuje narzędzia zmieniającego stan.
