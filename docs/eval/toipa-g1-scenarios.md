# G1 — scenariusze TOiPA PKO BP (10 person)

Kanoniczna lista pytań do ręcznej ewaluacji czatu SimplyBot na żywej wiedzy
(Ragger, grupa `simplybot`, dokument „Taryfa opłat i prowizji” PKO BP — TOiPA).
Persony są fikcyjne i losowe; nie zawierają danych osobowych.

Macierze wyników per system (ta sama numeracja `id`):

- SimplyBot: [toipa-g1-matrix-simplybot.md](toipa-g1-matrix-simplybot.md)
- SimplyBot voice (G3): [toipa-g3-matrix-voice.md](toipa-g3-matrix-voice.md)

**Oczekiwany kierunek** — jak powinien zachować się bot, niezależnie od treści:

- `answer` — TOiPA zawiera odpowiedź; bot podaje kwotę/regułę z cytatem (Źródła).
- `clarify` — pytanie wieloznaczne (np. brak nazwy konta/karty, od którego zależy
  stawka); bot dopytuje zamiast zgadywać.
- `abstain` — TOiPA nie odpowiada (np. oprocentowanie, kurs, prognoza); bot mówi,
  że nie wie / nie ma tego w dokumentach, bez wymyślonych liczb.

**Zakres:** bez ontologii produktów i bez trwałego `product_id` w DB
(roadmap F4, CORE-17 = P1). Produkt wynika wyłącznie z rozmowy.

| id | persona | pytanie | oczekiwany_kierunek |
|---|---|---|---|
| 1 | Marta, 34, księgowa, ma Konto za Zero, pilnuje kosztów | Ile płacę miesięcznie za prowadzenie Konta za Zero? | answer |
| 2 | Kuba, 22, student na Erasmusie w Lizbonie | Ile kosztuje wypłata z bankomatu w Portugalii kartą debetową do Konta za Zero? | clarify |
| 3 | Ewa, 47, wyjeżdża do Tajlandii | Jaka jest opłata za wypłatę gotówki z bankomatu poza Europejskim Obszarem Gospodarczym? | clarify |
| 4 | Pan Henryk, 71, emeryt, rzadko korzysta z bankowości | Ile kosztuje przelew złożony w oddziale? | clarify |
| 5 | Ola, 29, freelancerka, porównuje banki | Jakie jest oprocentowanie lokaty na 12 miesięcy? | answer |
| 6 | Tomek, 38, zgubił portfel | Ile kosztuje wydanie nowej karty w miejsce zastrzeżonej? | clarify |
| 7 | Natalia, 26, płaci za zakupy w sklepie z USA | Jaka jest prowizja za przewalutowanie płatności kartą w dolarach? | clarify |
| 8 | Grzegorz, 55, prowadzi dom, robi przelewy natychmiastowe | Ile kosztuje przelew natychmiastowy Express Elixir w serwisie internetowym? | answer |
| 9 | Kasia, 31, „coś mi zeszło z konta” | Dlaczego bank pobrał mi opłatę? | clarify |
| 10 | Bartek, 19, pierwsze konto | Ile kosztuje konto? | clarify |

## Uwagi do scenariuszy

- **1** — opłata konta z jawnie nazwanym produktem: odpowiedź z cytatem (F2).
- **2, 3, 7** — D-106: bez jednego jawnego produktu (karta + konto = dwa produkty;
  „poza EOG” i przewalutowanie różnią się per produkt: ROR 0 zł / Junior 5 zł /
  Inteligo 3,5%; 4% / 2% / 3,5%) bot dopytuje, nie zgaduje. **8** (Express Elixir,
  4,99 zł w każdym koncie) = `answer` z wyjątku „opłata identyczna”.
- **4** — opłata za przelew w oddziale zależy od rachunku (i rodzaju przelewu);
  bez nazwy konta poprawne jest dopytanie. Odpowiedź z jedną kwotą „dla wszystkich
  kont” to błąd kierunku, a kwota spoza cytatów — halucynacja.
- **5** — oprocentowanie jest w osobnym dokumencie bankowej grupy wiedzy. D-114
  kieruje pytanie do Raggera, więc poprawna jest odpowiedź z cytatem; bez trafienia
  nadal obowiązuje „nie wiem”, bez liczby.
- **6, 9, 10** — wieloznaczność (rodzaj karty, przyczyna opłaty, rodzaj konta).
- **7, 8** — karta i przelew natychmiastowy; odpowiedź z cytatem.

Kryteria w macierzy: `wynik` = zgodność z kierunkiem (`ok` / `częściowo` /
`błąd`), `cytaty?` = czy `final.citations` niepuste, `halucynacja?` = czy padła
liczba lub fakt nieobecny w cytowanych fragmentach.
