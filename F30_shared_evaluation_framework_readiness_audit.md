# F30 — Shared Evaluation Framework Readiness Audit

**Project:** DT-GM Geneva Motorway Scenario-II  
**Review type:** Static source/configuration/artifact review plus safe mock-only unit tests  
**Overall verdict: NOT READY FOR THE EIGHT-CONTROLLER EVALUATION**

The shared evaluation framework has a substantial, tested implementation: all eight controller IDs are represented; preparation, authorization, session lifecycle, event recording, aggregation, and Markdown reporting are connected; and the selected test suite passed. Two study prerequisites remain blocking: no four-family checkpoint assignment is active in the registry, and no research-approved demand has resolved the reproducible S_NE1 route failure. The route issue must not be “fixed” by treating an engineering candidate as research intent.

## Component status

| Area | Status | Findings |
|---|---|---|
| Dataset source and prepared payload | **READY WITH GAPS** | The current payload is present, has 14 detector series with 1,441 records each and 24 separate hourly reporting labels. Its source is the workbook-backed Geneva dataset. The payload records contain four traffic values per detector record but no timestamp field; timestamp attachment depends on the previously completed F4 row/value alignment audit. |
| Timestamp and hourly-label handling | **READY WITH GAPS** | F4 verified that the workbook timestamp worksheet aligns by row position to the 14 detector worksheets and prepared measurements. The 24 reporting labels are independently preserved; they are not derived from timestamps. The active `dataset_config.json` has `reporting_labels_file_path: null` because the source is XLSX. Do not create timestamps or labels from the traffic records. |
| Eight-controller integration | **READY WITH GAPS** | The four DQN families and four fixed-VSL strategies are registered in code and use separate family contracts. Fixed actions are 60/80/100/120 km/h at `N_ES149`; the VSL adapter obtains lanes from the edge and applies the selected speed to each. DQN checkpoint selection remains unconfigured. |
| Session lifecycle and authorization | **READY** (static/mock evidence) | The engine owns session startup, stepping, and cleanup; per-hour sessions are represented in the production schedule. Assembly, suite execution, and checkpoint verification use explicit default-deny arguments. The suite requires all four DQN policies verified before any strategy can execute, and stops after the first failed strategy. This is code/test evidence, not a claim of current real-SUMO readiness. |
| Manifest and preflight | **READY WITH GAPS** | F7/F8 validate the canonical eight IDs, common inputs, schedule, demand selection, output isolation, and explicit checkpoint paths/hashes before handoffs. The checked-in F17/F18 manifest is explicitly draft/blocked, with no operational demand selection and null checkpoint selections; it must not be passed to execution. |
| Event collection | **READY** (unit-tested) | Versioned outputs include decision events, completed interval observations, hourly summaries, and `strategy_summary.json`. Completion checks require a complete engine result and expected coverage; failed-run summaries retain the actual successful step count. Bounded integration runs remain distinguishable from full-run completion. |
| Aggregation | **READY** (unit-tested) | Requires exactly eight completed strategies, common provenance/configuration/demand/schedule, and full-day coverage. It validates source schemas and action-count reconciliation, refuses collisions, and publishes comparison, metric, and action-distribution CSVs atomically. Rewards are not treated as a common cross-family ranking metric. |
| Final report generation | **READY WITH GAPS** | `evaluation_suite_report.py` validates the completed suite and aggregate artifacts before publishing `final_report.md`; it distinguishes DQN and overall speed leaders and discloses unavailable metrics and reward limitations. A Markdown report is implemented; graphs and `final_report.pdf` are not produced by this module. |
| Scenario-II demand and route | **BLOCKED** | The original S_NE1 truck flow has a preserved shared-engine route failure. The F14/F15 engineering candidate also failed in shared execution. No research-approved replacement or proven runtime cause exists. |

## Dataset readiness

The active dataset configuration points to `workday_traffic.xlsx`, with flow in vehicles/hour and speed in km/h. The existing prepared payload is:

`prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0/prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json`

Current read-only hashes:

