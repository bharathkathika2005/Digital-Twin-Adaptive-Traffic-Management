# F31 — Final Evaluation Preparation Checklist

**Project:** DT-GM Geneva Motorway Scenario-II  
**Review:** Read-only source and artifact inspection  
**Verdict: NOT READY FOR RUNTIME EVALUATION**

The evaluation configuration is substantially specified, and the suite framework supports isolated eight-controller execution with fail-closed preflight. Execution is blocked by unresolved demand-route research approval/runtime validation, unapproved and incomplete DQN checkpoint assignments, and an unselected solver seed. The existing F17/F18 manifest is a draft explicitly marked blocked; it is not an executable plan.

## 1. Evaluation configuration

| Setting | Current evidence / intended value | Readiness |
|---|---|---|
| Scenario | Geneva Motorway Scenario-II | Configured in `network_config.json`. |
| SUMO configuration | `DT_GM_workday_dynamic_flow.sumocfg` | Existing configuration; it loads the original demand. |
| Network | `in/motorway_GE_edges_300m_x16.net.xml` | Referenced by `network_config.json` and SUMO config. |
| Dataset | Workbook-backed prepared payload, dataset ID `600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93` | Payload exists and has previous provenance/schema validation evidence; it has no timestamps in its detector records. F4’s row-alignment audit supports using the workbook timestamp sheet without synthesizing values. |
| Demand | Current default is `in/flow/flows.flows.xml` through the SUMO config’s `additional-files`; explicit suite demand selection remains null in the draft | **Blocked**: original S_NE1 truck route failed in a shared run. No research-approved alternative exists. |
| Production duration | 24 hours = 86,400 seconds | Required suite schedule; 24 hourly SUMO sessions. |
| Simulation step | 0.25 seconds | Set in `simulation_config.json`, `network_config.json`, and enforced by assembler. |
| Decision interval | 60 seconds | Set by simulation config and enforced by the schedule/assembler. |
| Coverage | 1,440 intervals × 240 steps = 345,600 SUMO steps | Full-run expected coverage in draft and manifest code. |
| VSL control edge/actions | `N_ES149`; 60, 80, 100, 120 km/h | Configured; fixed and DQN adapters use the same action set. |
| SUMO seed | `28815` | Configured in `simulation_config.json` and recorded in the draft manifest. |
| Controller/Python-related seeds | `dqn_random_seed=42` appears in simulation config; `ramp_flow_solver_seed` is null in the suite draft | The former is a configured legacy/training seed, not a resolved suite solver-seed policy. The suite’s independently seeded ramp-flow sources cannot be prepared reproducibly until an explicit solver seed is selected. No seed is inferred here. |
| Demand override | None is the default production behavior; draft `flow_file_override` is null | Null is not approval of the original demand. Demand selection/status is explicitly unresolved. |

The base SUMO config references the network and ordered `additional-files` beginning with vehicle-type distributions, route distributions, original flows, detector definitions, seven calibrator XMLs, and motorway restrictions. A successful static configuration reference does not establish route validity.

### Existing draft paths (not approved for execution)

The F17/F18 draft records suite root:

`C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25`

with session output base:

`C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs`

The root was absent at inspection. The draft lists separate strategy output roots beneath that base:

| Strategy | Draft output root |
|---|---|
| `original` | `C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs\original_0682c5f207\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25_original` |
| `improved` | `C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs\improved_e88853216d\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25_improved` |
| `stability_aware` | `C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs\stability_aware_e6151aad54\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25_stability_aware` |
| `adaptive_congestion` | `C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs\adaptive_congestion_13bb7e836d\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25_adaptive_congestion` |
| `fixed_vsl_60` | `C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs\fixed_vsl_60_02d51c5f55\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25_fixed_vsl_60` |
| `fixed_vsl_80` | `C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs\fixed_vsl_80_a245f1a0d4\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25_fixed_vsl_80` |
| `fixed_vsl_100` | `C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs\fixed_vsl_100_1a56771c11\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25_fixed_vsl_100` |
| `fixed_vsl_120` | `C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25\session_outputs\fixed_vsl_120_f222f086d3\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25_fixed_vsl_120` |

These are draft values, not an approved final output plan. The manifest explicitly says not to pass the draft to execution. A future operational plan must use a new uniquely named suite root, recheck that the root and every derived output path are absent, and persist the exact final paths in the new manifest.

## 2. Controller readiness

