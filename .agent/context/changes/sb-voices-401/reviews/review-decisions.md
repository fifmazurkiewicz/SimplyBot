# Decyzje review

## REV-01 — Brak testu autorytatywnego 401 bot-core

- Finding: `implementation-review.md#ustalenia`
- Severity: medium
- Impact: correctness / plan fidelity
- Decision: Fix now
- Owner: implementer
- Rationale: Granica między pomocniczym 401 gatewaya a autorytatywnym 401 bot-core
  jest głównym kryterium zmiany i musi być chroniona w obu kierunkach.
- Status: verified
- Follow-up: `../progress.md`
- Evidence: `../evidence.md#tabela-regresji`

