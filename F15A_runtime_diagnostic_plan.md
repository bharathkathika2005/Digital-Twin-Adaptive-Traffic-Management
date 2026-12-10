# F15A — Controlled SUMO Runtime Diagnostic Plan

**Status:** Prepared, not executed  
**Run mode:** `ENGINEERING_ONLY_NOT_RESEARCH_APPROVED`  
**Project:** `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`

## 1. Diagnostic design

The diagnostic uses the F14 candidate flow as an explicit `flow_file_override`, original Scenario-II network and other SUMO inputs, the validated prepared payload, and the production `SumoSessionFactory` / `SumoSession`. To avoid checkpoint use, it uses `fixed_vsl_80` and applies 80 km/h through `SumoVSLAdapter` at `N_ES149`.

The cap is 120 seconds at 0.25 seconds per step, for at most 480 successful simulation steps. The diagnostic stops immediately after the target vehicle appears in `getArrivedIDList()`, if that occurs sooner. It records the target's observed type, route, route index, current edge while active, first observed departure event time, and arrival event time. Probability-based demand may not generate the target; absence means its route outcome is inconclusive.

At each 60-second demand boundary, the driver invokes the production `GenevaCalibratorAdapter.update()` and records each actual `setFlow()` call through a narrow connection proxy. Every call record includes the calibrator ID, begin/end, flow, speed, type, route, departure settings, and success/failure. Zero speeds are recorded as provided; the driver does not substitute a fallback. It also uses the assembled initial routing setup, dynamic routing update at the second boundary, observation/discovery callback, and fixed VSL adapter. Original XML calibrators remain unchanged.

## 2. Existing runner support

The standard runner is insufficient for this diagnostic:

- `EvaluationSchedule` permits the production 24-hour schedule or exactly the bounded three-interval schedule. The latter is 180 seconds, not 120 seconds (`shared_sumo_evaluation_engine.py:26-97`).
- `run_shared_evaluation()` has no early-stop-on-target-arrival callback. Its interval stepping loop runs the scheduled steps (`shared_sumo_evaluation_engine.py:736-758`).
- The event collector does not provide the required live vehicle ID/type/route/departure/arrival trace.
- `SumoSession.start()` passes `stdout=subprocess.DEVNULL` (`sumo_session_backend.py:488-517`). A supplied process factory is therefore used by the diagnostic driver to preserve stdout and stderr in isolated files.

Accordingly, a separate default-deny driver was necessary. It uses the production session factory and adapters but manually controls the two 60-second segments; it is **not** a completed shared-engine evaluation and does not certify shared-engine readiness. The script calls the assembly's step observation/discovery callback directly. This callback plumbing is implementation-coupled and should be reviewed if its interface changes.

## 3. Files created

- `F15A_runtime_diagnostic_driver.py` — runtime harness with default-deny `--authorize-execution` gate.
- `F15A_runtime_diagnostic_plan.md` — this plan.

No F14 inputs or production code were changed.

## 4. Inputs and isolation

| Input | Path | Expected identity |
|---|---|---|
| Original demand | `in/flow/flows.flows.xml` | SHA-256 `ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54` |
| F14 candidate | `experimental_routes_f14_sne1/flows.flows.f14_sne1.xml` | SHA-256 `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5` |
| Base SUMO config | `DT_GM_workday_dynamic_flow.sumocfg` | Read-only; used to create run-local config |
| Network, route distributions, vehicle types, seven calibrator XMLs, restrictions, detector definitions | Original paths listed by the base SUMO config | Read-only; override replaces only the single original flow additional-file entry in the run-local config |
| Prepared payload | `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0/prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json` | Provenance revalidated by `build_prepared_shared_evaluation()` before session start |
| Dataset/config inputs | `dataset_config.json`, `network_config.json`, `traffic_group_config.json`, `simulation_config.json`, configured data source and labels | Hashed by the driver before and after execution |

Proposed output base (checked absent during preparation; the driver refuses to proceed if it exists):

`C:\Users\bhara\AppData\Local\Temp\dtgm_f15a_runtime_762d9c65f474455e9615aabc9c61ac0a`

The output base, strategy/run root, and hour directory are separate from project inputs and historical E6 directories. Backend input/output collision checks remain active. The driver opens stdout/stderr output files exclusively and preserves the backend's run-local `sumo.log`, detector output, and `evaluation.sumocfg`. It writes a JSON result file with `open("x")`, so it will not overwrite an existing report.

## 5. Execution and cleanup safeguards

