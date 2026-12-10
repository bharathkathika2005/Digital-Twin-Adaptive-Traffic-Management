# F48 — Final Eight-Controller Evaluation Execution Checklist

## Status and boundaries

This is a future-run checklist, not execution authorization. Current reports state that the framework mechanisms are implemented, but demand-route approval, all four DQN checkpoint assignments, and the seed/replication policy remain pending. The final evaluation is **not ready to execute** until those decisions are recorded and pass fail-closed preflight. Do not treat F35/F46/F47 proposals as approvals.

## A. Work possible now, without supervisor approval

- Keep the F17/F18 draft blocked; do not fill pending approval fields with proposed values.
- Preserve existing evidence and historical outputs.
- Prepare this checklist and review the existing interfaces: `prepare_evaluation_suite()`, `preflight_suite()`, `verify_suite_inference_policies()`, `execute_evaluation_suite(..., allow_execution=False)`, `aggregate_evaluation_suite()`, and the final report generator.
- No route, checkpoint, seed, replication count, output root, or runtime authorization is selected by this checklist.

## B. Ordered execution checklist

### 1. Obtain and record research-owner approvals

Collect written decisions and supporting references for:

- **Demand and route:** identify the exact approved demand artifact/version and SHA-256; state whether the original S_NE1 route must be preserved or an exact alternative is approved. Decide whether the S_NE11 calibrator interaction requires model-owner review, and specify any recalibration or validation required.
- **Four DQN assignments:** approve one exact checkpoint path, SHA-256, family/model contract, and explicit training seed for Original, Improved, Stability-aware, and Adaptive-congestion. Resolve Original DQN reward-version/provenance ambiguity. A filename does not establish seed or checkpoint identity.
- **Reproducibility policy:** approve the SUMO seed (28815 is only the current candidate), whether it resets to the same value for every hourly SUMO session, a separate integer ramp-flow solver seed and independence policy, and one-run versus multiple paired replications.
- **Runtime authorization:** reserve a separate explicit authorization for actual full-suite execution after all preparation gates pass.

**Verify recording:** operational manifest v2 approval records must include approved status, approver, canonical approval date, reference, and values that exactly match the selected demand, checkpoint assignments, and seed policy. The approval blocks must not be null, pending, incomplete, or inconsistent.

### 2. Validate the approved demand and dataset inputs

- Confirm the prepared dataset payload exists and passes the existing provenance/configuration validation. Record dataset identity, payload hash, source/configuration provenance, and the approved label/detector inputs. Preserve labels as separately sourced; do not infer them from detector timestamps.
- Resolve the selected SUMO configuration and all referenced network, flow, route-distribution, vehicle-type, calibrator, restriction, and detector files. Record exact paths and hashes.
- Verify the approved flow selection is explicit and unambiguous. If using an override, verify its hash and that the run-local configuration replaces exactly one original flow entry while preserving every other input and its ordering. Do not alter the original `.sumocfg` or source XML.
- Perform static XML, edge connectivity, and vehicle-permission checks for the approved route. A static pass is necessary but is not runtime validation.
- Complete the separately approved shared-session route validation, if required by the research decision. If it fails or does not generate the target vehicle needed to evaluate the route, stop and report inconclusive/failure; do not substitute a route.

### 3. Verify and approve checkpoint files

For each approved DQN assignment:

- Resolve exactly one regular file at the approved path; recalculate SHA-256 and compare with the approval and manifest.
- Confirm explicit training seed and family/reward contract against provenance evidence; never parse the seed from a filename.
- Confirm tensor/state-dictionary compatibility with the corresponding family architecture. Existing F21 compatibility evidence applies only to the exact three seed-123 files it checked; it does not transfer to other files such as proposed seed-42 checkpoints. Any newly selected checkpoint requires its own separately authorized safe compatibility verification before evaluation.
- Record the verification method/result and exact file hash. Stop on mismatch, ambiguity, missing provenance, or compatibility failure. Never auto-discover, substitute, or silently skip a checkpoint.

### 4. Finalize the approved seed and replication protocol

- Record SUMO seed, per-hour reset policy, solver seed, solver RNG independence policy, replication count/seed roster, and pairing policy as separate manifest fields.
- Keep each checkpoint's training seed distinct from the SUMO and solver seeds.
- If choosing multiple replications, predeclare the seed roster and matching policy across all eight controllers before execution. The current suite/aggregator contract is one suite; confirm that the approved replication plan is represented as distinct isolated suites and that reporting will retain replication-level results before making multi-replication claims.
- State results as paired by initial seed where applicable. Same seed does not promise identical random-number consumption or identical traffic trajectories once actions change traffic states.

### 5. Build the operational manifest and isolate outputs

- Create a new operational manifest after approval decisions, leaving the blocked F17/F18 draft untouched.
- Include exactly the canonical eight unique strategy IDs, their types and fixed speeds/checkpoint assignments, common prepared payload/dataset/configuration/demand identities, SUMO version, production schedule, seed policy, approval records, and separate run IDs/output roots.
- Use fresh unique output roots for each strategy and a dedicated suite/comparison directory. Check that all roots and derived report paths are absent, do not overlap protected inputs, and do not collide with any historical output. Do not clear or reuse partial runs.
- Check input hashes again immediately before preflight/execution.

### 6. Run suite-wide preflight and policy verification

