# F17–F18 — Final Evaluation Readiness Report

**Verdict: NOT READY FOR EVALUATION**

This preparation verified the four F12 checkpoint candidates by file hash and prepared a non-operational eight-controller manifest draft. It did not run the suite preflight or alter the active controller registry. Evaluation remains blocked by unresolved demand/route readiness, checkpoint approval and registry mapping, and an unselected ramp-flow solver seed.

## 1. Checkpoint verification

Files were read only for existence, size, modification timestamp, and SHA-256. The current hashes match the values recorded in F12. None was deserialized; tensor names, tensor shapes, and load compatibility remain unverified.

| Family / registry ID | Candidate from F12 (proposal only) | Current file evidence | Training/provenance evidence | Selection status |
|---|---|---|---|---|
| Original DQN / `original` | `prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` | Exists; 30,921 bytes; modified `2026-11-20 11:51:14.1400007 UTC`; SHA-256 `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` (match) | F12 maps the saved final-model path to `DT_GM_workday_dynamic_flow.py`, `dqn_agent.py`, seed 42, and a colocated reward-v2 log/checkpoint. The report says the log has 1,416 rows and ends at epsilon 0.05. | **PENDING APPROVAL**; seed 42 is not selected by this report. |
| Improved / `improved` | `dqn_vsl_improved_model_seed123.pth` | Exists; 86,469 bytes; modified `2026-11-08 18:14:13.1649422 UTC`; SHA-256 `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` (match) | F12 maps it to `DT_GM_DQN_improved_training_seed123.py` and `dqn_training_log_improved_seed123.csv` (1,392 rows); the source permits early dataset exhaustion. | **PENDING APPROVAL**; seed 123 is not selected. |
| Stability-aware / `stability_aware` | `dqn_vsl_stability_aware_model_seed123.pth` | Exists; 86,721 bytes; modified `2026-11-10 08:12:19.2698451 UTC`; SHA-256 `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` (match) | F12 maps it to `DT_GM_DQN_stability_aware_training_seed123.py` and the matching seed-123 log (1,392 rows); source permits early dataset exhaustion. | **PENDING APPROVAL**; seed 123 is not selected. |
| Adaptive-congestion / `adaptive_congestion` | `dqn_vsl_adaptive_congestion_model_seed123.pth` | Exists; 86,865 bytes; modified `2026-11-10 13:27:46.8691399 UTC`; SHA-256 `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` (match) | F12 maps it to `DT_GM_DQN_adaptive_congestion_training_seed123.py` and the matching seed-123 log (1,392 rows); source permits early dataset exhaustion. | **PENDING APPROVAL**; seed 123 is not selected. |

The corresponding scripts and logs named above currently exist. F12 found other seed-21 and seed-42 final models for Improved, Stability-Aware, and Adaptive; those are distinct files with different hashes and constitute competing seed choices. F12 also identified multiple Original-family artifacts, including legacy and reward-v3 files and a root-level same-name reward-v2 model with weaker provenance. The four listed candidates are not duplicates of one another; alternatives must not be silently substituted. The active `evaluation_controller_registry.json` still has `checkpoint_path: null` and `checkpoint_sha256: null` for all four families. Registry assignments require explicit owner approval for each intended model/seed, followed by the framework's separate, explicitly authorized policy-verification/loading phase before any SUMO session.

## 2. Proposed eight-controller manifest

Created a clearly marked draft at:

`F17_F18_eight_controller_manifest_draft.json`

It follows the field names and strategy ordering used by `EvaluationSuitePlan` and schema version 1. It is explicitly marked `draft_only: true` and `operational_manifest: false`; **do not pass it to suite execution**. The four proposed checkpoint paths/hashes appear only as `unapproved_candidate` notes. Every strategy's actual `checkpoint_path` and `checkpoint_sha256` remain null. The demand selection, flow override choice, and ramp-flow solver seed are also null and explicitly marked unresolved. Fixed-VSL entries contain their fixed speeds (60, 80, 100, and 120 km/h).

The draft preserves the configured production context: control edge `N_ES149`, decision interval 60 seconds, SUMO step 0.25 seconds, 24 hours, 1,440 intervals, 240 steps per interval, 345,600 total steps, and 86,400 seconds. It embeds the current dataset, network, traffic-group, and simulation configurations as snapshots. Its dataset reference is the prepared payload listed below, and its SUMO seed is the configured `28815`; the solver seed remains unresolved.

Proposed suite root:

`C:\Users\bhara\AppData\Local\Temp\f17f18_suite_draft_96b969679ec748a7bd6ed559417f7b25`

The suite root, session output base, and all eight strategy roots were checked absent. **No suite/output directory was created.** These proposed paths are not authorization to execute. No `SuiteManifestStore.create()`, `preflight_suite()`, `prepare_evaluation_suite()`, or execution API was called; the F7 preflight has not been run.

## 3. Demand and route readiness