The driver checks the output base is absent, verifies the pinned original/candidate hashes, builds the prepared handoff (including provenance validation), and checks all tracked input hashes before calling `session.start()`. It counts actual `SumoSession.start()` attempts/successes and process-factory launches/returns. Its code has one call site for `session.start()` and one process launch per invocation. It performs no retry.

In `finally`, it calls the owned session's `close()`, closes the fixed controller and run-scoped traffic provider, waits boundedly on the owned process handle, checks TraCI label release, and hashes protected inputs again. A mismatch or cleanup failure marks the diagnostic failed in its JSON output. The backend retains its own graceful/forced process cleanup behavior.

Preserved outputs intended for later inspection are `sumo_stdout.txt`, `sumo_stderr.txt`, the session's `hour_00/sumo.log`, the run-local config and detector outputs, and `F15A_runtime_diagnostic_results.json`.

## 6. Prior E6 evidence considered

| Evidence | Relevant finding |
|---|---|
| E6I report under `C:\Users\bhara\AppData\Local\Temp\dtgm_e6i_fixed80_original_c0e4a36b497f45eba9d640946fc23957\fixed_vsl_80_a245f1a0d4\e6i_fixed80_original_c0e4a36b497f45eba9d640946fc23957\E6I_execution_report.md` | Original demand shared-engine failure: no connection warning for `S_NE8` to `S_NE13`; target truck invalid route |
| E6L report under `C:\Users\bhara\AppData\Local\Temp\dtgm_e6l_candidate_smoke_6fa634f031314b3199634902b271692d\fixed_vsl_80_a245f1a0d4\e6l_candidate_smoke_6fa634f031314b3199634902b271692d\E6L_execution_report.md` | Candidate with the same SHA-256 as F14 failed in the shared engine at `S_NE11` to `S_NE12` |
| E6T report under `C:\Users\bhara\AppData\Local\Temp\dtgm_e6t_sne_calibrator_investigation_20261123_f707ba457f0d4bafa6fb9ded8690df4c\E6T_read_only_calibrator_investigation.md` | Root cause not established; truck-only zero-flow/zero-speed call coincided with failure, car-only did not |
| E6U report under `C:\Users\bhara\AppData\Local\Temp\dtgm_e6u_sne_truck_xml_values_fb6c3f725e2243eea89082e5c73ffd63\E6U_execution_report.md` | XML-matching truck update (180 veh/h, 27.78 m/s) succeeded for target route; run stopped at target arrival around 56.25 seconds, not 120 seconds |
| E6V report under `C:\Users\bhara\AppData\Local\Temp\dtgm_e6v_sne_zero_flow_positive_speed_89022a5db108438fb32dd53ff9b6466b\E6V_execution_report.md` | Zero truck flow with positive speed (27.78 m/s) succeeded in that run through 120 seconds |
| E6W report under `C:\Users\bhara\AppData\Local\Temp\dtgm_e6w_sne_findings_qk4y6vgt\E6W_consolidated_S_NE11_diagnostic_findings.md` | Zero speed is a stronger suspect than zero flow, but evidence is unreplicated and not causal |

These results do not prove that a particular calibrator value causes the route failure. The proposed diagnostic records the adapter's actual values; it does not force a truck subtype or claim that accepted `setFlow()` calls mean vehicles were inserted.

## 7. Exact proposed command — UNEXECUTED

```powershell
python F15A_runtime_diagnostic_driver.py --authorize-execution --output-base "C:\Users\bhara\AppData\Local\Temp\dtgm_f15a_runtime_762d9c65f474455e9615aabc9c61ac0a"
```

The authorization flag is deliberately required and defaults to deny. This is a proposed command only; it has not been executed. The output base must be checked absent again immediately before a separately authorized run. Do not retry or choose a replacement directory if it collides.

## 8. Limitations and verdict

- The diagnostic manually drives production callbacks through a direct session because the shared evaluation engine cannot express 120 seconds plus early arrival stop. It is not a standard engine run.
- The current loop is bounded in simulated steps, not wall-clock time; a blocked TraCI step can exceed the intended wall-clock duration. Session cleanup has bounded process termination, but the step call itself has no timeout in this harness.
- `departure_observed_at_simulation_time` is the simulation time associated with SUMO's departed-ID report after a completed step; it is not an independently sampled continuous departure timestamp.
- This is a short engineering diagnostic. A successful result would not validate all flows, the full-day run, research route intent, or final comparative evaluation.

**Preparation verdict:** The proposed one-session diagnostic is technically specified with explicit safeguards, but requires separate execution authorization. No SUMO, SUMO-GUI, TraCI connection, subprocess, evaluation, pipeline, training, checkpoint load, or simulation was started in this task.
