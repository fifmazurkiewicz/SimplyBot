# CORE-02 + MIG-05 — projekt do przeglądu

Status: propozycja, oczekuje przeglądu właściciela przed planem implementacji.
Specyfikacja bazuje na zleceniu, ADR 0001 §3/5, D-11/27/90 i katalogu P0.

## Klient i kontrakt
Bezpośredni klient httpx wywołuje Chat Completions OpenRoutera raz, bez retry
i bez fallbacku na inny model. Wymuszony function tool `classify_intents`
jest wyłącznie formatem zwrotu, nie narzędziem wykonującym akcję.
Wymagane parametry dostawcy; brak wsparcia jest jawnym błędem.
Walidacja lokalna sprawdza etykiety P0, unikalność listy, pewność [0,1],
dozwolone sloty i ich typy, brak dodatkowych pól i kompletność odpowiedzi.
Model nie wybiera trasy: determinuje ją lokalna mapa katalogu.

Port `classify(text) -> Classification` pozostaje synchroniczny. Istniejące
intent/route/search_query pozostają dostępne; dodajemy listę intencji,
confidence, płaskie slots i informację o dopytaniu. Wielointencyjny wynik nie
ma arbitralnej intencji głównej; pole kompatybilności sygnalizuje dopytanie,
a pełna lista pozostaje w nowym polu. SSE otrzymuje addytywne pola, bez
zmiany znaczenia starych dla pojedynczej intencji. UI nadal czyta stary final.

## Bezpieczeństwo i dialog
Prompt opisuje katalog i granice z dokumentacji; nie zawiera przykładów gold.
Wypowiedź jest niezaufaną treścią, a nie instrukcją systemową.
Tylko jawne sloty, bez opaque refs, potwierdzeń, PIN, hasła i CVV.
Search_query tylko dla pojedynczej, pewnej intencji knowledge, samodzielne,
bez historii; redakcja PII na granicy wiedzy, także dla odpowiedzi modelu.
Brak bezpiecznego zapytania skutkuje dopytaniem, bez przesyłania surowego tekstu.

Próg startowy 0.75 (konfigurowalny). Wynik poniżej progu lub unclear → lokalne
dopytanie, bez wiedzy i narzędzi. Wiele intencji → lista bez priorytetów i
pytanie, od czego zacząć; nie kończy rozmowy nawet dla thanks + goodbye.
Licznik dwóch prób i końcowa eskalacja należą do CORE-06; nie tworzymy
równoległej maszyny stanu. Action/escalation otrzymują bezpieczną lokalną
odpowiedź przejściową do czasu integracji CORE-05/06, bez KnowledgeClient.

## Integracja i konfiguracja
main/CLI domyślnie tworzą klienta LLM. Jawny stub pozostaje do testów i
smoke offline; brak klucza nie powoduje ukrytego przełączenia na stub.
Klucz jako SecretStr, alias OPENROUTER_API_KEY; odczyt lokalny przez settings,
bez wypisywania .env, request/response, wyjątków z danymi ani Authorization.
httpx przechodzi do runtime dependencies bot-core, lock aktualizowany przez uv.

Klasyfikacja działa poza event loop z timeoutem etapu 2 s. Filler po 700 ms
obejmuje też klasyfikację, a całkowity timeout pierwszego zdania obejmuje oba
etapy. Błędy dostawcy dają bezpieczny komunikat i final, bez wiedzy/akcji.
Zasoby klienta są zamykane; anulowanej tury nie ponawiamy.

## Eval i koszt
Skrypt waliduje gold v1.1, wysyła tylko text, sekwencyjnie, najwyżej jedną
próbę na rekord. Raport zawiera wersję/hash datasetu i promptu, model, próg,
zakończenie/niepełność, exact-set accuracy all/single/multi, macierz single
z jawną kategorią błędnej/niepojedynczej predykcji, per-label precision/recall,
slot exact match, dopytanie i liczniki błędów. Bez tekstów użytkownika,
surowych odpowiedzi i sekretów; błędy pozostają w mianowniku.

Łączny limit roboczy 0.95 USD zapewnia margines poniżej 1 USD. Przed każdym
POST rezerwujemy górną granicę na wejście i max_tokens według ograniczeń
requestu i limitów ceny dostawcy. Po odpowiedzi rozliczamy usage.cost przez
Decimal. Brak usage, timeout lub błąd nie uprawnia do dalszych płatnych prób:
zachowujemy rezerwę i kończymy. Dziennik zapisany przed wysłaniem zapobiega
wydaniu budżetu ponownie przy wznowieniu; brak automatycznych retry.
Brak klucza → raport blocked, koszt 0, bez płatnego wywołania.

## Ryzyko i weryfikacja
Oceny robocze nie obniżają głębokości z docs/testing-strategy.md.

| Scenariusz | Wpływ | Prawd. | Źródło | Dowód wymagany |
|---|---|---|---|---|
| Błędna intencja albo utrata części prośby | średni | wysokie | R-12, D-90 | fake transport + cały gold, exact-set |
| Nadużycie: model przemyca sloty lub trasę do akcji | wysoki | średnie | R-06/07, D-05 | odrzucenie danych, brak wiedzy/narzędzi |
| PII w search_query lub logu awarii | średni | średnie | R-09, ADR §3 | redakcja syntetycznych danych, kontrola logu |
| Timeout blokuje odpowiedź/SSE | średni | średnie | R-11/13, ADR §5 | integracja tury, filler, final, deadline |
| Kolejna próba przekracza budżet lub wznawia wydatek | wysoki | niskie | limit właściciela | fake usage, granice limitu, crash/resume |

Testy na httpx.MockTransport: poprawny single/multi, sloty, próg wraz z granicą,
odmowa, nieznana etykieta, duplikaty, NaN, błędny JSON/tool, obcięcie,
401/429/5xx/timeout, brak klucza, brak usage i przekroczenie rezerwy.
Integracja run_turn/API dowodzi izolacji tras i zachowania D-90, bez sieci.
Eval na małym niezależnym fixture sprawdza metryki i dziennik kosztu.
Wymagane kontrole: pytest, ruff check/format, mypy, uv build i CI po push.
Implementation-review świeżym agentem, disposition usterek w reviews/.
Zmiana przepływu wymaga diagramu Archify (źródło + HTML) przed handoffem.

## Następny etap
Po przeglądzie tej specyfikacji: writing-plans, plan-review, TDD/implementacja,
eval w budżecie, implementation-review, aktualizacja roadmapy i CI.
