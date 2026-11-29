# HttpKnowledgeClient skeleton Implementation Plan

> Native execution of owner-authorized pre-D work. No main merge.

**Goal:** Offline HTTP adapter ready to wire after Phase B.
**Architecture:** Inactive KnowledgeClient implementation with injected httpx.AsyncClient; runtime remains fake.
**Tech Stack:** existing Python/httpx/pydantic/pytest.
**Spec:** frame.md; owner phases plan.

- [ ] T1: failing MockTransport tests: JSON request and PII redaction/scope/top_k, mapping citation+trace; abstain/empty/clarify/refuse; 401/403/429/503/redirect and malformed payload/transport timeout; no retry/no log leakage.
- [ ] T2: minimal adapter, strict relevant fields, preserve response order and supplied scope; no startup/config wiring.
- [ ] T3: checks, independent review, docs/roadmap prepared status, own branch push + draft PR/CI; no main merge.

## Risk scenarios (docs/testing-strategy R-05/R-09/R-11, no depth reduction)
| Scenario/source | Impact | Likelihood | Evidence |
|---|---|---|---|
| PII sent in query, or scope silently widened; ADR §3/R-09/phase ACL | high | medium (new boundary) | real request observed via MockTransport, scope exact |
| Invalid/auth-failed search used as answer evidence; R-05 | medium | medium | unavailable and empty hits for error/status/schema |
| Abstain still produces citation/answer; R-05 | medium | medium | no_evidence even if fragments present |
| Slow/dead service retries or blocks indefinitely; R-11 | medium | medium | timeout passed, single request, unavailable |
| Fake/default changes before API key phaseB; phases D gate | high | low | existing startup/config tests + no runtime files changed |

Review focus: untrusted payload, NaN/invalid score, redirect credential forwarding, empty groups broadening, auth-header uncertainty. Manual live contract+key and E2E remain phase D/E after B.