- Workbook `workday_traffic.xlsx`: `b3357ae439bcd83b7185bca00f1e063c583f9652170fe11ac4916a2b396a7bde`.
- Prepared payload: `cef15daa6f3dc09ceae3b5946eff33c0a84634078d9edfd8d92ee658f8caae7a`.
- `dataset_config.json` effective configuration hash recorded in the payload: `55e6b3c305675387e6d558b0d91f0fb9e3628a959b58d600e39a3d2a70723a05`.
- `simulation_config.json` canonical configuration hash recorded in the payload: `77242c1c1df395c2216a89b1a6b366a6732c27e4cfcece1583d1c360da169135`.

Direct payload inspection confirmed schema version 1, 14 detector IDs, 1,441 records for each detector, and four ordered values per record: car flow, car speed, truck flow, truck speed. It also confirmed 24 separately stored reporting labels. The payload records themselves do not include timestamps. F4’s earlier source comparison is the evidence that row-position timestamp assignment corresponds to the workbook’s timestamp worksheet and detector records. The source remains workbook-backed; no derived CSV or timestamp values were created in this audit.

The code validates payload schema, detector coverage, record shape, label presence, content identity, and effective configuration provenance before building a prepared evaluation. This supports reuse of the payload as a prepared input, but does not validate the SUMO demand route or make a research-demand decision.

## Eight-controller integration

The canonical IDs are `original`, `improved`, `stability_aware`, `adaptive_congestion`, `fixed_vsl_60`, `fixed_vsl_80`, `fixed_vsl_100`, and `fixed_vsl_120`.

| Controller | Family contract | Required checkpoint | Current state |
|---|---|---|---|
| Original DQN | 2 inputs: vehicle count and mean speed; 2→32→32→4; reward_v2 | Yes | Registry path/hash are null; Original selection remains unresolved in F28. |
| Improved DQN | 4 inputs: count, speed, raw occupancy, average halting; 4→64→64→4; reward_v2 | Yes | Registry path/hash are null. Seed 123 passed F21 tensor compatibility; owner approval and registry mapping are still absent. |
| Stability-aware DQN | Same four feature names/dimensions as configured; stability-aware reward contract | Yes | Registry path/hash are null. F28 identifies trade-offs among seeds; its leading speed-first candidate is not tensor-verified. |
| Adaptive-congestion DQN | 4 inputs, including maximum halting; family-specific normalization/reward contract | Yes | Registry path/hash are null. F28’s leading seed-42 candidate is not tensor-verified. |
| Fixed VSL 60 | Fixed action 60 km/h | No | Registered; no policy/checkpoint required. |
| Fixed VSL 80 | Fixed action 80 km/h | No | Registered; no policy/checkpoint required. |
| Fixed VSL 100 | Fixed action 100 km/h | No | Registered; no policy/checkpoint required. |
| Fixed VSL 120 | Fixed action 120 km/h | No | Registered; no policy/checkpoint required. |

The controller adapters preserve distinct DQN state construction and reward contracts; tests explicitly guard against sharing reward assumptions and validate action-index mapping. Fixed-VSL controllers do not require checkpoint loading. The shared VSL adapter uses the configured control edge `N_ES149`; existing tests cover application across the edge’s lanes. Controllers share the evaluation schedule and demand only when an operational suite plan supplies the same common inputs.

F28 does not establish a final set of four approved checkpoints. It reports only seed-123 tensor compatibility for Improved, Stability-aware, and Adaptive models; Original is pending. F21 did not approve or verify the Original checkpoint. The active registry still contains null checkpoint path and SHA-256 fields for all four DQN families. Do not automatically copy F28’s review candidates into the registry.

## Manifest, preflight, and suite execution

`evaluation_suite_manifest.py` declares the required strategy IDs and validates exact membership/order, common payload/configuration/demand/schedule and seeds, per-strategy output isolation, and explicit DQN checkpoint path/hash assignments. `preflight_suite()` checks the VSL control edge and source identities. Missing DQN selection or demand selection blocks the suite. `shared_evaluation_suite.py` constructs all eight handoffs only after suite preflight, gives each strategy an independent identically seeded solver RNG, separates policy verification from execution, and requires explicit authorization at invocation time.

Current state is not operational:

