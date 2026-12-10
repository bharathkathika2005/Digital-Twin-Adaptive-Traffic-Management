# F14 — Engineering Route Experiment Preparation

**Run mode:** `ENGINEERING_ONLY_NOT_RESEARCH_APPROVED`  
**Preparation only:** No SUMO configuration was generated for execution and no runtime test was run.

## 1. Files prepared

| File | Purpose |
|---|---|
| `experimental_routes_f14_sne1/flows.flows.f14_sne1.xml` | Isolated copy of the original 16-flow XML, with only the S_NE1 car/truck `via` values changed |
| `experimental_routes_f14_sne1/f14_experimental_evaluation_config.json` | Declarative shared-engine override plan; records the base config, absolute flow override, hash, and effective additional-file order |
| `experimental_routes_f14_sne1/F14_engineering_route_experiment_preparation.md` | This preparation report |

The directory did not exist before preparation and was created without overwriting an existing experimental directory.

## 2. Input hashes and changes

| Input | SHA-256 |
|---|---|
| Original `in/flow/flows.flows.xml` | `ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54` |
| Candidate `experimental_routes_f14_sne1/flows.flows.f14_sne1.xml` | `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5` |

This candidate hash matches the E6L S_NE1 candidate hash. The E6L shared-engine report records that candidate as failing route resolution for `flow_truck1_S_NE1.0`. Therefore an unchanged repeat of the same candidate with the same callback conditions is not a useful next test; a later run needs a clearly stated changed diagnostic factor, or should avoid repeating the already failed setup.

The original flow file hash was checked again after preparing the copy and still matches the recorded original hash. The candidate contains 16 flows with unique IDs. XML parsing and per-flow attribute comparison confirmed that only the `via` values for these two flows differ:

| Flow ID | Original `via` | Candidate `via` | Other attributes |
|---|---|---|---|
| `flow_car1_S_NE1` | `S_NE2 S_NE6 S_NE8` | `S_NE2 S_NE5 S_NE6 S_NE8 S_NE11 S_NE12` | Preserved |
| `flow_truck1_S_NE1` | `S_NE2 S_NE6 S_NE8` | `S_NE2 S_NE5 S_NE6 S_NE8 S_NE11 S_NE12` | Preserved |

The remaining 14 flow definitions, including all S_NE2 and S_NE3 flows, retain their parsed attributes. The two S_NE1 entries retain their IDs, types (`vtype_car1` / `vtype_truck1`), `[0,86400)` interval, probabilities (`0.07` / `0.03`), `from="S_NE1"`, `to="S_NE13"`, `departPos="free"`, and `departSpeed="max"`.

## 3. Static candidate validation

Candidate path:

`S_NE1 → S_NE2 → S_NE5 → S_NE6 → S_NE8 → S_NE11 → S_NE12 → S_NE13`

All eight edges exist in `in/motorway_GE_edges_300m_x16.net.xml`. Each of the seven consecutive edge pairs has at least one external-edge connection record. The network lanes on the candidate edges include both `passenger` and `truck` in their `allow` sets. Connection records for the final segment pair are at network XML lines 1856–1862 (`S_NE11→S_NE12` and `S_NE12→S_NE13`); `S_NE8→S_NE11` is at line 1876. Internal via lanes are recorded in the connection elements.

This is static connectivity and permission evidence only. It does not guarantee that SUMO will accept this flow during simulation, nor establish that the candidate represents the research route.

## 4. Shared-engine override compatibility

The explicit override is supported by the current implementation:

- `build_prepared_shared_evaluation()` in `shared_evaluation_prepared_input.py` accepts `flow_file_override` and forwards it to `build_shared_evaluation()`.
- `build_shared_evaluation()` in `shared_evaluation_assembler.py` validates the override and passes the resolved path into `SumoSessionFactory`.
- `SumoSessionFactory` in `sumo_session_backend.py` passes the override to each `SumoSession`.
- `SumoSession.__init__()` validates the flow XML, protects it from output collisions, and adds it to protected inputs.
- `SumoSession._prepare_run_files()` finds exactly one original `flows.flows.xml` additional-file entry and replaces that entry in the run-local SUMO config. It raises if the original entry is missing or ambiguous. Other additional-file inputs retain their order.

The prepared override path is absolute:

`C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\experimental_routes_f14_sne1\flows.flows.f14_sne1.xml`

The declarative JSON config records the run-local network path and all twelve effective additional-file paths in original order, with only the flow entry replaced by the candidate. It is a plan, not a runnable SUMO `.sumocfg`; the backend creates the actual run-local `.sumocfg` during authorized execution. The original SUMO config and its original flow reference are unchanged.

The prepared payload used in the prior E6I context exists at:

`prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0/prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json`

