# Progress

Status: implementation, pre-D only. Branch codex/s4-http-knowledge-skeleton from main44b9022. PhaseB pending. T1 red → T2 green → T3 review/CI. Canonical execution record.

- 2026-11-29 T1/T2 done: 24 tests green offline (MockTransport). Fixed spoken-password redaction in `redact_for_search`. bot-core 229 passed, ruff/mypy clean. Fake stays default; `http` still refused at startup until Phase B. T3: draft PR + CI.
- 2026-11-30 Faza D: `knowledge_client=http` aktywny (RAGGER_BASE_URL, RAGGER_API_KEY → Bearer, https wymagane w production), factory w `create_app`, klient zamykany w lifespan. Testy offline (MockTransport, marker QA24synth) w test_ragger_wiring.py i test_bot_core_settings.py. Fake nadal domyślny.
