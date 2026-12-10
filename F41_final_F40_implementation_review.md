# F41 — Final F40 Implementation Review

## Verdict: CHANGES REQUIRED

The F40 preflight closes the main execution gate: a new suite cannot pass preflight with pending approval records, missing DQN checkpoint seeds, mismatched selected checkpoint path/hash/seed, or an unapproved seed policy. However, the aggregator's validation is weaker than preflight, and several metadata type/provenance edge cases remain. These should be corrected before treating an F40-format suite manifest or its final report as approval-verified.

This was a read-only review. No tests were rerun, no files were modified, and no checkpoint, SUMO, TraCI, training, evaluation, or pipeline execution occurred.

## Evidence reviewed

- `F40_manifest_preflight_provenance_implementation_report.md`
- `evaluation_suite_manifest.py`
- `sumo_session_backend.py`
- `evaluation_event_sinks.py`
- `shared_evaluation_assembler.py`
- `shared_evaluation_suite.py`
- `evaluation_suite_aggregator.py`
- `evaluation_suite_report.py`
- `test_evaluation_suite_manifest.py`
- `test_evaluation_event_sinks.py`
- `test_sumo_session_backend.py`
- `F17_F18_eight_controller_manifest_draft.json`
- `F30_shared_evaluation_framework_readiness_audit.md` for the saved test-result context

## Findings

### 1. Execution preflight approval gate — effective, with type-validation gaps

`evaluation_suite_manifest.py::_validate_approval_metadata()` requires approved demand, checkpoint, and seed-policy records; nonempty approver/reference; an ISO-parsed date; a matching demand hash; exactly four DQN assignments; and matching selected checkpoint path, SHA-256, and explicit checkpoint seed. `preflight_suite()` separately rejects missing/invalid DQN checkpoint seeds before completing strategy preflight. The draft remains pending, and `shared_evaluation_suite.py::execute_evaluation_suite()` requires the manifest store's execution-ready state and verified policies. These are effective fail-closed controls for ordinary new-suite execution.

Two type checks are incomplete:

- The approved SUMO and solver seeds are compared with `!=`, without rejecting booleans. In Python, `True == 1`; therefore an approval value of `true` can match a configured integer seed of `1`.
- `replication_count` is compared numerically to `1` without rejecting booleans, so `true` can be accepted as count one if both plan and approval carry it.

These are malformed-metadata acceptance defects. They do not change the currently implemented simulation seed or replication loop, but make approval records less reliable. Add explicit `isinstance(value, int) and not isinstance(value, bool)` checks and test them.

`date.fromisoformat()` is used, but the code does not enforce the stated canonical `YYYY-MM-DD` representation with an exact format check. This is a lower-priority schema ambiguity; the aggregator does not parse the date at all.

### 2. Aggregator approval checks — confirmed incomplete validation

In `evaluation_suite_aggregator.py`, approval validation is conditional on `approval_metadata` being present. The validator does not use `operational_metadata_version` to decide whether approvals are mandatory. Thus, a manifest marked with operational metadata version 2 but missing the entire approval block can fall through the historical-manifest path.

When the block is present, the aggregator checks approved status and nonempty approver/date/reference, and compares the approved demand hash and seed policy. It does **not** require the checkpoint approval's `approved_assignments` to contain exactly the four DQN IDs, nor compare each approved path/hash/seed with that strategy's manifest record. It also does not validate approval dates in the aggregator. A completed-result aggregation could therefore accept absent or mismatched checkpoint approval assignments even though preflight originally enforced them.

Smallest correction: preserve historical compatibility for manifests with no operational metadata version, but for version 2 require the complete approval structure, validate canonical dates/types, and compare the four checkpoint approvals to their strategy path/hash/seed records. Add malformed/missing/mismatched approval tests at the aggregator boundary.

### 3. Checkpoint identity — preflight matching is correct; seed provenance remains declarative

Preflight compares the explicitly supplied seed in each selected strategy plan against the approved assignment and validates path/hash against the selected registry contract and checkpoint bytes. The seed is not inferred from a filename. Fixed-VSL entries reject checkpoint fields.

The code can verify that an owner-supplied seed assertion is consistently repeated; it cannot establish the training seed from checkpoint bytes without separate provenance evidence. That is an acknowledged evidence limit, not an implementation defect. Aggregation currently does not repeat the approved path/hash/seed assignment comparison, as noted above.

