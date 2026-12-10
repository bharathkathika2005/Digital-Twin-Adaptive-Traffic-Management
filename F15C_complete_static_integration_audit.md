# F15C — Complete Static Integration Audit

## Verdict

The missing-module defect is corrected in the diagnostic driver. Static inspection found no additional definite import, attribute, or callback-signature mismatch in the driver’s current path. This is **not** runtime verification; a future run still requires separate authorization.

## Root cause and repair

`geneva_dynamic_routing_adapter.py` does not exist in the project. The production adapter is the root-level module `sumo_dynamic_routing_adapter.py`, and the production assembler imports `GenevaDynamicRoutingAdapter` from that module (`shared_evaluation_assembler.py:38`). The routing data types are defined in `shared_sumo_evaluation_engine.py`; `sumo_dynamic_routing_adapter.py:15` imports `RoutingBoundaryContext` and `RoutingState` from there.

The prior driver attempted to import both types from the nonexistent module after `session.start()`. That explains the `ModuleNotFoundError` and why the attempt had already launched SUMO. In `F15A_runtime_diagnostic_driver.py:191`, the driver now imports `CalibratorInterval`, `RoutingBoundaryContext`, and `RoutingState` from `shared_sumo_evaluation_engine` before calling `session.start()` at line 258. No replacement classes or duplicate adapter implementation were added.

Only `F15A_runtime_diagnostic_driver.py` was changed for F15C:

- Replaced the nonexistent routing-module import with imports of the actual engine-owned types.
- Changed the default output base from the occupied F15B directory to the fresh F15C path below.

The F14 candidate and original-flow SHA-256 pins remain unchanged.

## Production ownership and interfaces checked

1. `_build_assembly()` calls `build_prepared_shared_evaluation()` (`F15A_runtime_diagnostic_driver.py:120-151`). It returns the prepared handoff, whose `assembly` field owns the production dependencies (`PreparedSharedEvaluation`, `shared_evaluation_prepared_input.py:51-60`).
2. The driver obtains that assembly at line 186 and creates a non-started session through `assembly.session_factory(0)` at line 187. `SumoSessionFactory.__call__()` returns a `SumoSession` (`sumo_session_backend.py:729`); construction alone does not start SUMO.
3. `session.start()` is called once at line 258. `SumoSession.start()` invokes the configured process factory, initializes TraCI with its generated label, retrieves the labeled connection, and then retains its owned process/connection (`sumo_session_backend.py:488-527`).
4. The driver runs two minute boundaries and up to 240 steps per boundary (`F15A_runtime_diagnostic_driver.py:263, 309`), so the maximum is 480 calls × 0.25 seconds = 120 simulated seconds. It checks for target arrival after each step and breaks immediately when found.
5. Cleanup attempts session close, controller close, provider cleanup, and a bounded process wait (`F15A_runtime_diagnostic_driver.py:357-375`).

The callback contracts align with source:

| Driver call | Production definition checked | Finding |
|---|---|---|
| `CalibratorInterval.for_minute()` and `calibrator_adapter.update(session, prepared_data, row, global_time, interval)` | `shared_sumo_evaluation_engine.py:154-179`; `sumo_calibrator_adapter.py:472-542` | Minute intervals are 60-second half-open intervals; update receives the five supplied arguments and uses `session.connection.calibrator.setFlow`. `_RecordingSession` exposes that connection, and `_RecordingConnection` wraps only the calibrator domain. |
| `routing_adapter.initial_route_setup(session, prepared_data, context, routing_state)` / `routing_update(...)` | `sumo_dynamic_routing_adapter.py:260-279` | Methods accept the four supplied arguments and return `RoutingState`; data types are correctly imported from the engine. |
| `vsl_adapter.apply_to_session(session, 80)` | `sumo_vsl_adapter.py:99` | Signature matches `(session, speed_kmh)`. |
| `assembly._step_observation(session, hour, minute, row, step, sample_time)` | `shared_evaluation_assembler.py:130-155` | Signature matches. It delegates to report observation and vehicle discovery. The method is private, so the driver remains coupled to assembler internals. |
| `session.start()`, `simulation_step()`, `simulation_time_seconds()`, `close()` | `sumo_session_backend.py:488, 559, 674`; protocol in `shared_sumo_evaluation_engine.py:194-198` | Methods exist and match the manual lifecycle. |

The fixed strategy is `fixed_vsl_80`, uses `flow_file_override=FLOW_OVERRIDE`, and does not request a DQN checkpoint or inference policy. The existing prepared-input handoff constructs the fixed controller from the strategy ID (`shared_evaluation_prepared_input.py`, fixed-strategy branch); the driver does not load checkpoints.

