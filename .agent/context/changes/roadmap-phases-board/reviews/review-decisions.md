# Review decisions: roadmap-phases-board

## REV-001 — fałszywy sukces zapisu po błędzie POST

- Finding: `implementation-review.md` runda 1 / H1
- Severity: high
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: 400 nie może przełączać na localStorage ani oznaczać zapisu.
- Status: verified
- Follow-up: `docs/roadmap-phases.html` `doPersist`
- Evidence: `evidence.md`
- Re-evaluation trigger: n/d

## REV-002 — pierwsze otwarcie file:// bez danych

- Finding: runda 1 / H2
- Severity: high
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: spec wymaga trybu pliku.
- Status: verified
- Follow-up: osadzony JSON `#embedded-phases`
- Evidence: headless Chrome `file://` w `evidence.md`
- Re-evaluation trigger: n/d

## REV-003 — link powrotny do kanbanu

- Finding: runda 1 / M1
- Severity: medium
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: serwer musi serwować `roadmap-kanban.html`.
- Status: verified
- Follow-up: `GET /roadmap-kanban.html`
- Evidence: live HTTP w `evidence.md`
- Re-evaluation trigger: n/d

## REV-004 — limit rozmiaru i schemat POST /phases

- Finding: runda 1 / M2, M3
- Severity: medium
- Impact: security/correctness
- Decision: Fix now
- Owner: cursor
- Rationale: zapis kanonicznego JSON wymaga limitu i schematu briefu.
- Status: verified
- Follow-up: `validate_phases`, Content-Length
- Evidence: testy w `datasets/tests/test_roadmap_phases_server.py`
- Re-evaluation trigger: n/d