- Run the F7/F40 fail-closed preflight through the current suite preparation interface. It must validate the full eight-strategy set, input provenance and hashes, approvals, schedule, seeds, checkpoint assignments, and output isolation before any SUMO session can start.
- Confirm all four checkpoint policy verifications are complete against their approved hashes before execution. Any failure blocks the entire suite and must launch zero SUMO sessions.
- Review the resulting manifest: preflight status must be passed, no required approval may remain pending, and all eight strategies must be represented exactly once. Fix by returning to the responsible approval/preparation step; do not bypass validation.

### 7. Obtain explicit runtime execution authorization

After the above evidence is reviewable, obtain separate explicit authorization for the exact manifest/suite ID and output roots. The invocation must explicitly enable the existing execution gate (`allow_execution=True`) for this authorized run. Do not store a persistent execution-enabled setting. Without authorization, remain in dry-run/preflight mode and start no SUMO process.

### 8. Execute the approved suite

Run the eight strategies using the same approved payload, demand/configuration, SUMO seed policy, solver seed policy, and production schedule, with isolated outputs. The canonical composition is:

| Strategy ID | Controller |
|---|---|
| `original` | Original DQN |
| `improved` | Improved DQN |
| `stability_aware` | Stability-aware DQN |
| `adaptive_congestion` | Adaptive-congestion DQN |
| `fixed_vsl_60` | Fixed VSL 60 km/h |
| `fixed_vsl_80` | Fixed VSL 80 km/h |
| `fixed_vsl_100` | Fixed VSL 100 km/h |
| `fixed_vsl_120` | Fixed VSL 120 km/h |

No training occurs. Fixed controllers do not need checkpoints. The DQN controllers use only their approved inference checkpoints; no controller may be substituted or omitted.

### 9. Verify completion before aggregation

For **each** strategy, verify all of the following against its manifest entry and runtime provenance:

- Status is `completed`; no failed, blocked, missing, or duplicate strategy.
- 24 hourly sessions completed successfully; each session has process-exit and session/TraCI cleanup evidence.
- 1,440 decision intervals and 1,440 interval observations are present, subject to the existing controller observation lifecycle contract and validated output schema.
- 345,600 successful 0.25-second simulation steps total; final simulation time is 86,400 seconds. Each hourly session should cover 3,600 seconds / 14,400 steps.
- No route, runtime, or cleanup error; effective seeds, SUMO/software versions, input hashes, and checkpoint hash (for DQNs) are captured and agree with the approved manifest.
- Decision actions and VSL readbacks are internally consistent where recorded. Do not treat successful calibrator API calls as proof of vehicle insertion or traffic demand realization.

If any criterion fails, mark that strategy/suite failed or incomplete, preserve all outputs, and stop. Do not aggregate partial results, mark incomplete runs completed, rerun into the same roots, or overwrite historical artifacts. A retry requires new isolated roots and the applicable authorization.

### 10. Aggregate and generate the final report

Only after all eight strategies pass completion checks:

1. Run `aggregate_evaluation_suite()` on the completed manifest. It must accept exactly eight completed strategies, consistent provenance/configuration/demand/seeds/schedule, full-day coverage, valid schemas, and reconciled action counts. It should produce `comparison.csv`, `metrics.csv`, and `action_distribution.csv` only in the dedicated comparison directory.
2. Generate `final_report.md` using the report generator's existing validation path, without overwriting any existing report.
3. Independently review all comparison files and the report for correct units/denominators, missing values, full-day coverage, checkpoint/demand/seed provenance, action distributions, and reward handling. Do not rank different DQN reward functions against one another; do not claim statistical significance or safety without supporting analysis/metrics.
4. Archive the final manifest, approval references, hashes, per-strategy summaries/events/logs, aggregate outputs, report, and any replication-level outputs as one traceable result set.

## C. Hard stop conditions

Stop before SUMO if any approval is missing; a route or checkpoint is unidentified/unapproved; a hash, provenance, or compatibility check fails; the solver seed or replication policy is unset; output paths collide; or suite preflight fails. Stop the suite on any strategy/session failure. Never silently skip a controller, substitute demand/checkpoints/seeds, reuse partial output, or overwrite a prior result.

## D. Current gate summary

| Gate | Current status from reviewed reports | Required evidence to clear |
|---|---|---|
| Research-approved S_NE1 demand/route | **Pending** | Written route/demand decision and exact approved artifact/hash; any required shared-path validation. |
| Four DQN assignments | **Pending** | Owner-approved exact path/hash/training seed for each family; Original provenance/reward-version resolution. |
| Tensor compatibility | **Incomplete for proposed assignments** | Compatibility verification for each exact approved checkpoint; prior F21 results apply only to the exact files tested. |
| SUMO/solver seeds, hourly reset, replications | **Pending** | Signed F46 decisions recorded in operational manifest. |
| Operational manifest/preflight | **Not ready until inputs/approvals supplied** | New manifest v2 passes fail-closed preflight with collision-free outputs. |
| Runtime authorization | **Not granted by this checklist** | Separate explicit authorization naming the approved suite and execution. |
| Full-day runtime evidence and final outputs | **Not available** | Eight completed runs pass all criteria; aggregator and final report validate. |

## Safety statement

This checklist does not grant approval or authorize evaluation. No code, manifest, registry, configuration, or input data was changed. No tests, SUMO, TraCI, training, checkpoint loading, inference, or evaluation were run.
