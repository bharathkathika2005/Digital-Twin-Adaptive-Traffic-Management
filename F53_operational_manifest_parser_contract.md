# F53 — Operational manifest parser contract

`evaluation_suite_plan_from_manifest(manifest)` in `evaluation_suite_manifest.py` accepts the serialized suite manifest schema version 1 with operational metadata version 2. It returns an `EvaluationSuitePlan`; it does not perform preflight or execute anything.

The accepted input follows `_manifest_from_plan()` / `SuiteManifestStore.create()` serialization. Required top-level data includes suite identity and roots; payload path and optional reporting-label path; dataset, network, traffic-group, and simulation configurations; demand selection and flow override; schedule; eight canonical strategy records; seed fields and seed policy; and structured approval metadata. Unknown keys are rejected. Strategy records must list the four DQN IDs followed by fixed VSL 60, 80, 100, and 120 exactly once. DQN records need active non-null checkpoint path/hash/training seed. Fixed-VSL records need their fixed speed and null checkpoint fields.

Approval metadata must contain approved demand, checkpoints, and seed-policy records, each with `decision_status: approved`, non-empty approver/reference, and canonical `YYYY-MM-DD` approval date. The demand approval hash must equal the selected demand hash. The approved checkpoint assignments must exactly cover the DQN strategy IDs and match the active strategy paths, hashes, and seeds. The approved seed policy must match SUMO seed, solver seed, same-seed hourly reset, the supported independent-per-strategy RNG policy, and the supported single paired-seed replication policy.

F51 is intentionally not accepted: it declares `operational_manifest: false`, contains candidate-only checkpoint metadata, lacks active assignments and approvals, and does not contain all serialized configuration inputs. The parser never promotes candidate values.

Conversion sequence:

1. Read approved JSON as a mapping and call `evaluation_suite_plan_from_manifest(mapping)`.
2. Pass the returned plan to `prepare_evaluation_suite(plan, traffic_group_calculator=...)`.
3. `prepare_evaluation_suite()` creates the suite store, calls `preflight_suite(plan, store)`, then constructs handoffs only after successful preflight.
4. File existence, actual demand/checkpoint SHA-256, dataset provenance, registry contract, and output isolation remain enforced by the existing preflight. No checkpoint tensors are loaded during parsing or preflight.

The parser is deterministic and side-effect-free. Direct Python `EvaluationSuitePlan` construction remains supported. Tests for this parser are in `test_evaluation_suite_manifest_parser.py`; they were added but not run for F53.
