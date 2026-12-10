# F16 — Consolidated Route Failure Analysis and Evaluation Readiness Review

**Review scope:** static source/XML inspection and read-only review of preserved diagnostic reports/results. No SUMO, TraCI, duarouter, tests, project scripts, checkpoints, training, evaluation, or pipeline was executed.

## Overall verdict: NOT READY FOR EIGHT-CONTROLLER EVALUATION

The shared evaluation framework supports planning and executing eight strategies, and the prepared dataset has previously passed provenance validation. The evaluation remains blocked because (1) neither original demand nor the F14 engineering candidate has demonstrated reliable shared-engine route resolution, and no research-approved demand decision is documented; and (2) all four checkpoint registry selections are null. F12 identifies plausible seed-123 inference-model candidates, but the owner has not approved seeds and the registry has no pinned paths or hashes. Tensor-level compatibility has not been checked.

The leading route-related hypothesis is that the zero-speed S_NE11 truck `setFlow()` payload may be involved. The E6S/E6V contrast supports investigating it, but the evidence is from individual runs and does not prove causation. It is unsafe to change the route, demand, or calibrator behavior based on this review alone.

## A. Route failure comparison

### Current original and F14 flow declarations

Static XML inspection of `in/flow/flows.flows.xml` and `experimental_routes_f14_sne1/flows.flows.f14_sne1.xml` confirms these paired declarations:

| Flow | Type | Time | Demand | From / via / to | Departure settings |
|---|---|---|---|---|---|
| `flow_car1_S_NE1` | `vtype_car1` | `[0,86400)` | probability `0.07` | `S_NE1` / `S_NE2 S_NE5 S_NE6 S_NE8 S_NE11 S_NE12` / `S_NE13` in F14; original via is `S_NE2 S_NE6 S_NE8` | `departPos="free"`, `departSpeed="max"` |
| `flow_truck1_S_NE1` | `vtype_truck1` | `[0,86400)` | probability `0.03` | Same F14 sequence; original via is `S_NE2 S_NE6 S_NE8` | `departPos="free"`, `departSpeed="max"` |

F14 adds `S_NE5`, `S_NE11`, and `S_NE12` to each original via list. The F14 file is a separate engineering artifact, SHA-256 `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5`; it is not research-approved. Its target flow ID remains `flow_truck1_S_NE1.0` at runtime.

The relevant network file is `in/motorway_GE_edges_300m_x16.net.xml`. It contains three external `S_NE11`→`S_NE12` connections, lane 0→0, 1→1, and 2→2, through internal lanes `:J101_0_0`, `:J101_0_1`, and `:J101_0_2`. All three lanes on both external edges permit `truck` and `passenger`. This establishes static lane connectivity/permission. It does not explain why some SUMO runs report no connection for that segment. The original declaration also omits intermediate edges between its waypoints; E6I independently recorded an original-demand failure at `S_NE8`→`S_NE13`.

### Successful and failing evidence