| Demand choice | Evidence | Status |
|---|---|---|
| Original Scenario-II flow: `in/flow/flows.flows.xml` | F13 and F11 record a shared-engine failure on the original S_NE1 truck route, including the `S_NE8`→`S_NE13` connection warning. The base config references the original flow as an additional file. | **BLOCKED** for evaluation until route behavior and demand decision are resolved. File existence and configuration reference do not establish runtime validity. |
| F14 candidate: `experimental_routes_f14_sne1/flows.flows.f14_sne1.xml` | Hash `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5`. The proposed S_NE1 route adds `S_NE5`, `S_NE11`, and `S_NE12`. F15C/F15D records the shared diagnostic failing on `S_NE11`→`S_NE12`; earlier isolated E6R/E6U/E6V runs traversed the same broad candidate corridor under differing configurations and calibrator calls. | **BLOCKED** as a final research demand; engineering-only and not research-approved. |

The network XML has lane-level S_NE11→S_NE12 connections and truck permissions, but this does not reconcile SUMO's runtime route errors. E6S/E6V makes zero speed on the Python S_NE11 truck update a hypothesis to investigate, not an established cause. No route candidate is created or substituted here. The current demand cannot be declared able to pass shared-engine route validation based on available evidence.

## 4. Dataset and framework status

**Prepared dataset:**

`prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0\prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json`

The file exists (487,917 bytes), SHA-256 `cef15daa6f3dc09ceae3b5946eff33c0a84634078d9edfd8d92ee658f8caae7a`. F11's existing validation evidence identifies dataset `600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93`, 14 detector series × 1,441 records, 24 separately represented reporting labels, and provenance/config matches to the workbook and effective config. No dataset loader or project validation script was rerun for F17–F18. Payload/schema readiness is separate from SUMO demand-route readiness.

Framework source status:

- The canonical eight strategy IDs are present in `evaluation_suite_manifest.py`; four DQN adapters and four fixed-VSL strategies are assembled by the current framework.
- `shared_evaluation_suite.py` contains suite preparation, policy verification (checkpoint-loading authorization defaults false), and execution (`allow_execution=False` by default). Fail-closed suite preflight is implemented but was **not invoked** here because demand, checkpoint, solver-seed, and output-plan inputs remain unresolved.
- `evaluation_suite_aggregator.py` and `evaluation_suite_report.py` implement completed-suite aggregation/reporting. They require completed validated runs; no eight-controller completed result set exists.
- The active registry is unchanged. The draft uses separate proposed output roots and does not create or claim any strategy result.

## 5. Final readiness table

| Requirement | Status | Evidence | Required action |
|---|---|---|---|
| Dataset | **READY** | Existing F11 provenance and schema validation; payload exists and its current content hash was read. | Repeat the existing provenance preflight when constructing an approved suite plan. |
| Demand route | **BLOCKED** | Original demand failed in shared execution; F14 engineering candidate also failed there and has no research approval. | Resolve/approve the exact research demand and establish shared-engine route readiness in a separately authorized engineering step. |
| Four DQN checkpoints | **PENDING APPROVAL** | Four candidate files exist and current hashes match F12, but choices are not approved and tensors are not verified. | Owner explicitly approves one path/seed per family; then perform the authorized inference-policy verification phase. |
| Registry | **BLOCKED** | Four DQN `checkpoint_path` and `checkpoint_sha256` entries are null. | After approval, pin each exact path/hash; do not auto-discover or substitute. |
| Manifest | **BLOCKED** | A draft exists with null demand, checkpoint selections, and solver seed; it is deliberately non-operational. | Resolve values and create a new suite manifest using the F7 API under a fresh absent root. |
| Preflight | **NOT VERIFIED** | Fail-closed preflight code exists; this task did not invoke it. | Run it only after all required decisions and explicit paths/seeds are available; require zero errors before authorization. |
| Aggregation | **READY** | Aggregator implementation validates eight completed, consistent strategies and source schemas. | Use only after all eight runs are completed and validated. |
| Final report generator | **READY** | Report generator requires completed validated aggregator outputs and refuses incomplete suites. | Generate only after successful aggregation. |

**Overall: NOT READY FOR EVALUATION.**

## 6. Shortest remaining completion sequence

1. **User approval decisions:** research owner resolves/approves the demand route/scenario; owner approves one existing checkpoint path and seed for each DQN family. These are distinct decisions; this report does not select them.
2. **Static verification:** pin approved paths/hashes in the registry, verify source/config contracts and current hashes, choose and document one solver seed policy, and assemble a final plan with common payload/configuration/SUMO seed/schedule plus eight unique roots. Do not treat the draft as an active manifest.
3. **Runtime verification:** before the suite, complete only the narrowly scoped, separately authorized route/calibrator validation required for the approved demand. Then run the separate authorized DQN policy verification/loading phase; a single policy failure must block all sessions.
4. **Preflight and authorization:** run the suite-wide fail-closed preflight on the resolved manifest, verify all output roots remain absent, and obtain explicit authorization for actual suite execution.
5. **Evaluation and results:** execute the complete 24-hour eight-controller suite under identical demand/configuration/seeds/schedule, then aggregate only completed results and generate the final report. Keep engineering-only diagnostics separate from research-valid results.

## Scope and safety

Created only `F17_F18_final_evaluation_readiness_report.md` and the separate non-operational `F17_F18_eight_controller_manifest_draft.json`. The production registry, source code, demand, network, calibrators, dataset, checkpoints, historical logs, and reports were not changed. No checkpoint was loaded or deserialized. No SUMO, TraCI, project script, test, duarouter, simulation, training, evaluation, or pipeline was run. No manifest preflight or suite preparation/execution API was called.
