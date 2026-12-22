# Pomiar D-133: 3 vs 10 dokumentów dla odpowiadającego (2026-12-22)

Warunki: lokalny Ragger (127.0.0.1:8000), grupa `pko` (tylko odczyt; `doc_group` przy tworzeniu rozmowy,
wpis grupy w tymczasowej bazie kont pomiaru), prawdziwy OpenRouter, czat, `channel=text`. „Przed” =
origin/main (`TOP_K=3`), „po” = ta zmiana (`BOT_CORE_ANSWER_MAX_DOCS=10`). 2 przebiegi na wariant, 5 pytań
(wypłata z bankomatu za granicą: Konto dla Młodych / bez Granic / Aurum / dla Dziecka + „Jak zablokować kartę?”).
Koszt całego pomiaru ≈ 0,13 USD (limit 0,30). Tokeny: dostawca zwraca tylko koszt; wejście odpowiadającego mierzone w znakach.

| Przebieg | Koszt łączny | Koszt odpowiadającego | Wejście odpowiadającego (znaki) | Czas/pytanie (s) | Odpowiedzi z cytatem |
|---|---|---|---|---|---|
| przed #1 | 0,0202 | 0,0105 | 38 080 | 6,7–11,6 | 3/5 (+1 provider_error) |
| po #1 | 0,0291 | 0,0180 | 80 257 | 6,8–9,3 | 2/5 |
| przed #2 | 0,0266 | 0,0164 | 67 272 | 7,0–11,0 | 2/5 |
| po #2 | 0,0248 | 0,0130 | 65 139 | 4,4–11,2 | 2/5 (+1 dopytanie o produkt) |

Trafność: Aurum — poprawna odpowiedź (0 zł) we wszystkich 4 przebiegach; „Jak zablokować kartę?” — odpowiedź z
przewodnika aplikacji mobilnej w 3/4 (jeden provider_error „przed”). Konto dla Młodych: „przed #1” poprawnie (tabela nr 5),
w pozostałych przebiegach tabela nr 5 nie wróciła z Raggera → „Nie mam tej informacji”. Konto bez Granic i dla Dziecka: brak
odpowiedzi/dopytanie we wszystkich przebiegach.

## Wnioski
- **Wąskie gardło to wyszukiwanie, nie limit 3.** Mimo `top_k=10` Ragger zwracał 1–5 trafień (np. Aurum: 1; Młodych: 3–5,
  bez tabeli nr 5 w 3 z 4 przebiegów). Wynik zależy głównie od przepisanego zapytania, które różni się między przebiegami.
- Po zmianie model dostaje więcej dokumentów (np. 5 zamiast 3 przy „Jak zablokować kartę?”), ale w tej próbie nie poprawiło to
  liczby odpowiedzi z cytatem; koszt i czas odpowiadającego wzrosły co najwyżej umiarkowanie (znaki wejścia ×1–2).
- Próba mała (n=5×2, niedeterministyczne zapytania): nie dowodzi poprawy ani regresji; daje górną granicę kosztu.
- Wartość reguły „sprawdź tytuł dokumentu” ujawni się dopiero, gdy Ragger zwróci więcej dokumentów (ocena progu/`top_k` po stronie Raggera).
