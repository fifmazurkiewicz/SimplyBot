# Evidence

## Live / reprodukcja

- Ragger UI API `:5175`: trace `d0c3f54d232c45deba6b22a8a101d881`, retrieve,
  bez abstain; ogólny dokument części VII w top 3.
- Własny bot-core `:18080`, `Settings(_env_file=None)`: trzy tury bez dotykania
  portów zastrzeżonych. „Nie.” → „Czy mogę pomóc w czymś jeszcze?”, final
  `end_conversation=false`.
- Retrieval w tym smoke nie przeszedł przez syntetyczne uwierzytelnienie proxy;
  Debug: `error=provider_response`, a nie `invalid_request`. Bezpośredni search UI
  był poprawny.

## Test red/green

Przed implementacją: 8 oczekiwanych porażek (2 zakres produktu, 2 krótkie
„nie”, 4 brak diagnostyki walidacji). Po naprawie P1 skupiony zestaw: 37 passed;
niezależny reviewer uruchomił dodatkowy probe `25 PLN` i 9 testów — pass.

| Test | Zachowanie | Regresja | Co powoduje fail |
|---|---|---|---|
| `test_general_tariff_with_rate_survives_when_product_document_only_refers_to_it[text/voice]` | ogólny TOiP z cytatem i zastrzeżeniem | produktowy odnośnik ukrywa stawkę | bezwarunkowe preferowanie doc produktu / brak wzorca „zagraniczny” |
| `test_short_no_after_an_answer_does_not_end_the_conversation[text/voice]` | rozmowa trwa, propozycja dalszej pomocy | „Nie.” jako goodbye/unclear | usunięcie deterministycznego kontekstu po odpowiedzi |
| `test_invalid_input_never_broadens_scope_or_sends_request` | lokalne odrzucenie ma kod | awaria mylona z walidacją | brak `error=invalid_request` |
| `test_blik_fee_request_uses_valid_bounds_and_reaches_http` | BLIK top_k=10 idzie po HTTP | fałszywa „baza niedostępna” lokalnie | zmiana grupy/query/top_k poza kontrakt |

## Weryfikacja

- `uv run ruff check .` — pass.
- `uv run ruff format --check .` — 482 pliki sformatowane.
- `uv run mypy services` — pass, 167 plików.
- `uv run pytest -q` — 905 passed, 2 skipped, 30 subtests; znane ostrzeżenia
  Starlette/httpx i niezarejestrowany marker live.
- `uv build --all-packages --out-dir /tmp/simplybot-km-dist` — 4 pakiety pass.