| Controller | Implementation / adapter | Required inputs | Checkpoint and registry | Output isolation / remaining dependencies |
|---|---|---|---|---|
| Original DQN (`original`) | Original controller adapter in `dqn_evaluation_controllers.py`, assembled by `shared_evaluation_assembler.py` | Vehicle count and mean speed; 2→32→32→4 architecture; 60/80/100/120 actions; reward_v2 contract | Required; registry path/hash are null. F28 leaves Original selection pending. | Separate strategy/run root is represented in suite plan. Exact owner-approved checkpoint and compatibility evidence required. |
| Improved DQN (`improved`) | Improved/DoubleDQN adapter in `dqn_evaluation_controllers.py` | Count, speed, raw occupancy, average halting; 4→64→64→4; reward_v2 | Required; registry path/hash null. F28 identifies seed 123 as an owner-review candidate; F21 tensor compatibility exists for seed 123 only. | Separate root. Owner approval, exact hash pinning, and evaluation input readiness required. |
| Stability-aware DQN (`stability_aware`) | Stability-aware adapter in `dqn_evaluation_controllers.py` | Four feature inputs; family-specific stability reward/state contract; same action set | Required; registry path/hash null. F28’s speed-first candidate is seed 42, while seed 123 differs in count/reward and is tensor-verified. No final selection. | Separate root. Owner must resolve objective/seed and verify the selected model. |
| Adaptive-congestion DQN (`adaptive_congestion`) | Adaptive adapter in `dqn_evaluation_controllers.py` | Count, speed, raw occupancy, maximum halting; family-specific normalization and action mapping | Required; registry path/hash null. F28 seed 42 is a review candidate but not tensor-verified; seed 123 has compatibility evidence. | Separate root. Owner approval and compatibility verification needed. |
| Fixed VSL 60 (`fixed_vsl_60`) | `FixedVSLController` in `shared_sumo_evaluation_engine.py`, registered by assembler | No DQN policy; action fixed to 60 km/h | None | Separate root; same common demand/configuration/schedule; apply/readback on all lanes of `N_ES149`. |
| Fixed VSL 80 (`fixed_vsl_80`) | Same fixed controller/assembler path | No DQN policy; action fixed to 80 km/h | None | Separate root; same common inputs; apply/readback on all lanes. |
| Fixed VSL 100 (`fixed_vsl_100`) | Same fixed controller/assembler path | No DQN policy; action fixed to 100 km/h | None | Separate root; same common inputs; apply/readback on all lanes. |
| Fixed VSL 120 (`fixed_vsl_120`) | Same fixed controller/assembler path | No DQN policy; action fixed to 120 km/h | None | Separate root; same common inputs; apply/readback on all lanes. |

The registry’s exact state/action contracts and four null checkpoint assignments were read directly. The suite builder constructs eight handoffs with shared payload/configuration/demand/schedule and separate output roots. It creates independent solver RNG instances from a common suite seed; the seed is currently unresolved. It requires policy verification to complete for all four DQN handoffs before suite execution. No controller is trained by the evaluation path.

## 3. Final run checklist and prerequisite status

| Item | Current status | Evidence | Required action | Supervisor / owner approval? |
|---|---|---|---|---|
| Prepared dataset and provenance | **READY WITH RECHECK** | Existing payload metadata and F11/F30 evidence: 14 × 1,441 measurements, 24 separate labels, workbook/config provenance. | Re-run the suite’s read-only payload/provenance preflight when a valid operational plan is prepared; preserve the workbook row-alignment basis for timestamps. | No new research approval identified; owner should confirm dataset remains the intended source. |
| Research-approved demand route | **BLOCKED** | Original flow file has known shared-engine failure; F14/F15 candidate is engineering-only and also failed in shared execution. F29 requests route-owner decision. | Written decision specifying the intended corridor and exact demand artifact, or written approval for a changed research scenario. | **Yes — supervisor/research owner.** |
| Route validation through shared session path | **BLOCKED / NOT VERIFIED** | Prior preserved failures and unresolved calibrator interaction; static connectivity/offline diagnostics do not establish shared-path success. | After route approval, separately authorize a controlled shared-session test with the target truck generated, logs/readbacks captured, and cleanup verified. | **Yes — separate execution authorization.** |
| Four DQN checkpoint choices | **BLOCKED** | Registry has null paths/hashes. F28 leaves Original pending; other candidates are recommendations, not selections. | Owner approves exact file, version/seed, and SHA-256 for every DQN family. Do not auto-discover or substitute. | **Yes — model owner.** |
| Checkpoint compatibility | **PARTIAL** | F21 tensor checks cover seed-123 Improved, Stability-aware, and Adaptive only; no approved Original file is verified. Some F28 speed-first candidates are unverified. | Safe family-specific compatibility verification for each owner-selected model, with exact hash rechecked before loading. | **Yes — checkpoint loading requires explicit authorization.** |
| Registry / operational suite plan | **BLOCKED** | Registry assignments null; F17/F18 manifest says `draft_only=true`, `operational_manifest=false`, `suite_status=blocked`; demand and solver seed unresolved. | After approvals, pin path/hash, choose documented solver seed policy, and create a new operational manifest with exact common inputs and eight unique output roots. | Owner decisions above; manifest creation itself is a preparation action. |
| SUMO/Python seed policy | **BLOCKED** | SUMO `random_seed=28815`; legacy `dqn_random_seed=42`; suite `ramp_flow_solver_seed=null`. | Confirm the intended evaluation seed policy and record it; do not treat training seed 42 as the missing solver seed. | **Yes — experiment owner approval for protocol.** |
| Manifest and fail-closed preflight | **IMPLEMENTED, NOT PASSED FOR FINAL PLAN** | `preflight_suite()` enforces eight IDs, common provenance, schedule, demand, checkpoint hashes, N_ES149, and output collisions. Draft is incomplete; final preflight not run. | Run preflight only against the completed operational plan; require all checks pass before any checkpoint verification or SUMO session. | No additional approval beyond approvals above. |
| Output path isolation | **IMPLEMENTED, FINAL PATHS UNSELECTED** | Draft contains distinct paths; current draft root absent but explicitly non-operational. Manifest requires paths under suite root and rejects collisions. | Select a new unique root; verify root and every derived path absent immediately before preparation/execution. Never reuse a diagnostic root. | No, but final execution needs separate authorization. |
| Aggregation/reporting | **READY FOR COMPLETE VALIDATED SUITE** | Aggregator requires exactly eight complete full-day runs and common inputs; report generator validates aggregate artifacts, refuses overwrite, and reports unavailable metrics honestly. | Use only after all eight summaries/events pass completeness and provenance checks. | No. |
| Full-day execution and results | **NOT RUN** | No active operational manifest; route and checkpoint blockers. | Only after all prerequisites, explicit checkpoint policy-verification authorization, preflight pass, and explicit suite execution authorization. | **Yes — explicit execution authorization.** |

