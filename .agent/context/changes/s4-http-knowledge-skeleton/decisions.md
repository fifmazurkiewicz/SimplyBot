# Decisions

1. Add inactive adapter in http_knowledge.py, keep fake selection and http startup refusal. This is pre-D preparation, not live integration or phase D completion. No new env variables until actual auth wiring confirmed in B.
2. Client injection follows existing HttpBankClient; caller later configures auth/base URL. No credentials accepted by adapter and no auth policy guessed. POST disables redirects, uses bounded timeout, JSON only and never retries.
3. Preserve source.label as Hit.locator, document score meaning belongs to Ragger; abstain/clarify/refuse produce no_evidence. Errors produce unavailable, never fake success or raw error body.
