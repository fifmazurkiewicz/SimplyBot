# Frame — S4 adapter preparation

Owner steering 2026-11-29 and approved ~/dev/fazy_simplybot_ragger_search.md: S4 before broad S2; no main merges. Full phase D only after phase B API key. Before B, prepare HttpKnowledgeClient skeleton with offline tests. Current fake implements KnowledgeClient; no HTTP adapter. Success: reviewed adapter maps real documented Fragment→Hit, redacts outgoing query, respects supplied group scope, safely returns unavailable on transport/auth/schema failure, no retries; fake startup/default unchanged. No live Ragger/credentials/costs.
