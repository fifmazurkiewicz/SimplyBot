# Decyzje review integracji MB-02

## REV-I01 — prywatność wyszukiwania
- Finding: implementation-review.md
- Severity: medium
- Impact: privacy
- Decision: Fix now
- Owner: agent integrujący w zakresie autoryzacji właściciela
- Rationale: kontrakt wymaga maskowania audytu; tekst nie jest potrzebny w audycie
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — test_search_text_is_not_retained_in_audit

## REV-I02 — równoczesny commit
- Finding: implementation-review.md
- Severity: high
- Impact: correctness
- Decision: Fix now
- Owner: agent integrujący w zakresie autoryzacji właściciela
- Rationale: jedna zgoda musi skutkować jedną akcją
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — test_concurrent_commits_send_only_one_password_reset