| Diagnostic | Route/demand and relevant intervention | Observed result | What it establishes / limitation |
|---|---|---|---|
| E6L shared-engine | Candidate file hash `76e4…173e5`; all 14 shared-engine Python calibrator updates | Failed after one successful step at 0.25 s. SUMO reported no connection `S_NE11`→`S_NE12` and invalid route for target truck. | Same engineering candidate failed through the shared engine; does not isolate which callback or SUMO interaction mattered. Preserved report: `C:\Users\bhara\AppData\Local\Temp\dtgm_e6l_candidate_smoke_6fa634f031314b3199634902b271692d\fixed_vsl_80_a245f1a0d4\e6l_candidate_smoke_6fa634f031314b3199634902b271692d\E6L_execution_report.md`. |
| E6R | Earlier experimental flow `experimental_routes\flows.flows.experimental.xml`, hash `e7078a…b9cf5`; S_NE11 Python car call only; truck Python call omitted; XML truck calibrator remained loaded | Target observed as `vtype_truck11`, traversed `S_NE1→S_NE2→S_NE5→S_NE6→S_NE8→S_NE11→S_NE12→S_NE13`, arrived at 56.25 s. | Route resolved in this isolated run. It differs from F15C in flow-file content/hash and in calibrator callback set. Not a controlled same-context proof. Report: `C:\Users\bhara\AppData\Local\Temp\dtgm_e6r_sne_car_only_20261123_a238b82d0d8e41f0ae2a67a84fe9a3b9\E6R_execution_report.md`. |
| E6S | Earlier experimental flow; truck-only Python S_NE11 update `0 veh/h, 0 m/s`; car call and other 12 updates omitted | Reproduced route failure after one step; target type was unknown and target was not observed. | Zero/zero call is associated with failure in this run, but not proven causal. Report: `C:\Users\bhara\AppData\Local\Temp\dtgm_e6s_sne_truck_only_20261123_2bea146bb41b47dd85470cec36423518\E6S_execution_report.md`. |
| E6U | Earlier experimental flow; truck-only update `180 veh/h, 27.78 m/s` | Target observed as `vtype_truck11`, took the candidate route, arrived at 56.25 s; run stopped at arrival. | Positive-flow/positive-speed call succeeded in this run. It did not run the full 120-second cap. Report: `C:\Users\bhara\AppData\Local\Temp\dtgm_e6u_sne_truck_xml_values_fb6c3f725e2243eea89082e5c73ffd63\E6U_execution_report.md`. |
| E6V | Earlier experimental flow; truck-only update `0 veh/h, 27.78 m/s` | Target observed as `vtype_truck11`, took the candidate route, arrived at 56.25 s; run continued to 120 s/480 steps without the route error. | Zero flow alone did not reproduce the failure in this run; positive speed with zero flow passed. This makes zero speed a stronger suspect than zero flow, not a causal conclusion. Report: `C:\Users\bhara\AppData\Local\Temp\dtgm_e6v_sne_zero_flow_positive_speed_89022a5db108438fb32dd53ff9b6466b\E6V_execution_report.md`. |
| F15C / F15D | F14 flow hash `76e4…173e5`; shared diagnostic called all 14 Python updates, then initial routing, then VSL 80 km/h before stepping | All 14 `setFlow()` calls succeeded. S_NE11 truck update was `0 veh/h, 0 m/s`. Target route error recurred; one step completed at 0.25 s, process exit code 1. Target subtype/route were not captured. | Strongly resembles the E6S zero/zero condition, but also uses full shared-engine callback ordering and the F14 flow. It cannot alone distinguish calibrator effect from context/randomness. F15D results JSON reports session closed, TraCI label released, cleanup error null, and unchanged input hashes. |

F15C stdout/log show the network and all configured inputs loaded; stderr and `sumo.log` report:

```text
Warning: No connection between edge 'S_NE11' and edge 'S_NE12' found.
Error: Vehicle 'flow_truck1_S_NE1.0' has no valid route from edge 'S_NE11' to stop edge 'S_NE12'.
Quitting (on error).
```

The run-local config loads the F14 candidate through `additional-files`, with vehicle types, route distributions, candidate flow, detector overlay, seven calibrators, and restrictions in that order. F15D records process exit code 1 and the subsequent TraCI `Connection closed by SUMO` exception. Its JSON has `completed_simulation_steps=1`, final time `0.25`, target record absent, all 14 calls succeeded, and the protected input hash maps match. Thus the immediate connection loss follows SUMO's route-related termination; subtype and exact route construction state remain unknown.

### Calibrator definition and route interaction

`in/add/cali/cali_S_NE_edge.add.xml` defines `route_cali_S_NE11` as `S_NE11 S_NE12 S_NE13`. XML S_NE11 car/truck calibrators use edge `S_NE11`, position 0, and this route. The XML truck interval `[0,60)` is 180 veh/h at 27.78 m/s, type `vtype_truck1`. E6R observed XML-generated truck calibrator vehicles on that route even though it omitted the Python truck update. Therefore, XML calibrator routes can use the same segment while the target flow's route result varies by diagnostic; geographic proximity alone is not being used as evidence of interaction.

