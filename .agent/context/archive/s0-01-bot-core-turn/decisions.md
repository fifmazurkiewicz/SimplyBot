# Decisions — s0-01-bot-core-turn

| Wybór | Dlaczego | Odrzucone |
|---|---|---|
| SSE przez wbudowane `EventSourceResponse` | zero nowych zależności | `sse-starlette` |
| Telemetria FastAPI jawnie `auto_configure=False` | AGENTS.md: monitoring tylko po decyzji, bez nieoczekiwanego wysyłania | domyślne zachowanie zależne od env |
| Stub klasyfikatora regułowy (powitanie/podziękowanie/pożegnanie → `meta`, reszta → `knowledge` z `search_query` = wypowiedź) | S0 ma dowieść przepływu, nie jakości; CORE-02 (S1) podmienia go za tym samym interfejsem | LLM już w S0 |
| `FakeKnowledgeClient` z fixture'em JSON w pakiecie (fikcyjna taryfa), dopasowanie po wspólnych słowach | D-85; deterministyczne testy | wektorowe wyszukiwanie w fake |
| Odpowiedź z szablonu (pierwsze zdanie fragmentu + „Źródło: tytuł”) | S0 bez LLM; CORE-08 w S1 | — |
| Magazyn rozmów w pamięci procesu | skeleton; trwałość i własność rozmowy w S2 (CORE-12/14) | SQLite już teraz |
| Zależności (`get_settings`, `get_knowledge_client`, `get_store`) przez FastAPI `Depends` | testy podmieniają fake'i bez mocków wewnętrznych | globalny singleton |
| Start poza `local`/`test` → błąd konfiguracji | D-83: tryb deweloperski bez kont tylko lokalnie | ostrzeżenie w logu |
| CLI w procesie (`bot-core-chat`), bez HTTP | brak nowej zależności runtime (httpx jest tylko dev) | klient HTTP |
