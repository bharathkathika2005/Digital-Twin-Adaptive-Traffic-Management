# F11 — Final Eight-Controller Evaluation Readiness Review

**Project:** `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`  
**Review type:** Read-only inspection of current code, configuration and artifacts  
**Overall verdict:** **NOT READY FOR EVALUATION**

## Executive summary

The shared framework has the single-strategy components and an eight-strategy manifest/orchestration/aggregation/reporting design. The current project is not ready for the final eight-controller evaluation. The four DQN registry entries have no selected checkpoint path or expected hash, and the project contains no concrete eight-run suite manifest specifying an approved demand input, solver seed, or output roots. More importantly, preserved shared-engine runs failed with route-generation errors using both original and candidate demand. No research-approved demand alternative is established by the inspected artifacts.

The existing prepared payload is currently valid against its workbook source, current effective dataset configuration and simulation configuration. This data readiness does not resolve SUMO demand readiness.

## Area verdicts

| Area | Status | Finding |
|---|---|---|
| Eight controllers and checkpoint mapping | **BLOCKED** | All four DQN registry checkpoint paths and hashes are null. Fixed-VSL entries are supplied by code, not checkpoint registry records. |
| Prepared dataset | **READY** | Schema 1 payload passes the existing loader, has 14 detector series × 1,441 records and 24 separate reporting labels; current source identity and config hashes match. |
| Demand and SUMO input files | **READY WITH GAPS** | Original configuration and referenced inputs exist and resolve; the original and experimental/candidate flows have preserved shared-engine route failures. Research approval is not represented. |
| Concrete suite plan and output isolation | **NOT VERIFIED** | No project `suite_manifest.json`; no selected common solver seed or per-strategy output roots to inspect for collisions. |
| Execution safety | **READY** | Prepared-evaluation and suite execution APIs default to `allow_execution=False`; policy loading has a separate default-false authorization. |

## Controller inventory

The eight IDs are represented by the four DQN family definitions plus `FIXED_STRATEGIES` in `shared_evaluation_assembler.py`. The canonical order is defined in `evaluation_suite_manifest.py` as `EXPECTED_STRATEGY_IDS`.

| Strategy | Family / architecture | Actions | Checkpoint selection | Status |
|---|---|---|---|---|
| `original` | DQN, 2 → 32 → 32 → 4 | 60, 80, 100, 120 km/h | `checkpoint_path=null`, `checkpoint_sha256=null` | **BLOCKED** |
| `improved` | DoubleDQN, 4 → 64 → 64 → 4 | 60, 80, 100, 120 km/h | `checkpoint_path=null`, `checkpoint_sha256=null` | **BLOCKED** |
| `stability_aware` | DoubleDQN, 4 → 64 → 64 → 4 | 60, 80, 100, 120 km/h | `checkpoint_path=null`, `checkpoint_sha256=null` | **BLOCKED** |
| `adaptive_congestion` | DoubleDQN, 4 → 64 → 64 → 4 | 60, 80, 100, 120 km/h | `checkpoint_path=null`, `checkpoint_sha256=null` | **BLOCKED** |
| `fixed_vsl_60` | Fixed VSL | 60 km/h | Not applicable | Configured in `FIXED_STRATEGIES` |
| `fixed_vsl_80` | Fixed VSL | 80 km/h | Not applicable | Configured in `FIXED_STRATEGIES` |
| `fixed_vsl_100` | Fixed VSL | 100 km/h | Not applicable | Configured in `FIXED_STRATEGIES` |
| `fixed_vsl_120` | Fixed VSL | 120 km/h | Not applicable | Configured in `FIXED_STRATEGIES` |

Checkpoint file existence and hash matching cannot be established for the four families because no path/hash is referenced by the active registry. No checkpoint was selected automatically or loaded. Static registry contracts list the original state as vehicle count/10 and mean speed/120; improved and stability-aware as those plus raw occupancy/100 and average halting/10; adaptive congestion uses vehicle count/23, mean speed/120, raw occupancy/0.1391 and maximum halting/10. The controller adapters expose the same four actions.

## Dataset readiness and provenance

