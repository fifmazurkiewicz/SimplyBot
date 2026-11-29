# Verified facts

- SimplyBot knowledge.py: async KnowledgeClient.search(query, groups, top_k, trace_id); Hit(doc_id,title,text,locator,score), SearchResult(ok/no_evidence/unavailable,ragger_trace_id). main selects fake, config.check_startup refuses http.
- Local Ragger docs/api/search.openapi.yaml, read 2026-11-29: JSON POST /v1/search, body query/scope.group_ids/top_k; response trace_id/query_class/abstain/results; Fragment source.label identifies citation, text/title/doc_id/score. JSON Accept supported.
- Ragger backend/src/ragger/auth/deps.py currently reads X-API-Key; approved phases plan describes Bearer. Phase B is in progress, so final credential header contract is not stable. No choice/change of header in this prep. Injected httpx.AsyncClient owns base URL/auth outside adapter; phase D must configure it after B.
- httpx and pydantic already installed. Existing bank client uses injected async client; tests use MockTransport/offline guard.
- Existing turns _safe_search_query redacts PII; adapter also redacts at outbound boundary so direct use cannot bypass it.
