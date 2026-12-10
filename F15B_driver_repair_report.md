# F15B — F15A Diagnostic Driver Repair Report

## Outcome

The F15A error was an ownership-layer mistake: `build_prepared_shared_evaluation()` returns a `PreparedSharedEvaluation`, not a `SharedEvaluationAssembly`. The driver treated the handoff as though it directly exposed `session_factory`. The handoff's actual field is `.assembly`; that `SharedEvaluationAssembly` owns the production `session_factory`.

## Actual production session path

Static source inspection confirms this path:

1. `build_prepared_shared_evaluation()` in `shared_evaluation_prepared_input.py` validates the prepared payload and constructs a `SharedEvaluationAssembly` via `build_shared_evaluation()`.
2. It returns a `PreparedSharedEvaluation` whose relevant fields are `assembly`, `metadata`, `payload_path`, `reporting_labels_path`, optional controller specification/registry path, and an internal verification seal (`shared_evaluation_prepared_input.py:51-60`).
3. `build_shared_evaluation()` in `shared_evaluation_assembler.py` constructs a `SumoSessionFactory`, validates its hourly session layout, and stores that factory on `SharedEvaluationAssembly`.
4. The ordinary engine receives it through `SharedEvaluationAssembly.engine_arguments()` and calls `session_factory(hour_index)`; `SumoSessionFactory.__call__()` creates and returns `SumoSession` (`sumo_session_backend.py:729-754`).
5. The engine then calls `session.start()`. The F15A diagnostic instead uses the same factory to create its single session and manually performs the bounded step loop required for target-arrival stopping.

The corrected access is therefore:

```python
prepared, effective_dataset_config = _build_assembly(...)
assembly = prepared.assembly
session = assembly.session_factory(0)
```

No alternate or guessed factory was introduced.

## Failed F15A attempt evidence

The failed output base is:

`C:\Users\bhara\AppData\Local\Temp\dtgm_f15a_runtime_762d9c65f474455e9615aabc9c61ac0a`

Its current tree contains only these two empty directories:

- `fixed_vsl_80_a245f1a0d4`
- `fixed_vsl_80_a245f1a0d4\dtgm_f15a_runtime_762d9c65f474455e9615aabc9c61ac0a`

There are no files in that tree: no run-local `evaluation.sumocfg`, detector overlay, SUMO log, stdout/stderr capture, diagnostic result JSON, or other session output. The error occurred at the expression that tried to read `session_factory` from the prepared handoff. In the driver source, that expression precedes the single `session.start()` call and process-factory invocation. Therefore the recorded failure path did not create a `SumoSession`, start SUMO, or create a TraCI connection. The two output directories were created earlier by the driver's output-root setup and are retained; they were not cleaned or reused.

This conclusion is supported by the recorded exception location, current output-tree contents, and source call order. No process was started to verify the historical attempt.

## Code changed

Only `F15A_runtime_diagnostic_driver.py` was modified:

- The prepared handoff is now named `prepared`; the driver obtains its assembly via `prepared.assembly` before accessing the production session factory and adapter fields.
- Reporting-label and metadata reads use the handoff (`prepared.reporting_labels_path`, `prepared.metadata`); assembly-owned adapters and callbacks continue to use `assembly`.
- The driver's default output base now uses a fresh path because the former F15A base exists and is protected from reuse:
  `C:\Users\bhara\AppData\Local\Temp\dtgm_f15b_runtime_e8bde84c97e0476cafadebd0e3a00851`.
- The explicit `--authorize-execution` gate, F14 flow override, original/candidate SHA-256 pins, manual 120-second/early-arrival loop, calibrator call capture, vehicle trace capture, hash checks, and cleanup code remain in place.

No production source, configuration, flow, network, calibrator, checkpoint, or historical output was modified. No existing diagnostic output was overwritten.

## Static verification

- AST parsing of `F15A_runtime_diagnostic_driver.py`: **passed**.
- Current original flow hash: `ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54` (matches pinned value).
- Current F14 candidate hash: `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5` (matches pinned value).
- New F15B output base: absent when checked; the driver also refuses to proceed if it exists at invocation.
- No unit tests were run. The driver was not imported or executed.

## Remaining risks and limitations

- The diagnostic manually invokes production callbacks because the shared evaluation engine does not support a 120-second cutoff or stop-on-arrival hook. It is not a normal shared-engine evaluation.
- It uses the prepared assembly's step observation/discovery method directly; this is coupled to the current assembly implementation.
- A future authorized run must repeat all preflight checks, including prepared-payload provenance and output-base absence.
- The diagnostic's simulated-time cap does not independently bound wall-clock duration of a blocked TraCI step.

## Proposed command — UNEXECUTED

```powershell
python F15A_runtime_diagnostic_driver.py --authorize-execution --output-base "C:\Users\bhara\AppData\Local\Temp\dtgm_f15b_runtime_e8bde84c97e0476cafadebd0e3a00851"
```

This is only the proposed future command. No SUMO, TraCI, subprocess, driver, simulation, pipeline, training, evaluation, or checkpoint loading occurred during F15B. Separate user authorization is required before running it.
