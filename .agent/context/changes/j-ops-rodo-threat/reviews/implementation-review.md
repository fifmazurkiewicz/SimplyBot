# Implementation review — j-ops-rodo-threat

- **Outcome:** **Approve** (po fix REV-001…004; pierwotnie Revise)
- **Base / scope:** working tree vs `origin/main` (merge-base `3eca263`); branch `feat/j-ops-rodo-threat` — **brak commitów** na branchu, całość w uncommitted/untracked.
- **Reviewer:** niezależna sesja review (implementation-review); bez osobnego subagenta — drugi przebieg w tej samej sesji.
- **Date:** 2026-12-09

## Acceptance criteria

| # | Kryterium | Werdykt |
|---|---|---|
| 1 | OPS-02: retencja 90/30 + Q-56, auto purge, admin export/delete, minimalizacja, testy expiry / cascade / izolacja eksportu | **Częściowo** — kod i testy głównie OK; auto-purge nie na ścieżce tur użytkownika (REV-002) |
| 2 | OPS-01: STRIDE/threat-model + ≥3 abuse testy | **Spełnione** |
| 3 | Bez CORE-17 / MCP; bez dual-provider w docs OPS | **Spełnione** (diff bot-core retention/admin + docs OPS) |
| 4 | D-108 w vision, roadmap OPS-01/02 Done, progress uczciwy | **Niespełnione** — roadmap/kanban Done, `progress.md` nadal „w toku” / puste checkboxy (REV-001) |

## Findings by severity

### High

#### REV-001 — Progress vs roadmap: przedwczesne Done / nieuczciwy progress

- **Where:** `.agent/context/changes/j-ops-rodo-threat/progress.md` (checklist niezaznaczona, „Implementacja … w toku”) vs `docs/roadmap.md` / `docs/roadmap-kanban.html` (OPS-01/02 **Done**) oraz plan task „implementation-review” jeszcze otwarty.
- **Impact:** plan fidelity / AC4; tablica pokazuje zamknięcie przed review i PR; operator nie wie, że zmiana nie jest zmergowana ani zcommitowana.
- **Fix:** Uczciwie zaktualizować `progress.md` (co zrobione / co zostało: review, commit, PR). Do czasu zamknięcia review+PR: OPS-01/02 → **In progress** w `docs/roadmap.md` i regeneracja kanbana **albo** jasny wpis w progress, że Done dotyczy tylko kodu lokalnego, a merge/PR = osobny krok (obecny stan tego nie mówi).

### Medium

#### REV-002 — Auto-purge nie uruchamia się na ścieżce tur użytkownika

- **Where:** `apply_retention` wywoływane w `routers/admin_conversations.py` (list/get/debug/recording/export/purge) oraz `routers/conversations.py` przy **create**; brak przy `get_open_conversation` / `POST …/turns`.
- **Impact:** privacy/RODO — rozmowa starsza niż TTL pozostaje dostępna i może przyjmować tury, dopóki ktoś nie utworzy nowej rozmowy ani admin nie trafi w endpoint z purge. Przy długim życiu procesu to osłabia „auto purge”.
- **Fix:** Wywołać `apply_retention` na wejściu do tury / `get_owned` (albo wspólny dependency), potem test: po postarzeniu `created_at` turn/get → 404 i brak w store.

### Low

#### REV-003 — TTL purge nie czyści `FlowStateStore`

- **Where:** `retention.apply_retention` / `ConversationStore.purge_expired` vs `_cascade_delete` (DELETE czyści flow).
- **Impact:** operacje — teoretyczne osierocone stany flow; praktycznie niski (flow TTL ~30 min ≪ 90 dni).
- **Fix:** W `apply_retention` (lub po `purge_expired`) czyścić flow dla usuniętych `conversation_id`, spójnie z DELETE.

#### REV-004 — D-72 w vision nadal „Przyjęta” bez oznaczenia supersesji

- **Where:** `docs/vision.md` D-72 vs D-108 („Częściowo zastępuje D-72”).
- **Impact:** dokumentacja decyzji — konflikt statusów dla retencji.
- **Fix:** Oznaczyć D-72 jako częściowo zastąpioną przez D-108 / Q-56 (konwencja jak przy innych decyzjach).

### Informational

- Focused pytest (reviewer): `test_ops02_retention.py` + `test_ops01_threat_abuse.py` + `test_admin_conversations.py` → **15 passed** (1.66 s).
- OPS-02 docs (`ops-rodo-retention.md`), Q-56, D-108, `.env.example`, api-reference — obecne; minimalizacja opisana.
- OPS-01 `docs/threat-model.md` STRIDE T-01…T-07 + 3 nowe abuse testy (vishing / poison Ragger / coerced consent).
- Zakres: brak zmian CORE-17 / MCP (CORE-17 nadal Planned); threat-model bez dual-provider.
- Magazyn RAM + brak commitów na branchu — ograniczenia procesu/PR, nie regresja logiki.
- Q-56 bez odpowiedzi właściciela — świadomie udokumentowane; D-108 prowizoryczne OK.

## Plan coverage

| Task planu | Stan w diff |
|---|---|
| Retention core | Tak (`retention.py`, store, settings) |
| Admin RODO API | Tak (delete / export / purge / wipe account) |
| Docs OPS-02 + Q-56 + D-108 + roadmap | Tak; status Done przedwczesny względem progress/review |
| OPS-01 threat + ≥3 abuse | Tak |
| Verify / review / PR | Review w toku; PR/commit brak |

## Test evidence

| Scenariusz (plan / R-17…R-19) | Pokrycie | Wynik |
|---|---|---|
| Purge TTL 90/30 | `test_purge_removes_expired…` | pass (reviewer) |
| Cascade delete | `test_delete_cascades…` | pass |
| Eksport bez cudzych | `test_export_excludes_other…` (+ auth 403) | pass |
| Abuse T-01…T-03 | `test_ops01_*` | pass |
| Purge przy turn użytkownika | brak | luka REV-002 |
| Eskalacja TTL osobno | brak dedykowanego | niskie ryzyko (orphan cleanup w `apply_retention`) |

`evidence.md` zgodne z lokalnym rerunem testów; nie weryfikowano CI na PR (brak push/commit).

## Security / privacy

- Endpointy RODO za `require_admin`; test 403 dla usera.
- Eksport filtruje po `owner_account_id`; eskalacje tylko dla wyeksportowanych id.
- Retencja konfigurowalna; `0` = wyłączenie TTL.
- Threat model + abuse łączą się z istniejącymi guardrails/consent.
- Luka: egzekucja TTL zależna od create/admin (REV-002).
- Eksport może zawierać `debug_trace` i nagranie base64 — świadome dla admin SAR; OK przy roli admin.

## Convention alignment

- Settings `BOT_CORE_*`, `.env.example`, docs PL — zgodne.
- Brak nowych zależności; magazyn RAM jak L-1.
- Konwencja statusów roadmap vs progress — złamana (REV-001).

## Outcome

**Revise** — zablokowane przez REV-001 (obowiązkowa spójność progress/roadmap) oraz REV-002 (egzekucja auto-purge). Po poprawkach: zaktualizować progress/evidence, ponowny focused pytest, krótki re-review diffu.
