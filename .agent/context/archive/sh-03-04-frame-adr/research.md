# Research — fakty dla ADR 0001

Data: 2026-11-28. Graft niedostępny; źródła czytane bezpośrednio.

## Stan SimplyBota (legacy)

- `simplybot/main.py` (548 linii): endpointy `/`, `/get_more_information`,
  `/summarize-conversation`, `/upload_documents`, `/documents/info`,
  `/generate-audio`, `/audio/{filename}`, `/chat-with-json`, `/files*`.
- Zależności: Poetry (`^3.10`) i rozjechany `requirements.txt` (langchain
  0.0.350 vs `^0.1.16`), crewai, qdrant-client, elevenlabs 0.2.26, streamlit.
- `simplybot/tests/*` to skrypty wołające żywe usługi, nie testy behawioralne.
- Z kodu zostaje idea „szukać w wiedzy czy dopytać” i kształt narzędzia
  `/get_more_information` (vision.md).

## Ragger (`~/dev/Ragger/docs`, tylko odczyt)

| Fakt | Źródło |
|---|---|
| `/search` zwraca fragmenty z cytatami, `/answer` odpowiedź; oba SSE | Ragger D-13 |
| API-01: `POST /search` (SSE: fragmenty po kolejnych etapach) + `trace_id`; OpenAPI jako kontrakt; status Planned | Ragger roadmap API-01 |
| Klucz API per aplikacja `X-API-Key`, przypisany do grup | Ragger D-12 |
| Klucze API (AUTH-06), grupy i ACL w UI oraz integracja SimplyBot są w **P1** Raggera | Ragger D-19, AUTH-06 |
| Zawężenie wyszukiwania parametrem `scope` (katalogi i grupy) | Ragger D-72 |
| Ragger ma router 4 klas: retrieve, decompose, clarify, refuse | Ragger D-91 |
| Próg Drex Max 0,75; 0 fragmentów po progu → „nie wiem” | Ragger D-77, D-80 |
| Historia: ostatnie 5 tur do przepisania pytania; pole `history` (wariant 1 w Ragger Q-26) w MVP Raggera jako API-09 | Ragger D-86, Q-26, roadmap API-09 |
| Langfuse w Raggerze loguje pełną treść bez maskowania | Ragger D-84, D-93 |
| SimplyBot używa `/search` jak wyszukiwarki; `/answer` tylko dla UI Raggera | Ragger D-75 |

## Wnioski dla kontraktu (do weryfikacji z Ragger SH-04)

1. Kształt odpowiedzi `/search` nieustalony → w bot-core interfejs + fake,
   pola oznaczone jako zakładane.
2. `/search` w SSE → klient czyta do zdarzenia końcowego; bot nie potrzebuje
   etapów pośrednich.
3. Router Raggera może zwrócić `clarify`/`refuse` zamiast fragmentów → klient
   musi to obsłużyć jako „brak dowodów”.
4. Pełna treść zapytań w Langfuse Raggera → bot-core redaguje PII w zapytaniu
   przed wysłaniem.
5. Klucze API w P1 Raggera vs RAG-02 w MVP SimplyBota → rozbieżność harmonogramu.