The shared calibrator adapter constructs 14 updates and calls session-owned `connection.calibrator.setFlow()` before the routing and VSL callbacks and before the first simulation step. F15C records the S_NE11 truck update as zero flow and zero speed. API success means SUMO accepted the command; it does not prove vehicle insertion or rule out subsequent interaction. The E6U/E6V/E6S contrast makes the zero-speed value a plausible leading factor, but one run per setting, different callback subsets, stochastic type/departure selection, and different stopping conditions prevent causal attribution.

### Route verdict and disposition of F14

**Route issue classification: UNRESOLVED.** Confirmed facts are that original-demand shared evaluation failed on the original sparse waypoints, F14/candidate shared runs failed at S_NE11→S_NE12, while earlier isolated runs resolved the same observed candidate path. Static network connectivity permits trucks across S_NE11→S_NE12, so the error is not explained by absence of the declared external connection or a truck lane permission exclusion.

Retain F14 as an **unverified engineering experiment** for diagnosis only. Do not promote it to research demand, discard it as inherently invalid based only on the shared-run discrepancy, or silently substitute another route. No authoritative route intent or production correction is established.

## C. Checkpoint inventory and selection status

The F12 audit records the following one-per-family candidate recommendations. This review confirmed that the files exist and their current SHA-256 values match F12. No checkpoint was deserialized and no tensor compatibility is claimed.

| Family / registry ID | F12 candidate (not owner-approved) | Current existence / size / SHA-256 | Active registry mapping | Status |
|---|---|---|---|---|
| Original DQN / `original` | `prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` | Exists; 30,921 bytes; `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | `checkpoint_path=null`, `checkpoint_sha256=null` | F12 source/log mapping supports this as a candidate; registry selection and tensor check pending. |
| Improved / `improved` | `dqn_vsl_improved_model_seed123.pth` | Exists; 86,469 bytes; `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Both null | Candidate from seed-123 family training script/log; seed approval and tensor check pending. |
| Stability-aware / `stability_aware` | `dqn_vsl_stability_aware_model_seed123.pth` | Exists; 86,721 bytes; `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | Both null | Candidate from seed-123 family training script/log; seed approval and tensor check pending. |
| Adaptive-congestion / `adaptive_congestion` | `dqn_vsl_adaptive_congestion_model_seed123.pth` | Exists; 86,865 bytes; `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | Both null | Candidate from seed-123 family training script/log; seed approval and tensor check pending. |

The active `evaluation_controller_registry.json` contains exactly these four DQN families, but all checkpoint path/hash fields are null under its explicit-selection policy. F12 identifies other seeds for Improved, Stability-Aware, and Adaptive families; seed 123 is not selected by this report. F12 also notes source-derived wrapper/architecture expectations only; serialized keys and tensor shapes remain unverified. Owner approval is required for each family/seed before registry assignment and the separately authorized verified-policy loading phase.

## D. Eight-controller readiness

