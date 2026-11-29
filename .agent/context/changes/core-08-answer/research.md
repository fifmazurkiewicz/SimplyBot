# Fakty
- router.dispatch ma TODO(CORE-02), nowe pola są w Classification.
- OpenRouterClient.complete wymusza tool classify_intents; można dodać nazwany tool odpowiedzi bez nowej biblioteki.
- Persona nie jest profilem bota (D-60/D-71). Katalog profili nie istnieje, profile_id celowo ignorowany w API do CORE-14. Użyć lokalnego domyślnego profilu promptu, bez metadanych persony.
- PromptSafeResult udostępnia for_prompt; data_for_code nie może wejść do LLM.
- KnowledgeClient zwraca Hit z doc_id/title/locator, bez URL. SSE zachowuje te odnośniki dokumentowe; nie wymyślać URL.
- Graft check: Permission denied również poza sandboxem, użyto dokumentacji i rg.
