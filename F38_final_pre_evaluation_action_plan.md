# F38 — Final Pre-Evaluation Action Plan

## Current position

The shared eight-controller framework, fail-closed suite orchestration, aggregation, and Markdown reporting are implemented. The project is **not ready** for the final evaluation. The blockers are the research-approved demand route and successful shared-path validation, four approved DQN assignments (with Original provenance unresolved and two proposed models unverified), an approved seed policy, and a new operational manifest that passes preflight.

This plan consolidates F28, F30, F31, F33, F35, F36, and F37. It does not call for repeating the route investigations or seed-by-seed checkpoint audits already performed.

## Ordered action sequence

| Step | Class | Action and required input/approval | Expected evidence/output | Gate before proceeding | SUMO runtime? |
|---:|---|---|---|---|---|
| 1 | Supervisor/research-owner decision | Confirm whether original `in/flow/flows.flows.xml` must remain unchanged, state the intended S_NE1 car/truck corridor, and decide whether the F14 route or another explicitly specified demand is scientifically acceptable. Identify the exact approved demand artifact/version. | Written route/demand decision naming the ordered route constraints and demand file/version; clarification of any allowed demand changes. | Do not edit demand or prepare an executable suite plan while route intent is unresolved. If the original demand is required, specify how to proceed given its recorded shared-run failure; do not assume a workaround. | No |
| 2 | Supervisor/research-owner decision | Decide whether the S_NE11 calibrator behavior needs review by the original model owner, and whether any approved demand change requires recalibration, sensitivity analysis, or other validation. | Written statement of required calibrator semantics and any recalibration/validation obligation. | Do not treat the zero-flow/zero-speed observation as proven cause or use an unapproved fallback. | No |
| 3 | Code/configuration preparation | After Step 1, make a static validation record for the exact approved route and input set: edge existence, lane-level connectivity and permissions, XML validity, preserved non-route attributes, and run-local override behavior. Preserve hashes for approved inputs. | Static validation results, exact source and candidate hashes, approved input mapping, and confirmation that only intended run-local configuration entries differ. | Every route transition and car/truck permission must pass; no other inputs may change. If the owner approves a different scenario, label it accurately and retain its approval record. | No |
| 4 | Supervisor/research-owner decision | Approve exact DQN candidate path, hash, seed/version, and family contract for each of Original, Improved, Stability-aware, and Adaptive-congestion. Original requires an explicit reward-version choice and a defensible model identity; the seed-21/123 aggregate labels do not identify checkpoints. | Four written selections or an explicit decision to provide/produce missing Original provenance. | No automatic substitution. Do not use F35 proposals as approvals. The approved Original file must match the registry’s reward contract or require an explicit contract decision. | No |
| 5 | Checkpoint verification | For each approved file, recalculate SHA-256 and verify regular-file identity. Use existing F21 evidence only for the exact Improved seed-123, Stability-aware seed-123, and Adaptive seed-123 files; it does not verify the F35 seed-42 proposals. Obtain separate explicit authorization before loading any newly selected checkpoint for safe family-specific tensor verification. | Hash-pinned checkpoint record; strict architecture/state-dictionary compatibility result for each selected checkpoint; no checkpoint changed or resaved. | Stop on a hash mismatch, ambiguous path, family/contract mismatch, or failed tensor load. Original must be verified after identity and reward contract are settled. | No SUMO; checkpoint loading only with authorization |
| 6 | Supervisor/research-owner decision | Confirm the evaluation random-seed protocol: whether configured SUMO seed `28815` is approved or replaced; choose a separate integer ramp-flow solver seed; approve same-seed reset at each hourly process; and decide whether one paired seed is enough or multiple paired replications are required. | Written seed protocol with separate SUMO and solver seed values, hourly reset policy, and replication count. | Keep training seed and legacy `dqn_random_seed=42` distinct. Do not leave `ramp_flow_solver_seed` null. | No |
| 7 | Code/configuration preparation | Create a new operational suite manifest only after decisions above. Pin the common payload/configuration/demand hashes, SUMO version and seed policy, solver seed policy, schedule, four checkpoint paths/hashes, eight strategy IDs, and fresh isolated output roots. Preserve the blocked F17/F18 draft. | New operational manifest; output-root collision check; static provenance and path record. | All required inputs exist and hashes match; all eight strategies are present exactly once; no output path exists or overlaps protected inputs. | No |
| 8 | Checkpoint verification / preflight | Run the existing read-only suite preflight and authorized policy verification for all four DQN handoffs. These must complete before any SUMO session can start. | Passing preflight and four verified inference policies, recorded against exact hashes; clear blocked status otherwise. | Any missing path/hash, provenance mismatch, incomplete schedule, demand issue, output collision, or policy failure blocks the entire suite and launches zero SUMO sessions. | No SUMO; policy loading only with authorization |
| 9 | Runtime execution | After explicit separate authorization, execute the eight strategies using the same approved payload, demand, configuration, SUMO seed policy, solver seed policy, and production schedule. Keep independent strategy outputs and stop/fail closed on errors. | For each controller: run status, 24 hourly session records, 1,440 decision intervals, 345,600 completed 0.25-second steps, final simulated time 86,400 s, logs, cleanup and process-exit evidence. Bind each output to suite ID, input hashes, and checkpoint hash where applicable. | Do not continue or mark completed after any session failure, incomplete day, hash mismatch, or cleanup failure. | **Yes** |
| 10 | Result validation and reporting | Validate all strategy summaries and event files with the existing aggregator; then generate the report only from accepted aggregate outputs. | `comparison.csv`, `metrics.csv`, `action_distribution.csv`, and `final_report.md`; complete suite manifest with all eight statuses completed. | Exactly eight unique completed strategies; common provenance/configuration/demand/seeds/schedule; full-day coverage; action counts reconcile; no incomplete or failed run; outputs do not collide. | No additional SUMO |