| Area | Status | Evidence and blocker |
|---|---|---|
| Prepared dataset | **READY, subject to current re-preflight** | Prepared payload exists at `prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0\prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json` (487,917 bytes). F11 reports 14 detector series × 1,441 records, 24 independent labels, and matching current workbook/config provenance via existing validators/registry. This review did not rerun payload validation. |
| Original demand | **BLOCKED for evaluation** | Base `DT_GM_workday_dynamic_flow.sumocfg` references `in/flow/flows.flows.xml` in additional-files. F13/E6I record a shared-engine original-demand failure. It is present and resolves as a file, but is not demonstrated route-safe in this execution path. |
| F14 demand | **BLOCKED for research use; engineering-only** | Explicit candidate hash is pinned and the two S_NE1 vias are expanded, but F15C shared execution failed. It has no research approval. Earlier route success used a different context/flow artifact and does not validate F14 full-day shared evaluation. |
| Eight controller definitions | **READY as code definitions** | `evaluation_suite_manifest.py` defines the exact eight IDs: `original`, `improved`, `stability_aware`, `adaptive_congestion`, `fixed_vsl_60`, `fixed_vsl_80`, `fixed_vsl_100`, `fixed_vsl_120`. Assembler provides four fixed strategies and four DQN adapters. This is registration/configuration evidence, not runtime success. |
| DQN checkpoint choices | **BLOCKED** | Four F12 candidate files exist and match listed hashes, but active registry assignments are null; no owner seed approvals and no tensor-level verification. Fixed strategies need no checkpoint. |
| Suite plan and output roots | **NOT READY / NOT VERIFIED** | F11 reports no concrete suite manifest selecting approved demand, solver seed policy, and eight output roots. F7/F8 preflight/orchestration code is present and requires consistent inputs and isolated roots, but an actual approved plan and collision checks are absent. |
| Schedule and fairness contract | **READY in code; plan-specific checks pending** | Production schedule is 24 hourly sessions, 60-second decisions, 0.25-second simulation step (240 steps per decision; 345,600 steps/86,400 seconds). A concrete suite still must pin common payload, demand, SUMO seed/config and solver seed policy. DQN feature/observation/reward contracts differ by family and should remain as defined; rewards are not cross-family comparable. |
| Output aggregation/reporting | **READY only after complete results** | `aggregate_evaluation_suite()` and `generate_evaluation_suite_report()` validate completed suites and consume comparison/metrics/action-distribution products. They cannot make partial/failed runs evaluable. No completed eight-run dataset exists. |
| Execution safety | **READY in code** | `prepare_evaluation_suite()` is preparatory; `execute_evaluation_suite(..., allow_execution=False)` defaults deny. Policy verification/loading has a separate explicit gate. Keep those gates intact. |

The original configuration, network, route distributions, vehicle-type distribution, seven calibrator files, restrictions, and detector inputs exist, but existence/configuration validity does not establish a research-approved runnable demand. No final evaluation should start until demand selection and runtime route behavior are resolved.

## E. Shortest safe completion plan

1. **Make the demand decision:** research owner/supervisor confirms the intended S_NE1 route/demand semantics or approves a clearly specified alternative scenario. Keep original and F14 files unchanged until that decision. If more diagnosis is needed, use a separately authorized one-factor engineering test; current strongest discriminator is the S_NE11 truck speed value (zero versus positive at zero flow), but it is not a production fix.
2. **Approve four existing checkpoint selections:** owner selects one path/seed per DQN family. F12 candidates can inform that decision; this report does not choose seeds. Record explicit path and SHA-256 in the registry only after approval.
3. **Verify policies without SUMO:** use the existing authorized inference-policy verification/loading phase to validate each pinned checkpoint wrapper and tensor architecture before any session can start. Fail the whole suite if any one fails.
4. **Prepare and preflight one suite manifest:** use one validated prepared payload, approved demand choice, common SUMO/network/configuration and seed, common production 24-hour schedule, documented solver seed policy, and eight distinct new output roots. Reject any existing/colliding path; retain default-deny execution.
5. **Obtain explicit evaluation authorization and execute once under the approved plan.** Do not include engineering-only route alternatives as research demand unless explicitly approved as a separate scenario.
6. **Aggregate only after all eight runs complete successfully:** run the existing aggregator and final report generator against the completed manifest. Preserve per-strategy outputs and report missing metrics/limitations; do not compare reward values across reward contracts.

## Evidence inventory and limits

Reviewed current `DT_GM_workday_dynamic_flow.sumocfg`, original and F14 S_NE1 flow definitions, network connections/lanes around S_NE11/S_NE12, S_NE11 calibrator XML, `evaluation_controller_registry.json`, suite manifest/orchestration/aggregator/report source, and `F12_dqn_checkpoint_selection_audit.md`, `F13_demand_route_readiness_investigation.md`, `F15D_SUMO_connection_failure_investigation.md`, and `F11_final_evaluation_readiness_review.md`. Also reviewed preserved E6L/E6R/E6S/E6U/E6V reports and E6W consolidated findings in their exact temporary paths listed above.

F11's payload provenance outcome is cited as existing validation evidence; no payload loader or project script was invoked in this review. Checkpoint files were hash-read only. SUMO outcomes are prior preserved runtime evidence; this task performed no runtime validation. No files other than this requested report were created or changed, and no historical artifacts were modified.
