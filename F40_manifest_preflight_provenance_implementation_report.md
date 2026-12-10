# F40 — Manifest, Approval-Gate, and Provenance Implementation Report

## Summary

Implemented the approval and reproducibility metadata gaps identified in F39. Required research decisions remain explicitly pending by default; the changes do not select checkpoints, approve demand, or approve seed values. Suite preflight now rejects pending or incomplete approvals before strategy handoffs or SUMO startup.

No tests were run. No SUMO, TraCI, checkpoint, training, evaluation, or pipeline execution occurred.

## Files changed

- [evaluation_suite_manifest.py](evaluation_suite_manifest.py) — Adds explicit checkpoint seed metadata, structured approval records, separate seed-policy fields, operational metadata versioning, and fail-closed approval validation.
- [sumo_session_backend.py](sumo_session_backend.py) — Captures per-hour session identity, Python/SUMO/TraCI version when available, source/framework identifiers when supplied, start/end timestamps, simulation-time boundaries, effective seeds, command arguments, process exit status, and cleanup status. Callable TraCI version APIs are not serialized as version strings.
- [evaluation_event_sinks.py](evaluation_event_sinks.py) — Adds runtime provenance to `strategy_summary.json` while preserving existing CSV schemas. Missing capture remains explicit; provenance-capture errors are recorded rather than presented as successful capture.
- [shared_evaluation_assembler.py](shared_evaluation_assembler.py) — Passes controller/checkpoint identity and the session-factory provenance provider into the event collector.
- [shared_evaluation_suite.py](shared_evaluation_suite.py) — Supplies each strategy's explicit checkpoint seed and effective seed-policy context to the prepared handoff/session metadata.
- [evaluation_suite_aggregator.py](evaluation_suite_aggregator.py) — Validates approval metadata on manifests that contain the new fields, including approved demand hash and seed-policy consistency, while retaining compatibility for historical manifests without approval metadata.
- [F17_F18_eight_controller_manifest_draft.json](F17_F18_eight_controller_manifest_draft.json) — Adds the new metadata structure in pending/null form; no checkpoint assignment, demand approval, or seed approval was added.
- [test_evaluation_suite_manifest.py](test_evaluation_suite_manifest.py) — Adds focused tests for pending approvals, explicit checkpoint seeds, approval mismatches, unsupported seed policy, and missing checkpoint-seed rejection.
- [test_evaluation_event_sinks.py](test_evaluation_event_sinks.py) — Adds focused tests for runtime provenance capture and explicit provider failure.
- [test_sumo_session_backend.py](test_sumo_session_backend.py) — Adds no-process provenance tests, including callable TraCI version handling.

## New metadata and validation

### Checkpoint metadata

Each DQN strategy plan and manifest entry has a separate `checkpoint_seed`. It is supplied explicitly and is never parsed from the filename. Operational preflight rejects a missing, Boolean, non-integer, or negative seed. Checkpoint path and SHA-256 validation remain in place, and the approval assignment must match the selected path, hash, and seed. Fixed-VSL strategies cannot carry checkpoint metadata.

### Explicit approvals

The manifest has separate `approval_metadata` records for `demand`, `checkpoints`, and `seed_policy`. Each requires `decision_status`, `approver`, `approval_date`, and `reference`; demand additionally records `approved_configuration_sha256`, and checkpoint approval records assignments for exactly the four DQN IDs. The seed approval records SUMO seed, solver seed, hourly SUMO reset policy, ramp-flow RNG policy, and replication policy.

Default records are `pending` with null decision provenance and no approved checkpoint assignments. Preflight requires approved status, a parseable ISO date, nonempty approver/reference, and exact agreement between approval values and the selected inputs. It does not supply defaults for owner decisions.

### Seed policy

SUMO seed, ramp-flow solver seed, `sumo_seed_reset_each_hour`, `ramp_flow_rng_independence_policy`, and `replication_policy` are separate fields. The current execution implementation supports the same SUMO seed at each hourly session and the documented independent-per-strategy generator policy; preflight requires the explicit plan and approval to agree with those implemented semantics. It does not choose or populate an approved seed value. A missing solver seed or seed-policy approval blocks operational preflight.

### Runtime provenance

The manifest records a pending runtime-provenance placeholder without fabricating runtime values. At execution, the session factory supplies session records to the event collector. The strategy summary captures controller/checkpoint identity, Python version, SUMO version from the live connection, TraCI version only when exposed as a string, framework/source identifiers when supplied, per-hour session identifier, UTC start/end timestamps, simulation-time boundaries, effective random seeds, command arguments, process exit code, and cleanup state. Unknown values remain null or explicitly unavailable.

## Backward compatibility

- Historical strategy CSV fields are unchanged; runtime provenance is an additive `strategy_summary.json` field.
- The suite manifest schema version remains unchanged; the additive `operational_metadata_version: 2` identifies the new metadata contract.
- Historical aggregate inputs without `approval_metadata` remain readable under the aggregator's legacy path. When the new field exists, it must be complete and approved.
- New operational suite preflight requires the new approvals and checkpoint seed metadata, so old drafts are not silently accepted for a new final evaluation.
- The F17/F18 draft remains blocked and visibly pending. No registry entry, demand file, checkpoint, dataset, historical report, or original SUMO input was changed by this implementation.

## Tests added, not executed

Focused mock-only tests were added or extended in the three test files listed above. They cover metadata defaults and checks, pending-approval rejection, checkpoint-seed requirements, seed-policy inconsistency, runtime provenance capture/error reporting, and avoiding false TraCI version values. Existing suite, event-sink, and session-backend tests remain relevant for regression coverage.

Syntax-only AST parsing passed for the six changed production modules and three changed test modules. I did not execute any test command, project script, or test import. Therefore there are no test pass counts to report.

Suggested focused commands for the owner to run later:

```powershell
python -m unittest -v test_evaluation_suite_manifest
python -m unittest -v test_evaluation_event_sinks
python -m unittest -v test_sumo_session_backend
python -m unittest -v test_shared_evaluation_suite test_shared_evaluation_assembler
python -m unittest -v test_evaluation_suite_aggregator test_evaluation_suite_report
```

## Remaining supervisor/research-owner decisions

1. Select and approve the demand/route configuration, its exact hash, and the supporting research decision.
2. Approve one exact checkpoint path, hash, and explicit training seed for each DQN family; Original DQN provenance remains unresolved in the prior records.
3. Approve SUMO and solver seed values, hourly seed-reset semantics, ramp-flow RNG policy, and replication policy.
4. Complete the existing checkpoint policy-verification phase for all four approved DQN checkpoints before any SUMO session can start.
5. Separately authorize the eventual evaluation execution.

No value for these decisions was invented or approved here. The suite remains blocked until the required approvals and selected inputs are supplied and pass preflight.
