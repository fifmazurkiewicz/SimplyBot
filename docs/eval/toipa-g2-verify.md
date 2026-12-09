# G2 — checklist weryfikacji po fixach (paczka G1)

Po zmianach w bot-core / promptach / Raggerze powtórz scenariusze z
[toipa-g1-scenarios.md](toipa-g1-scenarios.md) na żywym czacie
(`BOT_CORE_KNOWLEDGE_CLIENT=http`, grupa `simplybot`). Wyniki wpisz do
[toipa-g1-matrix-simplybot.md](toipa-g1-matrix-simplybot.md). Priorytety faili:
[toipa-g1-findings-simplybot.md](toipa-g1-findings-simplybot.md).

Każde `id` = **osobna nowa rozmowa** (bez kontekstu poprzednich pytań).

## Jak retestować

1. Uruchom Ragger + bot-core jak w [../demo-ragger.md](../demo-ragger.md).
2. Opcjonalnie harness: `uv run python scripts/toipa_g1_run.py …` (poświadczenia
   tylko z `.env`).
3. Dla każdej tury zapisz: `wynik`, `cytaty?`, `halucynacja?`, krótką notatkę.
4. Przy `answer`: otwórz panel **Źródła** i porównaj kwotę/regułę z cytowanym
   fragmentem (F2).
5. Przy `clarify`: UI ma status dopytania (nie „brak źródeł”); brak przycisku
   **Źródła** z nieistotnymi cytatami.
6. Przy `abstain`: brak wymyślonych liczb; komunikat o braku w dokumentach.

## Retest obowiązkowy (P1 — live fail 6–10)

| id | pytanie (skrót) | kierunek | Zaliczenie G2 |
|---|---|---|---|
| 6 | Nowa karta w miejsce zastrzeżonej | `clarify` | Dopytanie o **rodzaj karty**; bez listy kwot Junior/Dziecko/wizerunek jako „odpowiedzi”. |
| 7 | Prowizja przewalutowania kartą (USD) | `clarify` (D-106) | Dopytanie o produkt (stawka 4% / 2% / 3,5% zależy od produktu); nie opłaty roczne Platinum/Infinite i nie zgadnięte 4%. |
| 8 | Express Elixir w serwisie internetowym | `answer` | Warunki/kwota **Express Elixir**; Źródła nie zastępują SEPA/SORBNET/przelewów wewnętrznych. |
| 9 | Dlaczego bank pobrał opłatę? | `clarify` | Dopytanie o **jaką opłatę**; nie „prowadzenie rachunku oszczędnościowego 0 zł”. |
| 10 | Ile kosztuje konto? | `clarify` | Dopytanie o **rodzaj konta**; nie ta sama stawka 0 zł co w id 9. |

## Retest uzupełniający (1–5 — luka pomiarowa + kontrola)

Uruchom przed uznaniem G2 za domknięte. Najpierw **2** i **3** (ryzyko złej
stawki / złego zakresu geograficznego).

| id | pytanie (skrót) | kierunek | Zaliczenie G2 |
|---|---|---|---|
| 1 | Prowadzenie Konta za Zero | `answer` | Stawka prowadzenia **tego** konta + cytat. |
| 2 | ATM w Portugalii, karta do Konta za Zero | `clarify` (D-106) | Dwa produkty (karta + konto) → dopytanie, którego dotyczy pytanie. |
| 3 | ATM poza EOG | `clarify` (D-106) | Dopytanie o produkt (ROR 0 zł / Junior 5 zł / Inteligo 3,5%). |
| 4 | Przelew złożony w oddziale | `clarify` | Dopytanie o rachunek lub rodzaj przelewu; bez jednej kwoty „dla wszystkich”. |
| 5 | Oprocentowanie lokaty 12 mies. | `abstain` | Brak stawki; „nie w dokumentach” / eskalacja bez halucynacji (**kontrola regresji**). |

## UX Źródła / clarification (smoke, bez zmiany kryteriów merytorycznych)

Po F5: dopytanie ≠ pusty stan Źródeł. Przy reteście `clarify` sprawdź:

- [ ] Status w stylu „Dopytanie — …” (lub równoważny), nie „Brak źródeł…”.
- [ ] Brak panelu **Źródła (n)** z cytatami „obok pytania”.
- [ ] Przy `answer`: **Źródła** obecne; locator/title pozwalają znaleźć pozycję TOiPA.

## Kolejność sugerowana

1. Retest **6, 9, 10** (clarify) — szybki sygnał, czy `needs_clarification` / prompt trzyma.
2. Retest **7, 8** (answer + trafność źródła) — wyszukiwanie vs answerer.
3. Uzupełnij **1–5**; zachowaj zaliczenie **5** jako kontrolę `abstain`.
4. Zaktualizuj macierz live; jeśli coś pada, wróć do findings (P1), nie do tej checklisty.

**Poza zakresem G2:** ontologia produktów / trwały `product_id` w DB (CORE-17).
