# Eval — TOiPA G1–G3

Indeks po G1–G3 (2026-12-01/02). Golden/bench nie są częścią H0.

| Dokument | Co zawiera |
|---|---|
| [toipa-g1-scenarios.md](toipa-g1-scenarios.md) | 10 person / scenariuszy TOiPA PKO BP |
| [toipa-g1-matrix-simplybot.md](toipa-g1-matrix-simplybot.md) | Macierz wyników czat (G1) |
| [toipa-g1-findings-simplybot.md](toipa-g1-findings-simplybot.md) | Priorytety pod G2; UX F3/F5 no-op |
| [toipa-g2-verify.md](toipa-g2-verify.md) | Retest live po fixach G2 |
| [toipa-g1-g2-report.html](toipa-g1-g2-report.html) | Raport HTML paczki G1+G2 (+ kontekst G3) |
| [toipa-g3-matrix-voice.md](toipa-g3-matrix-voice.md) | Macierz wyników głos (G3) |
| [query-rewrite-quality.md](query-rewrite-quality.md) | Jakość zapytań do Raggera: fallback vs przepisywanie LLM (SB-query-rewrite-quality) |

Wnioski G1→G2 napędzają fazy H1–H4 w [roadmap.md](../roadmap.md). H0 = sync
dokumentacji i diagramów do stanu `main` po tych przebiegach.

## H4 / EVAL-03 — harness N× (D-107)

`scripts/toipa_eval_harness.py` — macierz TOiPA 1–10 (kierunek z
[toipa-g1-scenarios.md](toipa-g1-scenarios.md), D-106: id 2, 3, 7 = dopytanie) oraz
7 scenariuszy wieloturowych z [h4-scenarios.json](h4-scenarios.json): M1 dopytanie →
odpowiedź na dopytanie, M2 zmiana produktu, M3 wtrącenia „aha/ok/dzięki”,
M4 karta + konto w jednej wypowiedzi, M5 dwa konta, M6 przelew BLIK w Koncie za Zero (regresja), M7 przelew zagraniczny → „sam BLIK”. Każdy scenariusz w każdym
przebiegu = nowa rozmowa. Per tura: kierunek (answer/clarify/abstain), wywołanie
Raggera (oczekiwane `call` / `none` / `any`), intencja, `product_id`.

**Metryki:** task success (scenariusz = wszystkie tury), trafność intencji, zbędne i
brakujące wywołania Raggera, latencja tury p50/p95 (z bot-core; osobno ścienna),
koszt/turę. **Koszt jest szacunkiem** (API nie zwraca kosztu tury): domyślnie
0,0004 USD/klasyfikacja + 0,0008 USD/odpowiedź z wiedzy — to założenia; podaj własne
`--usd-classify` / `--usd-answer` albo odczytaj rzeczywisty koszt z OpenRouter/Langfuse.

### Uruchomienie (właściciel)

Wymaga działającego Raggera (grupa `simplybot`) i bot-core z LLM (zob.
[../demo-ragger.md](../demo-ragger.md)); własna instancja na wolnym porcie,
poświadczenia admina tylko z `.env`:

```bash
set -a; . ./.env; set +a
uv run python scripts/toipa_eval_harness.py --runs 5 --base http://127.0.0.1:8080 \
  --label h4-eval03-n5 --note "N=5, model X"
# tylko render z surowego JSON:
uv run python scripts/toipa_eval_harness.py --report docs/eval/h4-eval03-n5.json --label h4-eval03-n5
```

Wynik: `docs/eval/<label>.{json,md,html}`. Rozmiar: 22 tur na przebieg; N=5 ≈ 110 tur,
N=10 ≈ 220 tur. Szacunek kosztu przy założonych cenach: ≈ 0,09 USD (N=5), ≈ 0,18 USD
(N=10); realny koszt zależy od modelu (Drex Max / Haiku) — sprawdź po pierwszym przebiegu.
Smoke: `--runs 1 --only 1,3,M1`.

Status: harness zweryfikowany tylko offline (stub + fake knowledge, 0 USD) — pełnych
wyników jakościowych **brak**, czekają na przebieg właściciela.
