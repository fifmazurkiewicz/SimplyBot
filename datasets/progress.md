# Postęp — datasety intencji

Kanoniczny zapis wykonania w dozwolonym przez właściciela katalogu datasets/.
Nie tworzymy równoległych zapisów .agent/context ani statusów w roadmap/vision.

- Plan i samowalidacja: [plan.md](plan.md), przed tworzeniem treści datasetu.
- CORE-01: 15 dotychczasowych etykiet P0, definicje/granice/sloty/routing,
  po 5 przykładów dokumentacyjnych; osiem otwartych Q-DS-xx w intents.md.
- CORE-04: 150 wypowiedzi (15 × 10), README, walidator i test CLI gotowe.
  Macierz pomyłek wymaga modelu CORE-02 i nie jest wynikiem tego zadania.
- EVAL-01: pięć specyfikacji rozmów; nie uruchamiano rozmów z botem ani Raggerem.
- Walidacja: 150 rekordów, 15 etykiet, 0 błędów; 8 testów CLI PASS (ponownie po poprawkach); 8 rekordów policy_pending
  poza końcowym accuracy do decyzji Q-DS-07.
- Review niezależny: approve po poprawkach REV-001/002 oraz zaleceniu REV-003;
  kanoniczne dyspozycje i raport w reviews/.
- Pakiet gotowy do lokalnego commitu po review; identyfikator w historii brancha.
  Bez push i bez merge.

## Ograniczenia środowiska

Graft: wymagany check wykonany; sandbox zgłosił DNS ENOTFOUND, ponowienie
po eskalacji zakończyło się „Permission denied” na istniejącym binarnym graft.
Nie instalowano ani nie naprawiano runtime; użyto celowanych odczytów dokumentów.
Nie powstał indeks ani deep build; brak płatnych wywołań.
Python py_compile generatora w /tmp próbował utworzyć cache poza sandboxem i
został zablokowany. Sam generator następnie wykonał się poprawnie; oba skrypty
artefaktów uruchomiono przez uv z PyYAML. Cache uv wymagał eskalacji.

Projektowa docs/testing-strategy.md nie istnieje w bazie i leży poza zakresem
zapisu. Lokalny plan zawiera roboczą mapę ryzyk; oceny nie służyły obniżeniu testów.
Weryfikacja runtime banku, E2E, rzeczywisty ASR i wyniki modeli pozostają poza
zakresem datasetów i nie są raportowane jako zaliczone.