## Work possible now without supervisor input

- Preserve and use the existing F28/F30/F31/F33/F35/F36/F37 evidence; do not repeat historical route experiments or checkpoint seed comparisons.
- Keep the F17/F18 manifest blocked and the registry checkpoint fields null.
- Review the already implemented preflight, event schema, aggregator, and report-generator contracts when building the approved operational manifest later.
- Prepare non-executable checklists and evidence templates. Do not select a route, checkpoint, seed, or output root on the supervisor’s behalf.

No evaluation-enabling change can be finalized now without decisions: route validity, Original checkpoint identity, three owner-selected checkpoint assignments, and solver/SUMO seed policy all depend on explicit inputs. No additional diagnostic is recommended until the owner decides what demand is scientifically intended and whether the calibrator question needs the original model owner.

## Work that must remain blocked

- Any edit or replacement of the original flow, or promotion of F14 as research demand.
- Assigning any checkpoint path/hash to the registry or treating an F35 candidate as approved.
- Loading unverified checkpoints without separate authorization.
- Selecting a solver seed or declaring `28815` approved.
- Creating an operational manifest that claims a valid demand or complete checkpoint set before approvals.
- SUMO route validation and the eight-controller run before the required approvals and passing suite-wide preflight.
- Aggregation/final reporting before all eight runs meet full-day completion checks.

## Final evaluation acceptance checks

The evaluation is accepted for aggregation only when all of the following are evidenced:

1. Exactly the eight expected IDs are represented once: `original`, `improved`, `stability_aware`, `adaptive_congestion`, `fixed_vsl_60`, `fixed_vsl_80`, `fixed_vsl_100`, and `fixed_vsl_120`.
2. Each DQN run records the owner-approved checkpoint path and SHA-256; the selected checkpoint has passed its family-specific compatibility check. Fixed strategies have no checkpoint.
3. The exact research-approved demand artifact and configuration are recorded by hash and shared across strategies; required route validation has passed through the shared session path.
4. The manifest records the approved SUMO seed and hourly reset rule, separate ramp-flow solver seed and per-strategy RNG policy, SUMO version, and any predeclared replication IDs.
5. Every strategy reports `completed`, 24 hourly sessions, 1,440 completed intervals, 345,600 steps at 0.25 seconds, and 86,400 simulated seconds; process/TraCI cleanup is evidenced.
6. Decision, interval-observation, hourly, and strategy-summary outputs pass schema, provenance, completeness, and cross-strategy consistency checks.
7. Aggregated comparison, metrics, and action distribution reconcile to source events; the final report avoids cross-family reward ranking and unsupported statistical or safety claims.
8. All outputs are isolated under the new suite root, with no collision or overwrite of existing artifacts.

## Readiness verdict

**NOT READY FOR EVALUATION.** First obtain the research-owner demand/route decision, the four checkpoint decisions (including Original provenance), and the seed protocol. Then follow the numbered gates; no runtime task should start before the approved operational manifest and suite-wide preflight pass.

This report is read-only planning. No code, manifest, registry, dataset, configuration, checkpoint, or historical artifact was changed. No tests, checkpoint loading, training, evaluation, SUMO, TraCI, or pipeline was run.
