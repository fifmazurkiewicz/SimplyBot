# fix-knowledge-timeout — progress

P0: bot-core odpowiadał „nie mogę teraz tego sprawdzić” na pytania wiedzowe.

## Przyczyna (pomiary live, Ragger :8000, scope simplybot)
- `timings_ms` z `/v1/search`: bm25_knn 13–31 ms, rrf <1 ms, **drex 1,4–2,4 s**, **rerank 0,6–1,3 s**, total 1,9–3,8 s.
  Wolne są Drex (budżet właściciela po stronie Raggera 5 s) i rerank, nie BM25/kNN (4,1 s w UI to zimny start).
- bot-core `timeout_knowledge_s` = 3,0 s (wartość startowa ADR 0001 §5) → przekroczenie przy części zapytań.
- 8 zapytań `HttpKnowledgeClient`: budżet 3 s → 1× `unavailable`; budżet 6 s → 8× `ok`.

## Zmiana
- (v1) `timeout_knowledge_s` 3,0 → 6,0; **v2 (decyzja właściciela D-103):** budżet 2 s miękki (`budget_knowledge_s`, flaga `ragger_over_budget_ms`), twardy timeout wiedzy 15 s, tura 30 s, test: wolna wiedza → cytat + flaga. Poprzednie: (config, `HttpKnowledgeClient`, `.env.example`, ADR 0001 §5). Filler 700 ms (VA-06/R-11) bez zmian.
- Testy bez sieci: domyślny budżet ≥ 5 s i < budżet pierwszego zdania; wolna wiedza w budżecie → `filler`, potem `final`.

## Poza zakresem
- P2: `logging_redaction` zeruje `record.args` → psuje formatery uvicorn (`%s://%s:%d`, TypeError w access logu). Nietrywialne, osobna zmiana.
- Lokalny `.env` ma jawnie `BOT_CORE_TIMEOUT_KNOWLEDGE_S=3.0` — właściciel musi go zmienić na 6.0 i zrestartować bot-core.
