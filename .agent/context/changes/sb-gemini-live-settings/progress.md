# SB-gemini-live-settings — progress

- Branch: `feat/sb-gemini-live-settings` (base `origin/main` d9cf9ea). Decision: D-127 (`docs/vision.md`).
- Graft MCP unavailable (connection closed); focused `rg` used.
- Facts source: Gemini Live docs (aistudio.google.com/docs/live-api/capabilities, /models/gemini-4-live,
  /ephemeral-tokens), read 2026-12-21 via a fetch subagent; parts of the capabilities page were a
  summary, not verbatim.

## Owner decision on risk ratings (2026-12-21)

The owner decided **skip** for the risk assessment (impact/likelihood) of this change. The ratings below
were **not confirmed or corrected** by the owner and remain an unconfirmed proposal; they must not be used
to lower test depth. Re-evaluate if this area (Gemini Live session config) changes again or fails in use.

## Failure scenarios (ratings are a proposal; owner has NOT confirmed — see decision above)

| ID | Scenario | Impact | Likelihood | Verification |
|---|---|---|---|---|
| LS-1 | **Abuse:** client swaps model/instruction/tools or sends unknown voice/values to change what the bot may say | high | medium | pytest: 422 + no token minted; vitest: payload keys; e2e: server rejects |
| LS-2 | Wrong/unsupported option (affective dialog, proactive off, temperature) makes Gemini reject the session → no calls | high | medium | pytest: capability gating per model; admin UI disabled |
| LS-3 | `pl-PL` not accepted by the API → all Live calls fail | high | medium (not in docs) | kill switch `GEMINI_LIVE_LANGUAGE=`; **not verified live** (needs paid smoke) |
| LS-4 | One user's settings leak to / overwrite another's | medium | low | pytest: per-account isolation + reset |
| LS-5 | Corrupt/obsolete stored settings break loading | medium | low | pytest: fallback to defaults |

## Evidence

- pytest services/bot-core: full suite passes (see PR); 25 new tests in `test_gemini_live_settings.py`.
- vitest 208 pass; biome (only pre-existing warnings); tsc clean; Playwright e2e 21 pass (system Chrome via
  `E2E_CHROMIUM_PATH`, bundled browser not installed).

## Not verified

- Real Gemini Live session with the new config (no `GEMINI_API_KEY`; paid). Voice names, `pl-PL`,
  `silenceDurationMs`, sensitivity enums rest on documentation only.
- Affective dialog / proactive audio / temperature are inert on `gemini-4-live` by design.
- Independent review not available: second pass done by the same session.
