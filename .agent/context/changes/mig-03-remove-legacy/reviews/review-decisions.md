# Review decisions — mig-03-remove-legacy

## IND-REV-01 — vision.md w czasie teraźniejszym o prototypie

- Finding: `reviews/independent-review.md` IND-REV-01
- Severity: medium
- Impact: plan fidelity / docs drift
- Decision: Fix now
- Owner: agent (cursor worktree)
- Rationale: żywa wizja nie może sugerować, że `legacy/` nadal jest w drzewie
- Status: verified
- Follow-up: `docs/vision.md` — czas przeszły + SHA
- Evidence: `docs/vision.md` po poprawce

## IND-REV-02 — MIG-05 po usunięciu langchain

- Finding: `reviews/independent-review.md` IND-REV-02
- Severity: medium
- Impact: roadmap accuracy
- Decision: Fix now
- Owner: agent (cursor worktree)
- Rationale: jedyny kod langchain/crewai był w `legacy/`; klient OpenRouter to CORE-02
- Status: verified
- Follow-up: MIG-05 Done w `docs/roadmap.md` + kanban
- Evidence: roadmap MIG-05 Done

## IND-REV-03 — brak commita

- Finding: `reviews/independent-review.md` IND-REV-03
- Severity: low
- Impact: operations
- Decision: Fix now
- Owner: agent
- Rationale: plan T6 wymaga commit + push
- Status: verified
- Follow-up: commit `c912272` + push; CI run 46292769851 success
- Evidence: `gh run watch 46292769851` — Gitleaks, Python, UI green
