# F15D — SUMO Connection Failure Investigation

## Verdict: established immediate failure, underlying route mechanism unresolved

The preserved F15C diagnostic shows SUMO terminated with an explicit route error for `flow_truck1_S_NE1.0`. The process exited with code 1 and the next TraCI operation encountered `FatalTraCIError: Connection closed by SUMO.` The immediate reason for the connection loss is therefore established as SUMO quitting on that route error. Why SUMO could not resolve the truck's segment remains unresolved; this report does not attribute it to a particular calibrator update or adapter operation.

## Artifacts inspected

F15C output root:

`C:\Users\bhara\AppData\Local\Temp\dtgm_f15c_runtime_8ef8293f0c0b451b94dd66f1f5aef530`

Inspected files:

- `sumo_stdout.txt` (2,245 bytes)
- `sumo_stderr.txt` (192 bytes)
- `fixed_vsl_80_a245f1a0d4\dtgm_f15c_runtime_8ef8293f0c0b451b94dd66f1f5aef530\F15A_runtime_diagnostic_results.json` (14,267 bytes)
- `...\hour_00\sumo.log` (2,346 bytes)
- `...\hour_00\evaluation.sumocfg` (2,270 bytes)
- `...\hour_00\sumo_detectors_1.add.xml`
- Four detector outputs: `det_car_E_out0.xml`, `det_car_E_out1.xml`, `det_truck_E_out0.xml`, `det_truck_E_out1.xml`

The four detector outputs exist, but their aggregate contents do not identify the failing vehicle. The result JSON has no target vehicle record.

## Failure stage and time

The machine-readable result reports:

- `completed_simulation_steps`: **1**
- `final_simulation_time_seconds`: **0.25**
- `execution_error`: `FatalTraCIError`, `Connection closed by SUMO.`
- `process_exit_code`: **1**
- `status`: `failed`

In `F15A_runtime_diagnostic_driver.py`, the loop calls `session.simulation_step()` and increments `completed_steps` only after it returns; it then reads simulation time and performs observation and vehicle queries. Thus the recorded step and time establish one completed call through simulation time 0.25. The reported failing call at the subsequent `simulationStep()` (driver line 310 in the failure record; backend delegates at `sumo_session_backend.py:561`) is consistent with the count, although there is no per-call trace artifact proving the precise failing call index. It failed before the driver could record a second completed step.

SUMO stdout contains one progress line labelled `Step #0.00` with `vehicles TOT 1 ACT 1 BUF 0`, followed by router statistics. That progress label alone should not be used as a simulation-step counter; the result JSON's post-call counter and 0.25-second time provide the direct count evidence.

## SUMO error evidence

`sumo_stderr.txt` contains:

```text
Warning: No connection between edge 'S_NE11' and edge 'S_NE12' found.
Error: Vehicle 'flow_truck1_S_NE1.0' has no valid route from edge 'S_NE11' to stop edge 'S_NE12'.
Quitting (on error).
```

The normal `sumo.log` repeats those messages after configuration-loading output, then records router-query statistics. Standard output confirms SUMO 1.27.1 loaded the network and all additional files, reached “Simulation version 1.27.1 started with time: 0.00”, and emitted the `Step #0.00` progress line. No unrelated crash signature appears in the preserved text. The evidence supports SUMO's own fatal route validation as the reason it quit, rather than a separately evidenced backend-initiated shutdown.

## Activity before the failed TraCI call

The JSON records one interval update for demand row 0, `[0,60)`, as succeeded and lists **14 `setFlow()` calls**, each with status `succeeded`. In particular, the S_NE11 truck calibrator call was:

| Calibrator | Interval | Flow | Speed | Type | Route | Result |
|---|---:|---:|---:|---|---|---|
| `caliTruck1_S_NE11_0` | `[0,60)` | 0 veh/h | 0 m/s | `vtype_truck1` | `route_cali_S_NE11` | succeeded |

