# Research

- `HttpRaggerClient.search` scala wszystkie HTTP/timeouty jako `provider_response`.
- `_answer_from_knowledge` przenosi `SearchResult.error` do Debug.
- zewnętrzny `asyncio.wait_for` ustawia `timeout`, ale zwraca przed
  `set_ragger_response`, więc Debug nie dostaje kompletnego wyniku.
- `responder.unavailable` i `not_found_in_time` już są uczciwymi komunikatami.
- Graft pozostaje niedostępny; użyto celowanego `rg`.