Its provenance was not revalidated as part of F14; a later authorized test must perform normal prepared-input provenance validation again.

## 5. Proposed controlled runtime procedure

No execution is authorized by this preparation. A later separately authorized test should:

1. Before execution, choose and document the single diagnostic question. Recheck both flow hashes, candidate XML structure, every source path, payload provenance, and collision-free output locations. Do not silently reuse the failed E6L setup.
2. For a standard shared-engine candidate assessment, build exactly one prepared evaluation with the validated payload at the path above, `strategy_id="fixed_vsl_80"`, `schedule=EvaluationSchedule.three_interval_integration_test()`, and `flow_file_override` set to the absolute candidate path in the JSON plan. Keep all other production inputs and settings unchanged.
3. Use a fresh disposable output base. A proposed base checked absent during this preparation is `C:\Users\bhara\AppData\Local\Temp\dtgm_f14_sne1_762d9c65f474455e9615aabc9c61ac0a`; it was not created, and it must be rechecked before any later use.
4. Require separate execution authorization before calling `execute_prepared_shared_evaluation(prepared, allow_execution=True)`. Run once only. Preserve the run-local config, SUMO log/stdout/stderr where available, events, detector outputs, errors, cleanup status, and before/after source hashes.
5. Treat the run as engineering-successful only if it completes all three intervals (180 seconds / 720 steps), has no route/runtime error, and records the target truck's route if generated. If the probability-based target is not generated, its route status is inconclusive. A successful short run is not full-day or research validation.

The production assembler uses the existing shared schedule and wires the production calibrator adapter. Select a bounded schedule only through an already supported schedule; do not shorten or modify production timing as part of F14.

## 6. S_NE11 calibrator follow-up plan and limitation

`in/add/cali/cali_S_NE_edge.add.xml` defines `route_cali_S_NE11` as `S_NE11 S_NE12 S_NE13`. Its truck calibrator `caliTruck1_S_NE11_0` is placed on edge `S_NE11`, position `0`, with type `vtype_truck1`; its first XML interval is `[0,60)`, 180 vehicles/hour at 27.78 m/s, using `departPos="random_free"` and `departSpeed="max"`.

The shared engine does **not** expose an option to omit the Python calibrator callback: `SharedEvaluationAssembly.engine_arguments()` in `shared_evaluation_assembler.py` always supplies `self.calibrator_adapter.update`. Therefore an XML-only comparison cannot be selected through the ordinary production assembler API. A future isolated session-level diagnostic could keep the original XML untouched and compare:

| Case | Python S_NE11 truck call | Purpose |
|---|---|---|
| A | No Python `setFlow()` call | Observe XML-defined calibrator behavior in the isolated harness |
| B | `[0,60)`, 0 veh/h, positive speed (e.g. existing XML speed 27.78 m/s) | Separate zero flow from zero speed |
| C | `[0,60)`, positive flow (e.g. XML 180 veh/h), positive speed 27.78 m/s | Positive-flow comparison |

Keep the network, candidate flow, all seven XML calibrators, restrictions, seed, departure definitions, step length, and logging identical across cases. Record each exact `setFlow()` request and response, SUMO stdout/stderr/log/error log, target vehicle ID/type/route/current edge/departure/arrival where observable, calibrator vehicle IDs, successful simulation steps, final time, and cleanup state. API acceptance alone is not proof of insertion. These cases require an isolated session harness and fresh authorization; they are not currently available as calibrator modes in the shared assembler without altering/adding integration code.

Prior E6S/E6V evidence makes zero truck speed a plausible factor, but does not establish it as the cause. Do not silently substitute a nonzero speed in production. The comparison must be treated as diagnostic and repeated if scientific causal attribution is required.

## 7. Remaining uncertainties

- The expanded S_NE1 route is not confirmed as the original research route.
- The candidate has not been validated in a complete shared-engine run; E6L reported a route error in its candidate-flow run despite the static connection records.
- SUMO runtime behavior with the S_NE11 Python calibrator update remains incompletely explained. Existing one-run A/B evidence is suggestive, not causal.
- Vehicle generation is probability based; a bounded run may not produce the target vehicle, making that route portion inconclusive.
- Payload provenance must be checked again at future execution preflight.
- The proposed temporary output base was absent when checked, but must be checked again immediately before any authorized run.

## 8. Safety statement

Only the new F14 experimental directory and its three files were created. The original flow, SUMO config, network, route-distribution, and calibrator files were not edited. No SUMO/SUMO-GUI, TraCI, duarouter, pipeline, project script, test, simulation, training, evaluation, or checkpoint loading was run. This candidate is **ENGINEERING-ONLY — NOT RESEARCH-APPROVED** and must not be used for final research results without approval.
