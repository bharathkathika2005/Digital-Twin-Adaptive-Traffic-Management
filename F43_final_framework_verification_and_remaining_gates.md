# F43 — Final Framework Verification and Remaining Gates

## Verdict

**Framework code: READY WITH A MINOR TEST-MAINTENANCE ISSUE.** The F42 changes address the four findings from F41 in the inspected source and add corresponding regression tests. The user-reported test results align with the current test files' unique test-method counts.

**Research approval: PENDING. Runtime evaluation: NOT READY.** The demand route, four checkpoint assignments, and seed policy remain unapproved. No real eight-controller evaluation is authorized by this review.

## Test evidence

The following results are **manually reported by the user**; Codex did not run these tests:

| Module | User-reported result | Static file check |
|---|---:|---:|
| `test_evaluation_suite_manifest` | 21 passed | File exists; 21 unique test methods |
| `test_evaluation_suite_aggregator` | 18 passed | File exists; 19 declarations, 18 unique test methods because one method name is duplicated |
| `test_sumo_session_backend` | 41 passed, 1 skipped | File exists; 42 unique test methods |
| `test_evaluation_event_sinks` | 21 passed | File exists; 21 unique test methods |
| `test_shared_evaluation_suite` | 6 passed | File exists; 6 unique test methods |
| `test_shared_evaluation_assembler` | 15 passed | File exists; 15 unique test methods |
| `test_evaluation_suite_report` | 9 passed | File exists; 9 unique test methods |
| **Total** | **131 passed, 0 failed, 1 skipped** | **132 unique test methods** |

The one reported skip is the Windows symbolic-link permission case. The aggregator test module contains two definitions named `test_v2_checkpoint_file_hash_is_rechecked_against_bytes`; Python unittest discovery uses the latter definition, so the module exposes 18 unique methods, consistent with the reported 18 passes. The duplicate declaration is redundant maintenance noise, not an uncovered second test.

## F41 findings reviewed against F42

1. **Operational-v2 approval bypass:** Addressed in `evaluation_suite_aggregator.py`. Version 2 requires approval metadata; v2-only fields without a version are rejected; legacy manifests with no v2 marker/fields retain the legacy path. Regression coverage checks missing/null/malformed approval structures, downgrade detection, and legacy compatibility.
2. **Checkpoint assignment mismatch:** Addressed. Aggregation requires exactly the four DQN IDs and checks approved path against the strategy record, approved hash against both strategy metadata and checkpoint bytes, explicit seed against strategy seed, and duplicate paths/hashes. Regression tests cover path/hash/seed changes, changed file bytes, missing/unexpected assignments, duplicate assignments, and duplicate JSON keys.
3. **Boolean/non-integer metadata:** Addressed across preflight and aggregation for seeds, schedule counts, summary counts, and replication count. Approval dates require canonical `YYYY-MM-DD`. Regression tests cover Boolean seeds/counts, fractional integer forms, and noncanonical date rejection.
4. **Runtime provenance accuracy:** Addressed in `sumo_session_backend.py`. The effective SUMO seed is taken from the actual command's `--seed`, checked against session configuration, and recorded as null when not established. Context cannot overwrite it; solver seed stays separate. Cleanup-attempt end time is separate from verified session end time. Regression tests cover context mismatch, unavailable seed, command mismatch without process launch, and cleanup failure timestamp semantics.

Static inspection found no remaining obvious code-level blocker in these F40–F42 approval/provenance changes. This is not a runtime assurance claim: the project has not yet run an authorized full evaluation, and the passing test evidence above is user-reported.

## Readiness separation

| Area | Status | Remaining condition |
|---|---|---|
| Approval/preflight implementation | Ready, subject to ordinary maintenance | Keep the v2 approval gate and checkpoint byte checks intact. |
| Test evidence | User-reported pass; not rerun here | Duplicate aggregator test declaration can be removed in a small maintenance change. |
| S_NE1 demand route | Pending research decision | Supervisor/research owner must decide whether original route semantics are required or an alternative is scientifically acceptable. |
| Four DQN checkpoint assignments | Pending | Approve exact file, SHA-256, and training seed for each family; Original DQN provenance requires resolution. |
| SUMO/solver seed protocol | Pending | Approve SUMO seed, hourly reset behavior, solver RNG seed/independence policy, and replication policy. |
| Runtime evaluation | Not ready / not authorized | After decisions, run final preflight and checkpoint policy verification, then obtain explicit execution authorization. |

## Next action without supervisor approval

Remove the duplicate `test_v2_checkpoint_file_hash_is_rechecked_against_bytes` definition from `test_evaluation_suite_aggregator.py` in a separate small maintenance change. This does not resolve or alter any research approval and does not authorize SUMO execution.

## Safety

This review only read reports, source, and test declarations. No tests, SUMO, TraCI, checkpoint loading, inference, training, evaluation, or pipeline commands were run. No files other than this F43 report were modified.
