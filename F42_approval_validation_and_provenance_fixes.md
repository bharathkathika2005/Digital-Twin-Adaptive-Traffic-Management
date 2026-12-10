# F42 — Approval Validation and Provenance Fixes

## Status

F42 changes have been implemented and statically reviewed. The regression tests were added but **not executed**, as required. Therefore these changes are not claimed as test-verified; run the focused commands below before relying on them.

No approval values, checkpoint assignments, route decisions, or seed choices were supplied or changed. No SUMO/TraCI, checkpoint, training, evaluation, or pipeline execution occurred.

## Files changed

- `evaluation_suite_aggregator.py`
- `evaluation_suite_manifest.py`
- `sumo_session_backend.py`
- `test_evaluation_suite_aggregator.py`
- `test_evaluation_suite_manifest.py`
- `test_sumo_session_backend.py`
- `F42_approval_validation_and_provenance_fixes.md`

## Fixes implemented

### Operational-v2 approval enforcement

The aggregator now recognizes `operational_metadata_version: 2` and requires complete approved metadata for demand, checkpoint assignments, and seed policy. Missing, null, malformed, unsupported, or incomplete v2 approval blocks aggregation. If the version field is absent but v2-only fields are present—including approval metadata, seed policy, runtime provenance, or strategy checkpoint seeds—the manifest is rejected rather than treated as legacy. Historical manifests with neither the v2 version nor v2-only fields retain the legacy validation path.

The aggregator rejects duplicate JSON object keys while reading manifests and summaries so repeated checkpoint assignment keys cannot be silently collapsed by JSON parsing.

### Checkpoint assignment verification

For each of the four DQN IDs, aggregation now requires exactly one approved assignment and checks:

- Approved path resolves to the strategy-record path.
- Approved SHA-256 matches the strategy record and the current checkpoint file bytes.
- Approved seed is an explicit nonnegative integer and matches the strategy's explicit `checkpoint_seed`.
- Assignment keys contain exactly the four expected DQN IDs.
- Reused checkpoint paths or hashes across assignments are rejected.

No seed is inferred from a filename. Fixed-VSL strategies remain outside the checkpoint assignment set.

### Strict integer validation

Manifest metadata validation rejects booleans and non-integer values for SUMO seed, solver seed, checkpoint seed, schedule integer fields, completed summary counts, and replication count. CSV integer parsing accepts integer strings emitted by the schema but rejects booleans, fractional forms, and negative values. The plan and approval seed/count fields are checked independently so `true` cannot pass as integer `1`.

Approval dates now require canonical `YYYY-MM-DD` form in both preflight and aggregation.

### Effective SUMO seed and cleanup timestamps

`SumoSession.start()` captures the seed from the exact `--seed` argument in the command it will pass to the process and verifies it matches the session configuration before process launch. Missing, duplicate, malformed, or mismatched command seed arguments fail before SUMO is launched. Session provenance records this captured value as `effective_random_seeds.sumo_seed`; planned/context values cannot override it. Before a session starts or if the effective seed is unavailable, the recorded value remains `null`. The ramp-flow solver seed remains a separate context value.

`session_ended_at_utc` is now populated only after cleanup succeeds. `cleanup_attempt_ended_at_utc` records the end of a cleanup attempt, including failed attempts, so a failed cleanup is not mislabeled as a completed session end.

## Regression tests added

- `test_evaluation_suite_aggregator.py`: v2 approval block presence and structure; genuine legacy acceptance versus v2 downgrade rejection; approved checkpoint path/hash/seed matching; actual checkpoint-byte hash check; missing, unexpected, duplicate-key, and duplicate-file assignments; Boolean seed/count rejection; strict integer parsing; and valid v2 metadata acceptance.
- `test_evaluation_suite_manifest.py`: Boolean SUMO/solver seeds, Boolean replication count, and noncanonical approval date rejection, in addition to existing selected checkpoint seed and approval checks.
- `test_sumo_session_backend.py`: actual command seed takes precedence over conflicting context; unavailable pre-start seed remains null; command/session seed mismatch is rejected without process launch; and failed cleanup records an attempt timestamp without claiming session end.

Static AST parsing passed for the six changed Python source/test files. No unit tests were run and no test pass count is available for F42.

## Exact focused commands for later verification

```powershell
python -m unittest -v test_evaluation_suite_manifest test_evaluation_suite_aggregator test_sumo_session_backend
python -m unittest -v test_shared_evaluation_suite test_shared_evaluation_assembler test_evaluation_event_sinks
```

These are mock/unit tests; do not include a SUMO run or full pipeline command.

## Remaining risks and decisions

1. Tests have not been executed. Test outcomes may reveal fixture or integration issues that static parsing cannot detect.
2. Aggregation verifies current checkpoint bytes against the approved hash; it does not establish the historical training seed from model contents. That remains an owner-supplied provenance assertion.
3. The manifest still contains pending research decisions by design. Final evaluation remains blocked until the research owner approves demand/route and seed policy and approves exact checkpoint assignments.
4. SUMO/TraCI version availability and process-cleanup evidence require future authorized runtime capture; this task did not validate those against a live installation.

The changes address the F41 findings in source, but they should be considered verified only after the listed unit tests pass. No demand, controller, DQN, calibrator, or timing behavior was intentionally changed.