## Previous attempt evidence

The preserved F15B run is:

`C:\Users\bhara\AppData\Local\Temp\dtgm_f15b_runtime_e8bde84c97e0476cafadebd0e3a00851`

Its `F15A_runtime_diagnostic_results.json` reports one process launch attempt/success, one session-start attempt/success, zero completed simulation steps, exit code 1, a closed session, released TraCI label, and the missing-module exception. `sumo_stdout.txt` states “Simulation version 1.27.1 started with time: 0.00” and shows `Step #0.00`, followed by “Reason: TraCI requested termination.” The stderr file is empty. The production `SumoSession.start()` source confirms that success includes `traci.init()` and retrieval of the labeled connection. Therefore this attempt **did start SUMO and establish TraCI**, then shut down after the import exception, before any explicit driver simulation step or calibrator call. This conclusion uses preserved artifacts and source; no process was queried during this audit.

The earlier F15A directory and the F15B tree were not modified. No historical artifact was reused.

## Dependency and safety audit

- The actual routing module exists at `sumo_dynamic_routing_adapter.py`; the nonexistent import target is absent.
- The engine type names and constructors match the driver’s keyword arguments. `RoutingBoundaryContext` has the five fields supplied; `RoutingState` has optional `temporary` and `permanent` fields.
- `assembly.session_factory`, `assembly.prepared_data`, `assembly.dataset_clock`, `assembly.calibrator_adapter`, `assembly.routing_adapter`, `assembly.vsl_adapter`, `assembly.controller`, and `assembly.close_non_engine_resources()` are all present in the assembly definition.
- `SumoSession` exposes `process`, `process_factory`, `protected_input_paths`, `connection_label`, `traci_api`, `log_path`, `simulation_step()`, and `simulation_time_seconds()` as used by the driver.
- The process-factory wrapper accepts `(command, *, cwd, stdout=None)`, matching the backend call site. It preserves stdout/stderr in exclusive-create files. The driver separately counts session starts and process launches.
- The output-base existence check occurs before creation, and the run root is created with `exist_ok=False`; report and log files also use exclusive creation. The F15C base was absent at the final check.
- Input hashes are captured before the run and rechecked after cleanup. The stored pinned values remain `ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54` (original flow) and `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5` (F14 candidate).
- `--authorize-execution` remains mandatory; without it, `main()` rejects execution. No default-enabled execution flag was introduced.

## Remaining limitations

- The driver calls the private `assembly._step_observation()` method because it needs production observation/discovery behavior while manually enforcing its stop condition. This is an explicit coupling, not a discovered signature mismatch.
- Target departure is recorded when the target appears in `getDepartedIDList()` after a step; that is the driver's observation time, not necessarily a finer-grained departure timestamp. If a vehicle departs and arrives within one step, its type/route may not be captured from the active-vehicle API.
- Static inspection cannot establish how the forthcoming runtime will behave for calibrator updates, target generation, route resolution, or the installed TraCI vehicle/simulation responses. Such outcomes remain unverified.
- An exception while constructing the session object or resolving imports occurs before `session.start()` and therefore cannot launch SUMO, but the run directories already created by `_run()` are intentionally retained for inspection. A blocked/stalled TraCI step is not bounded by the 120-second simulated-time cap.
- No dedicated safe F15 driver test was found/run. Tests that import this driver could transitively import project dependencies; none were executed. AST parsing is the only execution-adjacent verification performed.

## Static checks

AST parsing passed for the edited driver and the directly relevant interface files: `shared_sumo_evaluation_engine.py`, `shared_evaluation_prepared_input.py`, `shared_evaluation_assembler.py`, `sumo_dynamic_routing_adapter.py`, `sumo_session_backend.py`, `sumo_calibrator_adapter.py`, and `sumo_vsl_adapter.py`. The driver and its dependencies were not imported. No unit tests were run.

The current read-only hash check matched both pinned hashes (case-insensitive hexadecimal comparison). No project source, configuration, flow, network, calibrator, model, checkpoint, or historical output was changed by F15C.

## Proposed future command — UNEXECUTED

Fresh output base, confirmed absent at report preparation:

`C:\Users\bhara\AppData\Local\Temp\dtgm_f15c_runtime_8ef8293f0c0b451b94dd66f1f5aef530`

```powershell
python F15A_runtime_diagnostic_driver.py --authorize-execution --output-base "C:\Users\bhara\AppData\Local\Temp\dtgm_f15c_runtime_8ef8293f0c0b451b94dd66f1f5aef530"
```

This command was not run. A fresh, explicit user authorization is required before any SUMO/TraCI execution.