Active `dataset_config.json` selects `workday_traffic.xlsx`; its reporting-label file path is null because the workbook-backed path retains its existing timestamp/worksheet behavior. The current payload is:

`prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0\prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json`

Read-only validation through `load_prepared_dataset_with_metadata()` and `verify_prepared_dataset_source()` established:

- Schema version: `1`.
- Dataset ID: `600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93`.
- Source workbook: `workday_traffic.xlsx`.
- Current workbook SHA-256: `b3357ae439bcd83b7185bca00f1e063c583f9652170fe11ac4916a2b396a7bde`.
- Payload file SHA-256: `cef15daa6f3dc09ceae3b5946eff33c0a84634078d9edfd8d92ee658f8caae7a`.
- Payload dataset-config hash: `55e6b3c305675387e6d558b0d91f0fb9e3628a959b58d600e39a3d2a70723a05`; matches the effective current config.
- Payload simulation-config hash: `77242c1c1df395c2216a89b1a6b366a6732c27e4cfcece1583d1c360da169135`; matches current `simulation_config.json`.
- Fourteen detector series each contain 1,441 records; reporting labels are a separate 24-item payload field.
- `dataset_registry.json` contains one record whose dataset ID, workbook content hash and resolved workbook path match the current payload/source identity.

These findings establish payload/source/config provenance as currently consistent. They do not validate live simulation measurements or traffic-demand routing.

## Demand and SUMO readiness

The original configuration `DT_GM_workday_dynamic_flow.sumocfg` references the Geneva network `in/motorway_GE_edges_300m_x16.net.xml` and has exactly one `additional-files` flow entry: `in/flow/flows.flows.xml`. `network_config.json` also lists that original flow exactly once. The configuration’s other additional inputs are the vehicle-type definitions, route distributions, detector definitions, seven calibrator files and motorway restrictions; all referenced network/configuration inputs inspected exist.

Current SHA-256 values recorded during this audit:

| Input | SHA-256 |
|---|---|
| `DT_GM_workday_dynamic_flow.sumocfg` | `38f161d8cf0b819f770bc624e66389ab94b668880b141350f57c97a50b5e9206` |
| `network_config.json` | `fb6e5317c5d07e6724f55daab258adcf614361398a332e95e874e79ab5736c88` |
| `simulation_config.json` | `38948a59796fcbdcd7273637789b4e58c68fd1bfcaa676170892ed52ccfba529` |
| `in/flow/flows.flows.xml` | `ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54` |
| `in/motorway_GE_edges_300m_x16.net.xml` | `024524aa47a77e818446c9eb6ce485738629f509b44413a7d5020facc1a19c6c` |
| `in/route/routesDistributions.rou.xml` | `a6b70aacf2ef69f60615baace70ab36306400c75d30718f92b253dc16ebc4863` |
| `in/add/vtype/vtype_distribution.add.xml` | `9051273021b7c203ba54d4258f40496f64d597f237e28275254bcb4441f2ed62` |

`simulation_config.json` specifies SUMO seed `28815`, 24 hours, 60-second decision intervals, 0.25-second simulation steps, control edge `N_ES149`, and actions `[60, 80, 100, 120]`. Static configuration validity is not equivalent to route validity or research approval.

Preserved execution evidence is adverse: the E6I original-demand test failed after one successful step with `Connection closed by SUMO`; its SUMO error context recorded the original-flow route issue at `S_NE8` → `S_NE13`. The E6L candidate-flow test also failed during route resolution for `flow_truck1_S_NE1.0`, reporting `S_NE11` → `S_NE12`. The candidate is experimental and not an approved research reconstruction. Neither artifact supports declaring either demand ready for the final evaluation. No alternative validated and research-approved demand selection is identified in this review.

## Suite, schedule, outputs and safety

`EvaluationSchedule` enforces the production 24-hour schedule as 1,440 60-second intervals, 240 steps per interval at 0.25 seconds, 345,600 steps total and 86,400 simulated seconds. `evaluation_suite_manifest.py` and `shared_evaluation_suite.py` require a common payload/configuration/demand selection, SUMO seed, solver seed policy, eight unique strategy IDs, and strategy-specific unique output roots. The preflight and orchestration code validates these selections before execution and fails closed. However, no suite plan/manifest currently exists in the project, so no actual common seed policy or output-root collision check has been completed.