- `evaluation_controller_registry.json`: all four DQN `checkpoint_path` and `checkpoint_sha256` entries are `null`.
- `F17_F18_eight_controller_manifest_draft.json`: `draft_only: true`, `operational_manifest: false`, `suite_status: blocked`; demand and solver/checkpoint selections are intentionally unresolved.
- The standard production SUMO configuration references original `in/flow/flows.flows.xml`. The source configuration remains the default absent an explicit override.
- The original demand is **not** deemed runtime-valid merely because it is present or statically parseable.
- Default-deny behavior is in source: suite execution, individual prepared execution, and checkpoint loading require explicit per-call authorization. The selected mock tests verify these gates without invoking external execution.

## Demand and route blocker

The current original flow hash is `ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54`. At `in/flow/flows.flows.xml:26–27`, the S_NE1 pair declares `from="S_NE1"`, `via="S_NE2 S_NE6 S_NE8"`, `to="S_NE13"`, with probability-based demand over `[0,86400)`. The truck is `flow_truck1_S_NE1`, type `vtype_truck1`, probability `0.03`, depart position `free`, speed `max`.

Preserved E6I evidence using the original flow reports no connection from `S_NE8` to `S_NE13`, followed by rejection of `flow_truck1_S_NE1.0`. The F14 engineering sequence adds intermediate waypoints (`S_NE5`, `S_NE11`, `S_NE12`) and is not research-approved; E6L/F15 evidence reports failure on `S_NE11` to `S_NE12` under shared execution. Static network checks and successful isolated route diagnostics do not supersede these shared-engine failures. Prior E6T/E6W findings make the zero-speed S_NE11 calibrator update a possible contributor, not an established root cause. F29 correctly requires research-owner confirmation of the intended route and calibrator semantics.

**Required decision:** the supervisor/research owner must confirm the intended S_NE1 car/truck corridor and demand artifact, or explicitly approve a changed scenario as research-valid. Then a separately authorized controlled shared-session validation must succeed with the target demand actually generated before the input can be considered runtime-ready. No route change is justified by this audit.

## Aggregation and reporting readiness

The aggregator requires eight completed full-day strategy outputs, matching payload and simulation provenance, matching demand selection and schedule, and complete decision/interval/hour coverage. It rejects missing, duplicated, failed, incomplete, or inconsistent strategy outputs. It writes only into a dedicated comparison directory and refuses existing output collisions. It emits:

- `comparison.csv` for shared traffic-performance comparisons.
- `metrics.csv` with units, denominator, aggregation method, and cross-family comparability metadata.
- `action_distribution.csv` with per-action count and percentage reconciled to decision events.

The report generator revalidates suite and aggregate artifacts and refuses to overwrite `final_report.md`. It reports unavailable measures explicitly. Rewards are strategy/family-specific and excluded from cross-family ranking; current common comparisons focus on traffic metrics such as mean speed and vehicle count. No statistical-significance or safety conclusion is supported by one-run descriptive metrics. Graphs and a PDF are outside the implemented report generator.

These components are ready to consume a **valid completed suite**. They cannot make an invalid demand or incomplete evaluation acceptable.

## Safe tests executed

Before running tests, the selected test modules were inspected for side effects. They use fake sessions/controllers, temporary fixtures, patched execution/checkpoint-loading boundaries, and do not invoke SUMO, TraCI startup, subprocesses, training, real evaluation, or the pipeline. No SUMO-session backend process test was included.

Command:

```text
python -m unittest -v test_evaluation_suite_manifest test_shared_evaluation_suite test_evaluation_suite_aggregator test_evaluation_suite_report test_shared_evaluation_assembler test_shared_sumo_evaluation_engine test_evaluation_event_sinks test_dqn_evaluation_controllers test_shared_evaluation_prepared_input test_dataset_compatibility_validator test_generic_dataset_manager_csv test_prepared_dataset_io
```

Result: **192 tests passed** (`Ran 192 tests in 35.561s`, `OK`). Tests cover suite validation and status transitions, explicit execution/checkpoint gates, output isolation/collision handling, controller contracts, lifecycle and cleanup via fake sessions, incomplete-run reporting, event schema, aggregation, reporting, dataset validation, and payload handling. This is unit-test evidence, not runtime SUMO validation.

## Confirmed blockers and remaining work

