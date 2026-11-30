# EVAL-02 — przebieg symulowanego rozmówcy

Model (bot i rozmówca): `stub`. Koszt z `usage.cost`: **0 USD** z limitu 0.30 USD.
Cel „osiągnięty” to deklaracja rozmówcy; stan mock-banku nie jest sprawdzany (flowy akcji to CORE-05/06).

| Scenariusz | Oczekiwany | Wynik | Zgodny | Tury | Koszt USD | Powód |
|---|---|---|---|---|---|---|
| SC-03 Opłaty za bankomat | goal_achieved | goal_achieved | tak | 1 | 0.000000 | caller reported goal met (mock-bank state not verified) |

## SC-03 — transkrypt

- **bot:** Dzień dobry, tu SimplyBot. W czym mogę pomóc?
- **caller:** Ile kosztuje wypłata z bankomatu?
- **bot:** Wypłata z bankomatu za granicą kosztuje 3 procent wypłacanej kwoty, nie mniej niż 10 złotych. Źródło: Taryfa opłat i prowizji — Konto Proste (fikcyjna).
- **caller:** Dziękuję, to wszystko
