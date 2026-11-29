# Decyzje / specyfikacja
Zaakceptowane przez koordynatora zgodnie z poleceniem właściciela.
1. Minimalny generator na istniejącym OpenRouterClient, wymuszony tool answer_knowledge. Alternatywy: szablon nie spełnia CORE-08; nowy SDK zbędny.
2. Kontrakt odpowiedzi: zdania, indeksy źródeł; indeksy poza wynikami odrzucane. Cytowanie buduje kod, nie LLM. Bez źródła lub bez zdań → „nie wiem”. Awaria → komunikat techniczny.
3. Domyślny lokalny profil bota; brak dowolnych promptów od klienta, brak persony w LLM. Wyniki bankowe wyłącznie PromptSafeResult.for_prompt.
4. Q-48: rekomendacja zachować D-71, nie czytać pełnego IBAN. Bez rozszerzania A-14.
5. Redakcja PII na granicy OpenRouter oraz tolerancja znanych, nadmiarowych slotów, bez tolerowania nieznanych pól.
