"""Default-deny, single-session F15A diagnostic driver.

This harness is intentionally separate from the production evaluation loop:
the current engine cannot stop at 120 seconds or early on a target arrival.
It reuses the prepared-input validation, SumoSessionFactory, and production
calibrator/routing/VSL adapters. It performs no work unless explicitly invoked
with --authorize-execution. Do not run without a separate execution approval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
FLOW_OVERRIDE = PROJECT_ROOT / "experimental_routes_f14_sne1" / "flows.flows.f14_sne1.xml"
PREPARED_PAYLOAD = (
    PROJECT_ROOT
    / "prepared_dataset_runs"
    / "600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0"
    / "prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json"
)
EXPECTED_ORIGINAL_FLOW_SHA256 = "ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54"
EXPECTED_CANDIDATE_SHA256 = "76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5"
DEFAULT_OUTPUT_BASE = Path(
    os.environ.get(
        "TEMP", r"C:\Users\bhara\AppData\Local\Temp"
    )
) / "dtgm_f15c_runtime_8ef8293f0c0b451b94dd66f1f5aef530"
TARGET_VEHICLE_ID = "flow_truck1_S_NE1.0"
STRATEGY_ID = "fixed_vsl_80"
MAX_SECONDS = 120
STEP_SECONDS = 0.25


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def _file_hashes(paths: set[Path]) -> dict[str, str]:
    return {str(path.resolve()): _sha256(path.resolve()) for path in sorted(paths)}


def _inside(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


class _RecordingCalibratorDomain:
    def __init__(self, domain: Any, records: list[dict[str, Any]]) -> None:
        self._domain = domain
        self._records = records

    def __getattr__(self, name: str) -> Any:
        return getattr(self._domain, name)

    def setFlow(self, *args: Any, **kwargs: Any) -> Any:
        record: dict[str, Any] = {
            "calibrator_id": args[0] if len(args) > 0 else None,
            "begin": args[1] if len(args) > 1 else None,
            "end": args[2] if len(args) > 2 else None,
            "flow_vehicles_per_hour": args[3] if len(args) > 3 else None,
            "speed_mps": args[4] if len(args) > 4 else None,
            "vehicle_type": args[5] if len(args) > 5 else None,
            "route_id": args[6] if len(args) > 6 else None,
            "departLane": kwargs.get("departLane"),
            "departSpeed": kwargs.get("departSpeed"),
            "status": "pending",
        }
        self._records.append(record)
        try:
            result = self._domain.setFlow(*args, **kwargs)
        except BaseException as exc:
            record["status"] = "failed"
            record["error_type"] = type(exc).__name__
            record["error"] = str(exc)
            raise
        record["status"] = "succeeded"
        return result


class _RecordingConnection:
    def __init__(self, connection: Any, records: list[dict[str, Any]]) -> None:
        self._connection = connection
        self._records = records

    def __getattr__(self, name: str) -> Any:
        if name == "calibrator":
            return _RecordingCalibratorDomain(self._connection.calibrator, self._records)
        return getattr(self._connection, name)


class _RecordingSession:
    def __init__(self, session: Any, records: list[dict[str, Any]]) -> None:
        self._session = session
        self.connection = _RecordingConnection(session.connection, records)


def _build_assembly(output_base: Path, output_root: Path, run_id: str):
    # Project imports are delayed until after the explicit CLI authorization.
    from dataset_registry import load_effective_dataset_config
    from shared_evaluation_prepared_input import build_prepared_shared_evaluation
    from shared_sumo_evaluation_engine import EvaluationSchedule
    from sumo_session_backend import _slug_with_digest
    from traffic_group_calculator import TrafficGroupCalculator

    dataset_config_path = PROJECT_ROOT / "dataset_config.json"
    dataset_config = load_effective_dataset_config(dataset_config_path, base_dir=PROJECT_ROOT)
    network_config = _json(PROJECT_ROOT / "network_config.json")
    traffic_config_path = PROJECT_ROOT / "traffic_group_config.json"
    traffic_config = _json(traffic_config_path)
    simulation_config = _json(PROJECT_ROOT / "simulation_config.json")
    calculator = TrafficGroupCalculator(str(traffic_config_path))

    output_root.mkdir(parents=True, exist_ok=False)
    assembly = build_prepared_shared_evaluation(
        payload_path=PREPARED_PAYLOAD,
        reporting_labels_path=None,
        dataset_config=dataset_config,
        network_config=network_config,
        traffic_group_config=traffic_config,
        simulation_config=simulation_config,
        traffic_group_calculator=calculator,
        strategy_id=STRATEGY_ID,
        output_root=output_root,
        session_output_base=output_base,
        run_id=run_id,
        project_root=PROJECT_ROOT,
        schedule=EvaluationSchedule.three_interval_integration_test(),
        flow_file_override=FLOW_OVERRIDE,
        process_factory=None,
    )
    return assembly, dataset_config


def _run(output_base: Path) -> int:
    if output_base.exists():
        raise FileExistsError(f"Refusing existing output base: {output_base}")
    if not FLOW_OVERRIDE.is_file() or not PREPARED_PAYLOAD.is_file():
        raise FileNotFoundError("Candidate flow or prepared payload is missing.")
    if _sha256(FLOW_OVERRIDE) != EXPECTED_CANDIDATE_SHA256:
        raise ValueError("F14 candidate flow hash does not match the approved plan.")
    original_flow = PROJECT_ROOT / "in" / "flow" / "flows.flows.xml"
    if _sha256(original_flow) != EXPECTED_ORIGINAL_FLOW_SHA256:
        raise ValueError("Original flow hash does not match the F14 baseline.")

    run_id = output_base.name
    from sumo_session_backend import _slug_with_digest

    strategy_output = output_base / _slug_with_digest(STRATEGY_ID) / run_id
    output_base.mkdir(parents=True, exist_ok=False)
    (output_base / _slug_with_digest(STRATEGY_ID)).mkdir(exist_ok=False)

    # The assembler requires an existing empty strategy/run output root.
    # Remove that root only if assembly has not created any data; no recursive
    # cleanup is performed by this driver.
    try:
        prepared, effective_dataset_config = _build_assembly(
            output_base, strategy_output, run_id
        )
    except BaseException:
        # The run root may have been created immediately before preflight.
        # Keep it for inspection; never delete or reuse a failed run directory.
        raise

    # PreparedSharedEvaluation owns the assembly; the production
    # SumoSessionFactory is exposed by that assembly, not by the handoff.
    assembly = prepared.assembly
    session = assembly.session_factory(0)
    # Routing state/context and calibrator intervals are engine-owned types.
    # Resolve these imports before starting SUMO so import errors cannot occur
    # after a process and TraCI connection have been created.
    from shared_sumo_evaluation_engine import (
        CalibratorInterval,
        RoutingBoundaryContext,
        RoutingState,
    )

    session_start_attempts = 0
    session_start_successes = 0
    process_launch_attempts = 0
    process_launch_successes = 0
    calibrator_records: list[dict[str, Any]] = []
    calibrator_update_results: list[dict[str, Any]] = []
    vehicle_records: dict[str, dict[str, Any]] = {}
    arrival_time: float | None = None
    completed_steps = 0
    final_simulation_time: float | None = None
    execution_error: BaseException | None = None
    cleanup_error: BaseException | None = None
    process_handle = None
    stdout_path = output_base / "sumo_stdout.txt"
    stderr_path = output_base / "sumo_stderr.txt"

    def logged_process_factory(command, *, cwd, stdout=None):
        nonlocal process_launch_attempts, process_launch_successes
        process_launch_attempts += 1
        with stdout_path.open("xb") as out_stream, stderr_path.open("xb") as err_stream:
            process = subprocess.Popen(
                command,
                cwd=cwd,
                stdout=out_stream,
                stderr=err_stream,
            )
        process_launch_successes += 1
        return process

    # SumoSession already exists but has not started; inject only a log-preserving
    # process factory. It still launches the exact command built by the backend.
    session.process_factory = logged_process_factory
    inputs = set(session.protected_input_paths)
    inputs.update(
        {
            PROJECT_ROOT / "DT_GM_workday_dynamic_flow.sumocfg",
            PROJECT_ROOT / "dataset_config.json",
            PROJECT_ROOT / "network_config.json",
            PROJECT_ROOT / "traffic_group_config.json",
            PROJECT_ROOT / "simulation_config.json",
            PROJECT_ROOT / "prepared_dataset_runs" / "600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0" / "prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json",
            original_flow,
            FLOW_OVERRIDE,
        }
    )
    if prepared.reporting_labels_path is not None:
        inputs.add(Path(prepared.reporting_labels_path))
    for key in ("file_path", "reporting_labels_file_path"):
        configured_path = effective_dataset_config.get(key)
        if isinstance(configured_path, str) and configured_path.strip():
            source_path = Path(configured_path).expanduser()
            if not source_path.is_absolute():
                source_path = PROJECT_ROOT / source_path
            inputs.add(source_path)
    dataset_source = prepared.metadata.get("source_file")
    if isinstance(dataset_source, str) and dataset_source:
        inputs.add(Path(dataset_source))
    before_hashes = _file_hashes(inputs)

    try:
        session_start_attempts += 1
        session.start()
        session_start_successes += 1
        process_handle = session.process

        routing_state = RoutingState()
        for minute_index in range(2):
            row_index = assembly.dataset_clock.demand_row_for_hour_minute(0, minute_index)
            global_time = minute_index * 60
            interval = CalibratorInterval.for_minute(minute_index)
            update_result = {
                "demand_row_index": row_index,
                "begin": interval.begin_seconds,
                "end": interval.end_seconds,
                "call_start_index": len(calibrator_records),
                "status": "pending",
            }
            calibrator_update_results.append(update_result)
            try:
                assembly.calibrator_adapter.update(
                    _RecordingSession(session, calibrator_records),
                    assembly.prepared_data,
                    row_index,
                    global_time,
                    interval,
                )
            except BaseException as exc:
                update_result.update(
                    {"status": "failed", "error_type": type(exc).__name__, "error": str(exc)}
                )
                raise
            else:
                update_result["status"] = "succeeded"
                update_result["call_end_index"] = len(calibrator_records)

            route_context = RoutingBoundaryContext(
                hour_index=0,
                minute_index=minute_index,
                demand_row_index=row_index,
                global_time_seconds=global_time,
                session_time_seconds=interval.begin_seconds,
            )
            if minute_index == 0:
                routing_state = assembly.routing_adapter.initial_route_setup(
                    session, assembly.prepared_data, route_context, routing_state
                )
                assembly.vsl_adapter.apply_to_session(session, 80)
            else:
                routing_state = assembly.routing_adapter.routing_update(
                    session, assembly.prepared_data, route_context, routing_state
                )

            for step_index in range(240):
                session.simulation_step()
                completed_steps += 1
                sample_time = global_time + (step_index + 1) * STEP_SECONDS
                final_simulation_time = session.simulation_time_seconds()
                assembly._step_observation(
                    session, 0, minute_index, row_index, step_index, sample_time
                )
                connection = session.connection
                departed = connection.simulation.getDepartedIDList()
                active_ids = connection.vehicle.getIDList()
                if TARGET_VEHICLE_ID in departed and TARGET_VEHICLE_ID not in vehicle_records:
                    vehicle_records[TARGET_VEHICLE_ID] = {
                        "departure_observed_at_simulation_time": sample_time,
                        "type_id": None,
                        "route": None,
                        "route_index": None,
                        "edge_id": None,
                    }
                if TARGET_VEHICLE_ID in active_ids:
                    record = vehicle_records.setdefault(
                        TARGET_VEHICLE_ID,
                        {
                            "departure_observed_at_simulation_time": sample_time,
                            "type_id": None,
                            "route": None,
                            "route_index": None,
                            "edge_id": None,
                        },
                    )
                    record.update(
                        {
                            "type_id": connection.vehicle.getTypeID(TARGET_VEHICLE_ID),
                            "route": list(connection.vehicle.getRoute(TARGET_VEHICLE_ID)),
                            "route_index": connection.vehicle.getRouteIndex(TARGET_VEHICLE_ID),
                            "edge_id": connection.vehicle.getRoadID(TARGET_VEHICLE_ID),
                        }
                    )
                if TARGET_VEHICLE_ID in connection.simulation.getArrivedIDList():
                    arrival_time = sample_time
                    vehicle_records.setdefault(TARGET_VEHICLE_ID, {})[
                        "arrival_observed_at_simulation_time"
                    ] = sample_time
                    break
            if arrival_time is not None:
                break
    except BaseException as exc:
        execution_error = exc
    finally:
        if session.process is not None:
            process_handle = session.process
        try:
            session.close()
        except BaseException as exc:
            cleanup_error = exc
        try:
            assembly.controller.close()
        except BaseException as exc:
            cleanup_error = cleanup_error or exc
        try:
            assembly.close_non_engine_resources()
        except BaseException as exc:
            cleanup_error = cleanup_error or exc

    if process_handle is not None:
        try:
            process_handle.wait(timeout=10)
        except BaseException as exc:
            cleanup_error = cleanup_error or exc
    try:
        after_hashes = _file_hashes(inputs)
    except BaseException as exc:
        after_hashes = {}
        cleanup_error = cleanup_error or exc
    if before_hashes != after_hashes:
        cleanup_error = cleanup_error or RuntimeError(
            "One or more protected input hashes changed during the diagnostic."
        )

    report = {
        "status": "failed" if execution_error or cleanup_error else "completed_diagnostic",
        "run_mode": "ENGINEERING_ONLY_NOT_RESEARCH_APPROVED",
        "strategy_id": STRATEGY_ID,
        "vsl_kmh": 80,
        "candidate_flow": str(FLOW_OVERRIDE.resolve()),
        "candidate_sha256": EXPECTED_CANDIDATE_SHA256,
        "max_simulated_seconds": MAX_SECONDS,
        "step_length_seconds": STEP_SECONDS,
        "completed_simulation_steps": completed_steps,
        "final_simulation_time_seconds": final_simulation_time,
        "target_vehicle_id": TARGET_VEHICLE_ID,
        "target_vehicle": vehicle_records.get(TARGET_VEHICLE_ID),
        "target_arrival_time_seconds": arrival_time,
        "calibrator_setFlow_calls": calibrator_records,
        "calibrator_update_results": calibrator_update_results,
        "session_start_attempts": session_start_attempts,
        "session_start_successes": session_start_successes,
        "process_launch_attempts": process_launch_attempts,
        "process_launch_successes": process_launch_successes,
        "process_exit_code": process_handle.poll() if process_handle is not None else None,
        "session_closed": getattr(session, "_closed", False),
        "traci_label_released": _label_released(session),
        "sumo_stdout": str(stdout_path),
        "sumo_stderr": str(stderr_path),
        "sumo_log": str(session.log_path) if session.log_path else None,
        "input_sha256_before": before_hashes,
        "input_sha256_after": after_hashes,
        "input_hashes_unchanged": before_hashes == after_hashes,
        "execution_error": _error_record(execution_error),
        "cleanup_error": _error_record(cleanup_error),
    }
    report_path = strategy_output / "F15A_runtime_diagnostic_results.json"
    with report_path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write("\n")
    if execution_error is not None:
        raise execution_error
    if cleanup_error is not None:
        raise cleanup_error
    return 0


def _label_released(session: Any) -> bool | None:
    traci = getattr(session, "traci_api", None)
    if traci is None:
        return None
    try:
        traci.getConnection(session.connection_label)
    except Exception:
        return True
    return False


def _error_record(error: BaseException | None) -> dict[str, str] | None:
    if error is None:
        return None
    return {"type": type(error).__name__, "message": str(error)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-execution", action="store_true")
    parser.add_argument("--output-base", type=Path, default=DEFAULT_OUTPUT_BASE)
    args = parser.parse_args(argv)
    if not args.authorize_execution:
        parser.error("default deny: a separate explicit authorization is required")
    try:
        return _run(args.output_base.expanduser().resolve())
    except BaseException as exc:
        print(f"F15A diagnostic failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
