# CORE-02 + MIG-05 — frame

## Problem i cel
Stub w `bot_core/classifier.py` rozpoznaje tylko formuły meta, a pozostałe
wypowiedzi kieruje do wiedzy. Nie realizuje katalogu P0, D-90 ani pomiaru R-12.
Właściciel zlecił zastąpienie go klasyfikatorem LLM za istniejącym interfejsem.

## Zakres i ograniczenia właściciela
- `feat/s1-classifier`, wyłącznie bieżący worktree; bez merge i force push.
- Bezpośredni OpenRouter przez httpx; bez langchain/crewai.
- `google/gemini-3.8-flash`; intencje, pewność, jawne sloty i search_query.
- Próg pewności i dopytanie; wiele intencji bez priorytetu (D-90).
- Nie zmieniać persona/, bank_client/, flows/ (własność cursora).
- Testy bez sieci; pomiar wszystkich 160 rekordów CORE-04 v1.1.
- Łączny koszt płatnych wywołań < 1 USD, rozliczany z usage OpenRoutera.
- Klucz wyłącznie lokalnie z OPENROUTER_API_KEY / .env; nigdy w logach.

## Akceptacja
Klasyfikator zastępuje stub w konfiguracji aplikacji; zachowuje port classify.
Niepewność, błędy dostawcy i wiele intencji nie uruchamiają wiedzy ani akcji.
Testy obejmują granice danych, timeout, injection i koszt; raport nie ukrywa
błędów ani niepełnej ewaluacji. Roadmapa i tablica odzwierciedlają dowody.
Brak klucza blokuje tylko płatny pomiar, nie implementację i testy.

## Założenia i granice
CORE-05/06 odpowiadają za docelowe flow i licznik dopytań. Ta zmiana nie
implementuje operacji bankowych ani nie nadaje modelowi prawa do commit.
Niepewność modelu to samoocena, a nie skalibrowane prawdopodobieństwo.
