# Evidence — F1 group upload

- `uv run --package bot-core pytest services/bot-core/tests/test_group_documents.py` → 5 passed
- `npm test -- --run GroupDocumentsView.test.tsx` → 3 passed
- Proxy: `POST /v1/documents` z `group_id=simplybot` + pole `files[]` (MockTransport)
- Live Ragger wymaga klucza API ze scope **write** (seed CLI często daje tylko `read`)