The aggregator (`aggregate_evaluation_suite()`) and final report generator (`generate_evaluation_suite_report()`) require completed and validated suite outputs; they cannot establish readiness in the absence of completed results. Those outputs do not exist as a completed eight-controller comparison.

The prepared execution API `execute_prepared_shared_evaluation(..., allow_execution=False)` and suite API `execute_evaluation_suite(..., allow_execution=False)` default to disabled. DQN policy loading is a distinct step, `verify_suite_inference_policies(..., allow_checkpoint_loading=False)`, and is likewise default-deny. This review did not call any of these APIs. No actual suite execution was attempted.

## Blockers and required next actions

| Blocker | Evidence | Why it prevents/limits evaluation | Next action | User approval required? |
|---|---|---|---|---|
| Four DQN checkpoints are unselected | All four registry `checkpoint_path` and `checkpoint_sha256` fields are null. | Required trained policies cannot be matched to the four DQN adapters or verified. | Owner explicitly selects the intended existing checkpoint path and expected SHA-256 for each family; then run the approved verification phase without auto-discovery. | Yes |
| No research-approved demand is established | Original demand is configured but has a preserved shared-engine route failure; experimental candidate also failed and is explicitly non-authoritative. | A comparative evaluation cannot proceed on an unvalidated or unapproved demand scenario. | Determine and approve the exact research demand/configuration, resolving route validity through an independently authorized engineering process. | Yes |
| No concrete suite plan/output roots | No `suite_manifest.json` is present in the project root; no actual solver seed or eight output roots are selected. | Fairness, reproducibility and collision safety cannot be verified for a specific planned run. | After checkpoints and demand are resolved, prepare a manifest with shared inputs/seeds/schedule and eight absent isolated roots; inspect preflight before authorization. | Yes |

## Files and evidence inspected

- `evaluation_suite_manifest.py` — `EXPECTED_STRATEGY_IDS`, `EvaluationSuitePlan`, `preflight_suite()`, manifest status/completion validation.
- `shared_evaluation_suite.py` — `prepare_evaluation_suite()`, `verify_suite_inference_policies()`, `execute_evaluation_suite()`.
- `evaluation_suite_aggregator.py` — `aggregate_evaluation_suite()` validation contract.
- `evaluation_suite_report.py` — `generate_evaluation_suite_report()` completed-suite requirement.
- `shared_evaluation_prepared_input.py` — `_validate_payload_provenance()`, `load_verified_inference_policy()`, `execute_prepared_shared_evaluation()`.
- `dqn_evaluation_controllers.py`, `evaluation_controller_registry.json`, `shared_evaluation_assembler.py` — adapter contracts, DQN specs and fixed-VSL mapping.
- `dataset_config.json`, `dataset_registry.py`, `dataset_registry.json`, `prepared_dataset_io.py`, the prepared payload, and `workday_traffic.xlsx` — current payload/source/config identity.
- `network_config.json`, `simulation_config.json`, `DT_GM_workday_dynamic_flow.sumocfg`, original flow/network/route/type/restriction/detector/calibrator inputs.
- Preserved E6I report: `C:\Users\bhara\AppData\Local\Temp\dtgm_e6i_fixed80_original_c0e4a36b497f45eba9d640946fc23957\fixed_vsl_80_a245f1a0d4\e6i_fixed80_original_c0e4a36b497f45eba9d640946fc23957\E6I_execution_report.md`.
- Preserved E6L report: `C:\Users\bhara\AppData\Local\Temp\dtgm_e6l_candidate_smoke_6fa634f031314b3199634902b271692d\fixed_vsl_80_a245f1a0d4\e6l_candidate_smoke_6fa634f031314b3199634902b271692d\E6L_execution_report.md`.

## Safety statement

This review did not modify existing project inputs, configurations, registries, datasets, checkpoints, models, logs or historical outputs. No checkpoint was loaded or tensor-inspected. No SUMO, SUMO-GUI, TraCI, duarouter, pipeline, training, evaluation or simulation was run. Only the new readiness reviewer’s synthetic unit tests and AST parsing were run.
