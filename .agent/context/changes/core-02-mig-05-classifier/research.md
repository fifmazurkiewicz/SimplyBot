# CORE-02 + MIG-05 — research (2026-11-29)

## Zweryfikowane fakty repozytorium
- HEAD e0ccc3f3a1cf1b9b8c7504af2616a1449f803fee, czysty branch feat/s1-classifier.
- `Classification` ma intent, route, search_query; port to synchroniczne
  `classify(text: str) -> Classification`.
- `main.create_app()` konstruuje StubClassifier; `turns.run_turn()` wywołuje
  go bezpośrednio w event loop. Każda trasa poza meta obecnie wywołuje wiedzę.
- SSE final zawiera pojedyncze pole intent; UI i jego testy używają tego kontraktu.
- httpx jest w dev, nie w zależnościach runtime bot-core.
- `datasets/intents/README.md`: exact-set accuracy /160, single /150,
  multi /10, macierz tylko dla single, precision/recall per etykieta,
  slot exact match i jakość dopytania; bez few-shot z gold.
- docs/intents.md i ADR 0001 wymagają search_query bez PII i historii;
  tylko knowledge może korzystać z KnowledgeClient.
- docs/testing-strategy.md R-06/R-07/R-11/R-12/R-13 obowiązują; oceny robocze
  nie mogą obniżać głębokości testów.
- `npx -y @nanonets/graft check`: exit 126 Permission denied, także poza
  sandboxem. Orientacja przez precyzyjne rg i dokumentację, bez instalacji.

## Źródła zewnętrzne (oficjalne, odczyt 2026-11-29)
- https://openrouter.ai/docs/guides/features/structured-outputs — Chat
  Completions response_format=json_schema; zgodność zależy od endpointu.
- https://openrouter.ai/docs/cookbook/administration/usage-accounting —
  usage.cost to całkowity koszt; usage zwracane automatycznie. Dawne
  usage.include nie jest już potrzebne.
- https://openrouter.ai/google/gemini-3.8-flash — model istnieje; bieżące ceny
  nie są trwałą gwarancją kosztu. Eval musi ograniczać koszt kolejnej próby
  przed wysłaniem, a następnie rozliczać rzeczywiste usage.cost.

## Alternatywy
1. Wymuszony function tool z walidowanymi argumentami: spełnia MIG-05 i
   structured output jednym kontraktem; żadnego wykonania narzędzi bankowych.
2. response_format=json_schema: prosty klasyfikator; osobny port tool calling
   potrzebny, jeśli klient ma obsługiwać również przyszłe wywołania narzędzi.
3. LangChain/CrewAI: wykluczone poleceniem, niepotrzebne zależności.

## Niewiadome do weryfikacji w implementacji
Próg startowy 0.75 jest propozycją, wymaga pomiaru. Dostępność klucza nie
została sprawdzona; żadnego pliku z sekretami nie odczytano do kontekstu.
Budżet musi uwzględnić żądanie bez odpowiedzi/usage i wznowienie procesu.
