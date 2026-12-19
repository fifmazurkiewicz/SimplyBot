# SB-query-rewrite-quality — jakość zapytań do Raggera

Data: 2026-12-19. Narzędzie: `scripts/query_rewrite_probe.py`, przypadki:
[query-rewrite-cases.json](query-rewrite-cases.json) (10 pytań o taryfę PKO Konto za Zero,
część z pytaniem poprzednim). **Miara:** w wynikach Raggera jest fragment dokumentu produktu z
oczekiwanym wierszem TOiP (np. „przelew na telefon BLIK”, „Przelewy zagraniczne/walutowe”).
Ragger: lokalny, grupa `simplybot`, top_k 10.

| Wariant zapytania | Trafienia |
|---|---|
| Fallback do #241: nazwa produktu przed pytaniem (gdy brak dosłownej nazwy) | 6/10 |
| **Fallback po zmianie: nazwa tylko, gdy pytanie nie wskazuje produktu (alias, odmiana)** | **8/10** |
| Samo pytanie klienta | 8/10 |
| Przepisanie LLM, prompt obecny | 1–2/10 (dwa przebiegi) |
| Przepisanie LLM, prompt B (nazwa raz, bez spójników) | 4/10 |
| Przepisanie LLM, prompt C (bez nazwy produktu) | 3/10 |
| Przepisanie LLM, prompt D (czynność + produkt na końcu) | 3/10 |

## Wnioski

1. **Fallback sklejał nazwę z pytaniem.** „Ile kosztuje przelew zagraniczny w Koncie za Zero?”
   dostawało prefiks „PKO Konto za Zero”, bo dosłowna nazwa handlowa nie występuje w odmianie
   „Koncie za Zero”. Zdublowana nazwa przesuwała wyniki na inne konta. Poprawka:
   `products.names_product` (alias/odmiana) zamiast dopasowania nazwy 1:1.
2. **Przepisywanie LLM na tym zbiorze pogarsza trafność** (≤4/10 przy 8/10 dla samego pytania):
   dopisuje „Ile kosztuje … w PKO Konto za Zero?”, co Ragger rankuje na ogólne tabele.
3. **Przepisywanie jest wolne:** p50 ≈ 1,9–4,3 s przy domyślnym timeoucie 1,5 s
   (`BOT_CORE_QUERY_REWRITE_TIMEOUT_S`), więc w praktyce zwykle działa fallback.
4. Drugie wyszukiwanie stałą frazą z allowlisty (#241) ratuje przypadki, w których pierwsze
   zapytanie mija wiersz produktu.

**Decyzja dla właściciela (nie zmieniono):** domyślnie `query_rewrite_enabled=true`. Dane
(n=10, jeden produkt, jeden indeks Raggera) wskazują, że wyłączenie przepisywania nie
pogorszyłoby trafności i zmniejszyłoby opóźnienie i koszt. Przed zmianą warto powtórzyć na
większym zbiorze (więcej produktów) przez dodanie przypadków do JSON.

## Koszt i ograniczenia

Dwa przebiegi LLM, łącznie ≈ 0,043 USD (limit 0,30 USD w `--budget-usd`). Mały zbiór i jeden
produkt: to sygnał, nie benchmark. Metryka „zbędne wywołania Raggera” żyje w harnessie
`scripts/toipa_eval_harness.py` (README); dodano scenariusz **M7** (przelew zagraniczny →
„sam BLIK”) do [h4-scenarios.json](h4-scenarios.json); pełny przebieg N× nie był uruchamiany.

Uruchomienie: `uv run --env-file .env python scripts/query_rewrite_probe.py [--llm --verbose]`.
