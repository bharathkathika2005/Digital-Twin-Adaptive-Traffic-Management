# F56 — Operational manifest lifecycle

## Supported workflow

The workflow has two distinct manifest roles:

1. **Approval/preflight input manifest.** Construct an `EvaluationSuitePlan` only after the owner decisions and active checkpoint assignments are explicitly supplied. `SuiteManifestStore.create(plan)` writes the initial runtime-shaped manifest with status `pending`. That initial serialization intentionally has no payload/configuration hash enrichment or resolved dataset-source identity yet. `preflight_suite(plan, store)` validates approvals, current input files, payload provenance, schedule/configuration, checkpoint hashes and output isolation. A successful preflight persists status `preflight_passed` and enriches the manifest with those measured provenance records. A failed preflight persists `blocked` and cannot be reused as a successful input.

2. **Fresh runtime suite.** Read the successfully preflighted JSON manifest and call `prepare_evaluation_suite_from_manifest(...)`. This API requires an explicitly new suite ID, suite root, session output base, all eight strategy output roots and all eight run IDs. It converts the enriched approval input, carries its payload hash, configuration hashes, effective dataset configuration and dataset source identity as expected provenance, rebases only the run/output identifiers, and calls the existing `prepare_evaluation_suite()` path. The normal exclusive `SuiteManifestStore.create()` then refuses an existing suite root, and normal preflight rechecks the current files and compares measured provenance with the approval-input pins before handoff construction.

The input manifest is a provenance/approval record, not the runtime manifest for the new attempt. The new runtime manifest is created under the explicitly supplied fresh root and records its own status transitions. No prior root or output is reused or overwritten.

## Validation and safety

- `evaluation_suite_plan_from_manifest()` accepts schema version 1 with operational metadata version 2 and requires complete approval records, selected checkpoint assignments, demand/configuration hashes and preflight-enriched provenance. Candidate-only, pending, incomplete, or inconsistent documents remain rejected.
- The parser performs no filesystem writes and does not load checkpoints. It carries expected provenance values on the typed plan.
- `preflight_suite()` remains authoritative for approval validation and actual-file checks. It checks the payload hash before processing, revalidates payload/configuration provenance, verifies that the effective dataset configuration and source identity match the approved baseline, checks the configuration hashes, and revalidates demand and checkpoint content through existing code.
- Direct `EvaluationSuitePlan` construction remains supported. The new expected-provenance fields are optional and default to `None`; ordinary direct plans retain their existing behavior and initial manifest shape.
- `prepare_evaluation_suite_from_manifest()` prepares handoffs only. It does not load checkpoint weights or start SUMO. Execution remains separately gated by `execute_evaluation_suite(..., allow_execution=True)`.

## Public API

```python
prepare_evaluation_suite_from_manifest(
    manifest,
    suite_id=...,                 # new runtime suite identifier
    suite_root=...,                # fresh path; must not exist
    session_output_base=...,       # fresh path
    strategy_output_roots={...},   # exact eight strategy IDs
    run_ids={...},                 # exact eight strategy IDs
    traffic_group_calculator=...,
)
```

This calls `evaluation_suite_plan_from_manifest()` and then `prepare_evaluation_suite()` with the rebased typed plan. The usual manifest creation, preflight, collision checks, provenance revalidation and handoff checks are preserved.
