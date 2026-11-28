# Zweryfikowane fakty

- Rebase bez konfliktów na 89dd656, Python >=3.12,<3.13, uv workspace.
- Root pytest miał tylko services (dwa testy /health); mypy strict obejmuje services.
- PyYAML nie było w root dev. Brak docs/testing-strategy.md i workflow CI w bazie.
- ADR §2 ma trasy action/knowledge/meta/escalation; §3 i D-84 ograniczają wiedzę
  do knowledge; D-85 wymaga FakeKnowledgeClient w MVP.
- ADR §4: opaque refs, prepare/commit, kolejna tura i pełne pytanie, confirmation_id
  poza LLM, status niepewnej operacji bez retry, A-26/A-27 atomowe.
- D-28: persona jest stanem mock-banku, brak weryfikacji dzwoniącego;
  sesja konta SimplyBota to odrębne uwierzytelnienie (ADR §2).
- Graft runtime niedostępny (Permission denied); orientacja przez targeted rg.