## 4. Exact remaining prerequisites

1. Obtain written research-owner confirmation of the intended S_NE1 car/truck corridor and approved demand artifact. Do not edit the original flow or promote F14 without that decision.
2. After that decision, obtain separate authorization for shared-session route validation. The validation must actually generate the target flow vehicle and retain enough evidence to distinguish route resolution from calibrator effects; a run where the truck is not generated is inconclusive.
3. Obtain owner approval of one exact checkpoint path, seed/version, and SHA-256 for each of the four DQN families. Original DQN is still unresolved. Do not infer assignments from aggregate training/evaluation summaries.
4. Run safe tensor-compatibility verification for each selected checkpoint that lacks it, after explicit checkpoint-loading approval. Recheck pinned hashes and adapters; no checkpoint should be substituted if verification fails.
5. Resolve and document the solver RNG seed policy separately from the SUMO seed and legacy DQN/training seed.
6. Build a new operational eight-controller manifest with the common validated payload, approved demand, original production schedule/configuration, all four approved checkpoint bindings, resolved seeds, and fresh isolated output paths.
7. Require suite-wide preflight to pass and all four DQN policies to verify before authorizing the eight-controller run. Then execute the full 24-hour suite under a separate explicit authorization.
8. Aggregate and generate the final report only if all eight strategy outputs meet full-day completion and provenance requirements.

## Source and artifact references inspected

- `simulation_config.json`, `network_config.json`, `dataset_config.json`, `evaluation_controller_registry.json`
- `DT_GM_workday_dynamic_flow.sumocfg`, `in/flow/flows.flows.xml`
- `evaluation_suite_manifest.py`, `shared_evaluation_suite.py`, `shared_evaluation_prepared_input.py`, `shared_evaluation_assembler.py`, `shared_sumo_evaluation_engine.py`
- `dqn_evaluation_controllers.py`, `sumo_session_backend.py`, `evaluation_event_sinks.py`, `evaluation_suite_aggregator.py`, `evaluation_suite_report.py`
- `F17_F18_eight_controller_manifest_draft.json`, `F17_F18_final_evaluation_readiness_report.md`, `F28_consolidated_dqn_selection_and_readiness_report.md`, `F29_demand_route_resolution_and_approval_report.md`
- Dataset and route evidence summarized in `F30_shared_evaluation_framework_readiness_audit.md`, including F4’s earlier timestamp alignment audit and preserved E6 route failures.

No SUMO, SUMO-GUI, TraCI, duarouter, project script, test, simulation, training, evaluation, checkpoint loading, or pipeline was run. No existing project file was modified; only this report was created.

## Final verdict

**NOT READY FOR RUNTIME EVALUATION.** The dataset and framework foundations are largely in place, and aggregation/reporting can consume a complete valid suite. Runtime evaluation must wait for research-approved demand routing, shared-session validation, four explicitly approved and compatible DQN checkpoint assignments, and a resolved solver-seed policy followed by a passing operational preflight.