The driver source orders work after `session.start()` as: calibrator update; initial routing setup at minute 0; apply 80 km/h through the VSL adapter; enter the simulation-step loop. Since the result reached one completed simulation step and then another TraCI call failed, the initial routing setup and VSL call were passed before the first step. There is no separate callback telemetry for routing or VSL, so their successful completion is inferred from the control flow and absence of an earlier exception, not confirmed by independent adapter records.

The failure occurred after the first successful step, not before initialization or before the first calibrator update. SUMO's log says the invalid target route caused it to quit. The available evidence does **not** establish whether SUMO identified the problem while constructing the route at startup, validating/inserting the target vehicle during a step, or processing the target's stop constraint; it only establishes when the client observed the closed connection and what SUMO logged.

## Target truck status

- The failing ID is explicitly `flow_truck1_S_NE1.0` in stderr and the SUMO log.
- The runtime results contain `target_vehicle: null` and no arrival time.
- The driver records type and route only after observing a departure or active vehicle; this vehicle did not reach a state where those details were captured.
- Its concrete selected vehicle type, actual route, departure, and arrival are therefore **unknown**. The `vehicles TOT 1 ACT 1` progress summary is aggregate and cannot identify that vehicle or its type.

## Process, connection cleanup, and output status

The result JSON reports `session_closed: true`, `traci_label_released: true`, `cleanup_error: null`, and process exit code **1**. The artifacts show SUMO's quit-on-error message; exit code 1 is consistent with that fatal error. There is no independent after-the-fact OS process query in the artifacts, so process exit is supported by the recorded process result and shutdown log rather than a current live-process check.

All 14 calibrator calls were recorded as successful API calls, but this does not prove calibrator vehicle insertion. SUMO stderr/stdout contain no target type/route record and no evidence that a calibrator-generated vehicle was inserted before termination.

## Input integrity

The JSON records 22 protected-input SHA-256 values before and after execution; comparison of the stored maps found no differing entries. It also reports `input_hashes_unchanged: true`.

Pinned flow identities in the report:

- Original flow: `ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54`
- F14 candidate flow: `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5`

The run-local configuration references the F14 candidate flow as an additional file; the original flow is not substituted into that run. Recorded before/after input hash maps are identical, so no protected input change is evidenced.

## Correlation with driver and production adapters

The driver (`F15A_runtime_diagnostic_driver.py`) performs one session start and runs calibrator, routing, VSL, and observation logic manually because the ordinary engine does not expose the required early-stop hook. The calibrator adapter (`sumo_calibrator_adapter.py:472+`) sends the 14 updates through the session-owned `connection.calibrator.setFlow`; the VSL adapter targets configured lanes through `apply_to_session`; the routing adapter is `GenevaDynamicRoutingAdapter` in `sumo_dynamic_routing_adapter.py`. The backend uses the session-owned connection for `simulationStep()` (`sumo_session_backend.py:559-561`) and retains process cleanup ownership.

No source evidence inspected here demonstrates that the Python calibrator calls caused the target route error. One call addresses the S_NE11 truck calibrator with zero flow and zero speed, but all updates returned successfully, and the SUMO message names the target flow vehicle and a route segment. Temporal association is not proof of causation. Conversely, successful calibrator API calls do not rule out later interaction with SUMO demand processing.

## Root-cause assessment and next action

**Immediate cause established:** SUMO reported the target truck had no valid route across the S_NE11/S_NE12 segment and quit; the TraCI connection error followed that shutdown.

**Underlying route-resolution mechanism undetermined:** available artifacts do not establish why SUMO rejected the route in this shared-engine run despite earlier isolated evidence, nor whether a calibrator interaction contributed.

The smallest justified next action is a read-only comparison of this run's exact `evaluation.sumocfg`, candidate flow, network connection/lane permissions, and the preserved successful/failed diagnostic configurations and logs. If a controlled execution is later needed, it requires fresh user authorization and should alter one documented factor at a time; this report does not authorize or prescribe an automatic rerun.

No diagnostic was rerun, no process was launched for this investigation, and no artifact or project file was modified.