### 4. Runtime provenance — mostly additive, two accuracy risks

The path is connected: `shared_evaluation_suite.py` supplies controller/checkpoint/seed context; `shared_evaluation_assembler.py` passes it to `SumoSessionFactory` and gives the collector the factory provenance provider; `SumoSessionFactory.runtime_provenance()` collects hourly session records; `EvaluationEventCollector.finalize()` writes the result under `strategy_summary.json` and marks provider failure explicitly.

Confirmed metadata risks:

- In `SumoSession.runtime_provenance()`, `effective_random_seeds` is built with the actual `self.seed` first and then expanded with caller context. A conflicting context `sumo_seed` overrides the actual session seed in the recorded output. Reverse the merge order or reject mismatches so the actual session seed is authoritative.
- `session_ended_at_utc` is assigned in `close()`'s `finally` block, even when cleanup raises. The timestamp can mean “close/cleanup attempt ended,” not “session/process ended.” `cleanup_closed` and `process_exit_code` provide context, but the timestamp name can mislead. Rename or distinguish cleanup-attempt time from verified process/session end time.

Other behavior is handled reasonably: provider exceptions are recorded rather than silently treated as captured; absent runtime values stay null; callable TraCI `version` APIs are not stringified as version values. However, the aggregator does not require or cross-check runtime provenance against the strategy record. This is appropriate for optional runtime capture only if summaries clearly label it unavailable; it is insufficient if final reports are intended to certify exact checkpoint execution identity.

### 5. Backward compatibility

The additive summary metadata does not change CSV columns, and the report generator's inspected reads focus on validated aggregate outputs. Historical manifests without `approval_metadata` are intentionally accepted by the aggregator. The compatibility issue is that the aggregator does not distinguish those historical manifests from a v2 manifest whose approval block was accidentally removed. Use `operational_metadata_version` as the compatibility discriminator rather than removing legacy support.

The draft's approval values remain pending/null. No checkpoint selection or research approval is encoded.

### 6. Runtime and scientific behavior

The reviewed additions do not change the engine's schedule, `simulation_step()` count, controller selection, DQN architecture/state/reward/action behavior, demand inputs, routing rules, calibrator formulas, or VSL application. The session startup adds a caught `getVersion()` query for provenance; it does not call `simulationStep()`. Event finalization queries metadata after the run and catches provider errors. No route, flow, calibrator, network, checkpoint, or dataset changes were found among the F40 files listed in its report.

### 7. Tests and the reported 116 passing results

The three F40 test modules contain useful focused coverage for pending approvals, selected checkpoint seed matching, demand-hash mismatch, unsupported hourly reset policy, provider failure, provenance passthrough, and avoiding callable-version serialization. Gaps include malformed/Boolean seed values, Boolean replication count, canonical date format, missing v2 approval block, approval-assignment mismatch during aggregation, runtime seed precedence, cleanup-failure timestamp meaning, and runtime identity consistency.

The requested “116 passing unit-test results” are not preserved in the inspected F40 report or a local test-result artifact found by static search. F40's report says tests were not run; F30 records a different result of 192 tests. I therefore treat the 116 count as user-reported but cannot independently verify which command/modules it covers. I did not run tests again.

## Priority fixes

1. **High — Aggregator:** Require approvals for `operational_metadata_version >= 2`; validate the exact four approved checkpoint assignments against each strategy's path/hash/seed; validate approval dates and required types. Preserve the legacy path only for older manifests without the v2 marker.
2. **High — Preflight type strictness:** Reject Boolean SUMO seed, solver seed, and replication count values explicitly. Enforce canonical `YYYY-MM-DD` dates if that is the schema contract.
3. **Medium — Runtime seed authority:** Ensure recorded SUMO seed always comes from `SumoSession.seed`, rejecting or ignoring conflicting context values.
4. **Medium — Cleanup timestamps:** Distinguish a cleanup-attempt timestamp from a verified session/process end timestamp, especially on cleanup failure.
5. **Medium — Tests:** Add focused regression tests for each case above, including aggregator downgrade/mismatch and runtime metadata conflict cases.

## Conclusion

F40's execution preflight is materially safer and preserves the project’s pending decisions. It is not yet safe to treat aggregation as an approval-verification boundary, and runtime provenance can misstate the actual SUMO seed when context conflicts. Verdict: **CHANGES REQUIRED** before using F40 metadata to certify an approved final evaluation report.
