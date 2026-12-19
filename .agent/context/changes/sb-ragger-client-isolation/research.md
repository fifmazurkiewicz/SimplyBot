# Research

- `http_knowledge.py` wykonuje `POST /v1/search` i mapuje odpowiedź na `SearchResult`.
- `group_documents.py` wykonuje upload/list/detail/job, częściowo przez
  `ragger_upload.py`, i mapuje błędy na `GroupDocumentsError`.
- `main.py` tworzy osobne obiekty klienta wiedzy i dokumentów nad tymi samymi
  transportami HTTP.
- `docs/testing-strategy.md`: integracja API/MockTransport jest właściwym poziomem;
  mapa ryzyk właściciela pozostaje niepotwierdzona.
- Graft był niedostępny: `Permission denied`; orientację wykonano celowanym `rg`.