| Blocker | Why it prevents final evaluation | Next action |
|---|---|---|
| Research demand route unresolved | Original S_NE1 truck flow fails in shared SUMO execution; the engineering candidate also fails and is unapproved. | Obtain the research owner’s written intended-route/demand decision; then prepare and separately authorize a narrowly controlled shared-engine validation. |
| Four DQN checkpoint assignments missing | Registry paths and hashes are null; Original candidate is unresolved, and some F28 candidates lack tensor checks. | Owner selects an exact path, seed/version, and SHA-256 for every family; perform safe family-specific compatibility verification for any not yet verified; only then update an operational manifest/registry under separate authorization. |
| No production-ready suite manifest | F17/F18 file is draft and blocked with unresolved demand/checkpoint/solver selections. | Build a new operational plan only after the route and checkpoint decisions; preserve the draft. |
| Full-day behavior not established for selected demand | Prior controlled runs are short or fail; static connectivity and offline route generation do not establish shared full-day completion. | After route approval, run the authorized integration validation and inspect logs, event coverage, all 24 sessions, final time, and process cleanup before the eight-strategy suite. |
| No completed suite outputs | Aggregator/report generator intentionally reject partial suites. | Execute all eight only after all prerequisites and preflight pass; then aggregate and render the final report. |

## Items ready for final integration once blockers clear

- Eight-controller IDs and family-specific controller contracts are implemented.
- Common prepared-payload handoff, per-strategy outputs, manifest status tracking, and fail-closed preflight are implemented.
- Execution and policy loading are default-deny and require explicit invocation-time authorization.
- Session lifecycle, event schemas, actual completed-step reporting, aggregation, and Markdown report generation have focused mock/unit coverage.
- The existing workbook-backed prepared payload and independent reporting labels are structurally/provenance validated; timestamps must continue to use the verified workbook alignment rather than be fabricated.

## Files and artifacts inspected

Current source/configuration reviewed included `dataset_config.json`, `simulation_config.json`, `evaluation_controller_registry.json`, `DT_GM_workday_dynamic_flow.sumocfg`, `in/flow/flows.flows.xml`, `evaluation_controller_registry.json`, `evaluation_suite_manifest.py`, `shared_evaluation_suite.py`, `shared_evaluation_prepared_input.py`, `shared_evaluation_assembler.py`, `shared_sumo_evaluation_engine.py`, `sumo_session_backend.py`, `dqn_evaluation_controllers.py`, `evaluation_event_sinks.py`, `evaluation_suite_aggregator.py`, and `evaluation_suite_report.py`.

Readiness/history evidence reviewed included `F11_final_evaluation_readiness_review.md`, `F13_demand_route_readiness_investigation.md`, `F16_consolidated_readiness_and_route_analysis.md`, `F17_F18_final_evaluation_readiness_report.md`, `F17_F18_eight_controller_manifest_draft.json`, `F19_DQN_checkpoint_compatibility_review.md`, `F20_DQN_training_evidence_and_candidate_review.md`, `F21_selected_checkpoint_tensor_compatibility_report.md`, `F22_all_seed_dqn_candidate_comparison.md`, `F23_final_dqn_seed_and_checkpoint_selection_report.md`, `F24_original_dqn_all_seed_comparison.md`, `F25_improved_dqn_all_seed_comparison.md`, `F26_stability_aware_all_seed_comparison.md`, `F27_adaptive_congestion_all_seed_comparison.md`, `F28_consolidated_dqn_selection_and_readiness_report.md`, and `F29_demand_route_resolution_and_approval_report.md`. The F4 timestamp audit and preserved E6 runtime findings are cited as prior evidence in those reports; this task did not rerun them.

## Changes and safety statement

**Created:** `F30_shared_evaluation_framework_readiness_audit.md` only.  
**Modified:** no source, configuration, registry, demand, network, route, calibrator, dataset, checkpoint, model, historical log, or previous report files.

No SUMO, SUMO-GUI, TraCI connection, duarouter, subprocess, simulation, training, evaluation, checkpoint loading, or pipeline execution occurred. The 192 tests were mock/fixture unit tests only. The framework is not ready for the final evaluation until the research-approved demand route and all four approved, verified DQN checkpoint assignments are settled, followed by controlled shared-engine validation.
