"""Fail-closed aggregation of completed shared-evaluation suite outputs.

The aggregator only reads the suite manifest, prepared payload metadata, and
per-strategy event artifacts. It publishes three CSVs into a new comparison
directory and never edits the inputs.
"""

from __future__ import annotations

import csv
from datetime import date
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import uuid
from typing import Any, Mapping, Sequence

from dqn_evaluation_controllers import VSL_ACTIONS_KMH
from evaluation_event_sinks import (
    DECISION_COLUMNS,
    EVENT_SCHEMA_VERSION,
    HOURLY_COLUMNS,
    INTERVAL_COLUMNS,
    RESULT_DIRECTORY_NAME,
)
from evaluation_suite_manifest import (
    DQN_STRATEGY_IDS,
    EXPECTED_STRATEGY_IDS,
    FIXED_SPEEDS_KMH,
    SUITE_SCHEMA_VERSION,
    SuiteManifestStore,
    _slug_with_digest,
)
from prepared_dataset_io import (
    _canonical_config_hash,
    load_prepared_dataset_with_metadata,
)


COMPARISON_DIRECTORY_NAME = "comparison_results_v1"
OUTPUT_FILENAMES = (
    "comparison.csv",
    "metrics.csv",
    "action_distribution.csv",
)


class EvaluationSuiteAggregationError(ValueError):
    """A suite or strategy artifact is incomplete, inconsistent, or unsafe."""


def _fail(message: str) -> None:
    raise EvaluationSuiteAggregationError(message)


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(
                handle,
                parse_constant=lambda item: _reject_constant(item, path),
                object_pairs_hook=_unique_object_pairs,
            )
    except (OSError, json.JSONDecodeError) as exc:
        raise EvaluationSuiteAggregationError(f"Could not read {label} {path}: {exc}") from exc
    if not isinstance(value, dict):
        _fail(f"{label} must be a JSON object: {path}")
    return value


def _unique_object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail(f"Duplicate JSON object key {key!r} is not allowed.")
        result[key] = value
    return result


def _reject_constant(value: str, path: Path) -> None:
    raise EvaluationSuiteAggregationError(f"Non-finite JSON value {value!r} in {path}.")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise EvaluationSuiteAggregationError(f"Could not hash input {path}: {exc}") from exc
    return digest.hexdigest()


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _number(value: Any, label: str, *, nonnegative: bool = True) -> float:
    if isinstance(value, bool):
        _fail(f"{label} must be a finite number.")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise EvaluationSuiteAggregationError(f"{label} must be a finite number.") from exc
    if not math.isfinite(result) or (nonnegative and result < 0):
        _fail(f"{label} must be a finite {'nonnegative ' if nonnegative else ''}number.")
    return result


def _integer(value: Any, label: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool):
        _fail(f"{label} must be an integer >= {minimum}.")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str) and value.strip().isdigit():
        result = int(value.strip())
    else:
        _fail(f"{label} must be an integer >= {minimum}.")
    if result < minimum:
        _fail(f"{label} must be an integer >= {minimum}.")
    return result


def _strict_json_integer(value: Any, label: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        _fail(f"{label} must be an integer >= {minimum}.")
    return value


def _validate_approval_record(record: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(record, Mapping) or record.get("decision_status") != "approved":
        _fail(f"Operational suite {label} approval is missing, malformed, or not approved.")
    for key in ("approver", "reference"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            _fail(f"Operational suite {label} approval requires {key}.")
    value = record.get("approval_date")
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        parsed = None
    if parsed is None or parsed.isoformat() != value:
        _fail(f"Operational suite {label} approval_date must use canonical YYYY-MM-DD format.")
    return record


def _has_operational_v2_metadata(manifest: Mapping[str, Any], strategies: Sequence[Mapping[str, Any]]) -> bool:
    version_present = "operational_metadata_version" in manifest
    version = manifest.get("operational_metadata_version")
    has_v2_fields = any(key in manifest for key in (
        "approval_metadata", "seed_policy", "runtime_provenance"
    )) or any("checkpoint_seed" in item for item in strategies)
    if not version_present:
        if has_v2_fields:
            _fail("Manifest contains operational-v2 fields but omits operational_metadata_version.")
        return False
    if isinstance(version, bool) or not isinstance(version, int) or version != 2:
        _fail(f"Unsupported operational metadata version: {version!r}.")
    return True


def _validate_v2_approvals(
    manifest: Mapping[str, Any],
    strategies: Sequence[Mapping[str, Any]],
    demand_hash: str,
) -> None:
    approvals = manifest.get("approval_metadata")
    if not isinstance(approvals, Mapping):
        _fail("Operational-v2 manifest requires a complete approval_metadata object.")
    demand_approval = _validate_approval_record(approvals.get("demand"), "demand")
    checkpoint_approval = _validate_approval_record(approvals.get("checkpoints"), "checkpoint")
    seed_approval = _validate_approval_record(approvals.get("seed_policy"), "seed-policy")

    approved_demand_hash = demand_approval.get("approved_configuration_sha256")
    if not _is_sha256(approved_demand_hash) or approved_demand_hash != demand_hash:
        _fail("Approved demand/route hash differs from the selected demand input.")

    assignments = checkpoint_approval.get("approved_assignments")
    if not isinstance(assignments, Mapping) or set(assignments) != set(DQN_STRATEGY_IDS):
        _fail("Approved checkpoint assignments must contain exactly the four DQN strategy IDs.")
    strategy_by_id = {item.get("strategy_id"): item for item in strategies}
    project_root = Path(str(manifest.get("project_root", ""))).expanduser().resolve()
    seen_paths: set[Path] = set()
    seen_hashes: set[str] = set()
    for strategy_id in DQN_STRATEGY_IDS:
        strategy = strategy_by_id[strategy_id]
        assignment = assignments[strategy_id]
        if not isinstance(assignment, Mapping):
            _fail(f"Approved checkpoint assignment for {strategy_id!r} is malformed.")
        approved_path_raw = assignment.get("checkpoint_path")
        recorded_path_raw = strategy.get("checkpoint_path")
        if not isinstance(approved_path_raw, str) or not approved_path_raw.strip():
            _fail(f"Approved checkpoint path is missing for {strategy_id!r}.")
        if not isinstance(recorded_path_raw, str) or not recorded_path_raw.strip():
            _fail(f"Strategy checkpoint path is missing for {strategy_id!r}.")
        approved_path = Path(approved_path_raw).expanduser()
        recorded_path = Path(recorded_path_raw).expanduser()
        if not approved_path.is_absolute():
            approved_path = project_root / approved_path
        if not recorded_path.is_absolute():
            recorded_path = project_root / recorded_path
        approved_path = approved_path.resolve()
        recorded_path = recorded_path.resolve()
        if approved_path != recorded_path:
            _fail(f"Approved checkpoint path differs from strategy record for {strategy_id!r}.")

        approved_hash = assignment.get("checkpoint_sha256")
        recorded_hash = strategy.get("checkpoint_sha256")
        if not _is_sha256(approved_hash) or approved_hash != recorded_hash:
            _fail(f"Approved checkpoint SHA-256 differs from strategy record for {strategy_id!r}.")
        if not approved_path.is_file() or _sha256(approved_path) != approved_hash:
            _fail(f"Approved checkpoint file is missing or its SHA-256 differs for {strategy_id!r}.")

        approved_seed = _strict_json_integer(
            assignment.get("checkpoint_seed"), f"{strategy_id}.approved_checkpoint_seed"
        )
        recorded_seed = _strict_json_integer(
            strategy.get("checkpoint_seed"), f"{strategy_id}.checkpoint_seed"
        )
        if approved_seed != recorded_seed:
            _fail(f"Approved checkpoint seed differs from strategy record for {strategy_id!r}.")
        if approved_path in seen_paths or approved_hash in seen_hashes:
            _fail("Duplicate approved DQN checkpoint path or hash assignment is not allowed.")
        seen_paths.add(approved_path)
        seen_hashes.add(approved_hash)

    simulation_config = manifest.get("simulation_config")
    if not isinstance(simulation_config, Mapping):
        _fail("Operational-v2 manifest lacks simulation_config.")
    config_seed = _strict_json_integer(simulation_config.get("random_seed"), "simulation_config.random_seed")
    manifest_sumo_seed = _strict_json_integer(manifest.get("sumo_seed"), "sumo_seed")
    approved_sumo_seed = _strict_json_integer(seed_approval.get("sumo_seed"), "approved SUMO seed")
    solver_seed = _strict_json_integer(manifest.get("ramp_flow_solver_seed"), "ramp_flow_solver_seed")
    approved_solver_seed = _strict_json_integer(
        seed_approval.get("ramp_flow_solver_seed"), "approved ramp-flow solver seed"
    )
    if config_seed != manifest_sumo_seed or approved_sumo_seed != manifest_sumo_seed:
        _fail("Approved SUMO seed does not match the manifest and simulation configuration.")
    if approved_solver_seed != solver_seed:
        _fail("Approved solver seed does not match the suite manifest.")

    seed_policy = manifest.get("seed_policy")
    if not isinstance(seed_policy, Mapping):
        _fail("Operational-v2 manifest requires a seed_policy object.")
    reset = seed_approval.get("sumo_seed_reset_each_hour")
    if not isinstance(reset, bool) or reset is not True or reset != seed_policy.get("sumo_seed_reset_each_hour"):
        _fail("Approved hourly SUMO seed-reset policy is invalid or inconsistent.")
    for key in ("ramp_flow_rng_independence_policy", "replication_policy"):
        if seed_approval.get(key) != seed_policy.get(key):
            _fail(f"Approved seed-policy field {key!r} differs from the suite manifest.")
    replication = seed_approval.get("replication_policy")
    if not isinstance(replication, Mapping) or replication.get("mode") != "single_paired_seed":
        _fail("Approved replication policy is missing or unsupported.")
    count = _strict_json_integer(replication.get("replication_count"), "replication_count")
    if count != 1:
        _fail("This suite implementation supports exactly one replication.")


def _same_number(actual: Any, expected: float, label: str) -> float:
    result = _number(actual, label)
    if not math.isclose(result, expected, rel_tol=1e-12, abs_tol=1e-9):
        _fail(f"{label} does not match event data: expected {expected}, found {result}.")
    return result


def _read_csv(path: Path, expected_columns: Sequence[str], label: str) -> list[dict[str, str]]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            columns = reader.fieldnames
            if columns != list(expected_columns):
                _fail(
                    f"{label} has an unexpected header in {path}; "
                    f"expected {list(expected_columns)!r}, found {columns!r}."
                )
            rows = list(reader)
    except EvaluationSuiteAggregationError:
        raise
    except (OSError, csv.Error, UnicodeError) as exc:
        raise EvaluationSuiteAggregationError(f"Could not read {label} {path}: {exc}") from exc
    if any(None in row for row in rows):
        _fail(f"{label} contains a row with more fields than its header: {path}")
    return rows


def _expected_schedule(manifest: Mapping[str, Any]) -> dict[str, Any]:
    schedule = manifest.get("schedule")
    config = manifest.get("simulation_config")
    if not isinstance(schedule, Mapping) or not isinstance(config, Mapping):
        _fail("Suite manifest must include schedule and simulation_config objects.")
    expected = {
        "hours": 24,
        "step_length_seconds": config.get("step_length"),
        "decision_interval_seconds": config.get("decision_interval_seconds"),
        "demand_interval_count": 1440,
        "steps_per_interval": None,
        "total_steps": 345600,
        "duration_seconds": 86400,
    }
    step = _number(expected["step_length_seconds"], "simulation_config.step_length")
    decision = _number(
        expected["decision_interval_seconds"],
        "simulation_config.decision_interval_seconds",
    )
    steps_per_interval = decision / step
    if not steps_per_interval.is_integer():
        _fail("Production decision interval is not an integer number of simulation steps.")
    expected["steps_per_interval"] = int(steps_per_interval)
    for key, value in expected.items():
        if isinstance(value, int) and not isinstance(value, bool):
            _strict_json_integer(schedule.get(key), f"schedule.{key}")
        if schedule.get(key) != value:
            _fail(f"Suite schedule field {key!r} must be {value!r}, found {schedule.get(key)!r}.")
    if schedule.get("hours") != 24 or expected["steps_per_interval"] * 1440 != 345600:
        _fail("Suite schedule does not represent the required production full day.")
    config_seed = _strict_json_integer(config.get("random_seed"), "simulation_config.random_seed")
    manifest_seed = _strict_json_integer(manifest.get("sumo_seed"), "sumo_seed")
    if manifest_seed != config_seed:
        _fail("Suite SUMO seed does not match simulation_config.random_seed.")
    _strict_json_integer(manifest.get("ramp_flow_solver_seed"), "ramp_flow_solver_seed")
    return dict(schedule)


def _validate_manifest(manifest_path: Path) -> tuple[dict[str, Any], Path, dict[str, Any]]:
    if not manifest_path.is_file():
        _fail(f"Suite manifest does not exist: {manifest_path}")
    manifest_path = manifest_path.resolve()
    suite_root = manifest_path.parent.resolve()
    if manifest_path.name != SuiteManifestStore.MANIFEST_NAME:
        _fail(f"Expected {SuiteManifestStore.MANIFEST_NAME!r}: {manifest_path}")
    manifest = _read_json(manifest_path, "suite manifest")
    if manifest.get("schema_version") != SUITE_SCHEMA_VERSION:
        _fail("Unsupported suite manifest schema version.")
    if manifest.get("suite_root") != str(suite_root):
        _fail("Suite manifest root does not match its containing directory.")
    if manifest.get("suite_status") != "completed" or manifest.get("suite_complete") is not True:
        _fail("Only a fully completed suite can be aggregated.")
    if manifest.get("policy_verification_status") != "completed":
        _fail("All DQN policies must be verified in the suite manifest.")
    if manifest.get("expected_strategy_ids") != list(EXPECTED_STRATEGY_IDS):
        _fail("Suite manifest expected strategy list is missing, duplicated, or out of order.")
    if not isinstance(manifest.get("suite_id"), str) or not manifest["suite_id"].strip():
        _fail("Suite manifest suite_id is missing or invalid.")

    strategies = manifest.get("strategies")
    if not isinstance(strategies, list):
        _fail("Suite manifest strategies must be an ordered list.")
    actual_ids = [item.get("strategy_id") for item in strategies if isinstance(item, dict)]
    if len(actual_ids) != len(strategies) or actual_ids != list(EXPECTED_STRATEGY_IDS):
        _fail("Suite must contain each of the eight expected strategy IDs exactly once.")
    operational_v2 = _has_operational_v2_metadata(manifest, strategies)
    for item in strategies:
        sid = item["strategy_id"]
        if item.get("preflight_status") != "preflight_passed":
            _fail(f"Strategy {sid!r} did not pass preflight.")
        if item.get("handoff_status") != "completed":
            _fail(f"Strategy {sid!r} has no completed prepared handoff.")
        if item.get("execution_status") != "completed":
            _fail(f"Strategy {sid!r} is not completed.")
        expected_policy = "completed" if sid in DQN_STRATEGY_IDS else "not_applicable"
        if item.get("policy_status") != expected_policy:
            _fail(f"Strategy {sid!r} has unexpected policy status {item.get('policy_status')!r}.")
        if sid in FIXED_SPEEDS_KMH:
            if item.get("fixed_speed_kmh") != FIXED_SPEEDS_KMH[sid]:
                _fail(f"Strategy {sid!r} has an unexpected fixed speed in the manifest.")
            if item.get("checkpoint_path") is not None or item.get("checkpoint_sha256") is not None:
                _fail(f"Fixed-VSL strategy {sid!r} unexpectedly references a checkpoint.")
        elif not item.get("checkpoint_path") or not _is_sha256(item.get("checkpoint_sha256")):
            _fail(f"DQN strategy {sid!r} lacks an explicit checkpoint selection and hash.")
        elif operational_v2:
            seed = item.get("checkpoint_seed")
            _strict_json_integer(seed, f"{sid}.checkpoint_seed")

    schedule = _expected_schedule(manifest)
    payload = manifest.get("payload")
    if not isinstance(payload, Mapping):
        _fail("Suite manifest payload metadata is missing.")
    payload_path = Path(str(payload.get("path", ""))).expanduser().resolve()
    payload_hash = payload.get("sha256")
    dataset_id = payload.get("dataset_id")
    if not _is_sha256(payload_hash) or not _is_sha256(dataset_id):
        _fail("Suite manifest payload hash and dataset_id must be SHA-256 values.")
    if not payload_path.is_file() or _sha256(payload_path) != payload_hash:
        _fail("Prepared payload is missing or its content hash differs from the suite manifest.")
    try:
        _, _, metadata = load_prepared_dataset_with_metadata(payload_path)
    except (OSError, ValueError) as exc:
        raise EvaluationSuiteAggregationError(f"Prepared payload failed schema validation: {exc}") from exc
    if not isinstance(metadata, Mapping) or metadata.get("dataset_id") != dataset_id:
        _fail("Prepared payload metadata dataset_id differs from the suite manifest.")
    for hash_name in ("dataset_config_sha256", "simulation_config_sha256"):
        if not _is_sha256(payload.get(hash_name)) or metadata.get(hash_name) != payload.get(hash_name):
            _fail(f"Prepared payload {hash_name} differs from the suite manifest.")

    effective_dataset = manifest.get("effective_dataset_config")
    simulation_config = manifest.get("simulation_config")
    if not isinstance(effective_dataset, Mapping) or not isinstance(simulation_config, Mapping):
        _fail("Suite manifest lacks effective dataset or simulation configuration.")
    try:
        dataset_config_hash = _canonical_config_hash(dict(effective_dataset), "dataset_config")
        simulation_config_hash = _canonical_config_hash(dict(simulation_config), "simulation_config")
    except (TypeError, ValueError) as exc:
        raise EvaluationSuiteAggregationError(f"Could not validate manifest configuration hashes: {exc}") from exc
    if dataset_config_hash != payload.get("dataset_config_sha256"):
        _fail("Effective dataset configuration hash does not match the prepared payload.")
    if simulation_config_hash != payload.get("simulation_config_sha256"):
        _fail("Simulation configuration hash does not match the prepared payload.")

    demand = manifest.get("demand_flow_selection")
    if not isinstance(demand, Mapping) or demand.get("mode") not in {"original", "override"}:
        _fail("Suite manifest demand-flow selection is missing or invalid.")
    demand_path = Path(str(demand.get("path", ""))).expanduser().resolve()
    demand_hash = demand.get("sha256")
    if not _is_sha256(demand_hash):
        _fail("Suite demand-flow hash is invalid.")
    if operational_v2:
        _validate_v2_approvals(manifest, strategies, demand_hash)
    inputs = manifest.get("simulation_input_provenance")
    if not isinstance(inputs, list):
        _fail("Suite simulation input provenance must be a list.")
    input_paths: set[Path] = set()
    for provenance in inputs:
        if not isinstance(provenance, Mapping) or not _is_sha256(provenance.get("sha256")):
            _fail("Suite simulation input provenance contains an invalid record.")
        input_path = Path(str(provenance.get("path", ""))).expanduser().resolve()
        if not str(provenance.get("path", "")).strip() or input_path in input_paths:
            _fail("Suite simulation input provenance contains an empty or duplicate path.")
        input_paths.add(input_path)
    recorded_demand_hashes = [
        item.get("sha256") for item in inputs
        if isinstance(item, Mapping) and Path(str(item.get("path", ""))).resolve() == demand_path
    ]
    if recorded_demand_hashes != [demand_hash]:
        _fail("Demand-flow selection does not match the suite's recorded simulation input provenance.")
    override = manifest.get("flow_file_override")
    if (demand.get("mode") == "original" and override is not None) or (
        demand.get("mode") == "override" and Path(str(override)).resolve() != demand_path
    ):
        _fail("Suite demand-flow selection and flow_file_override are inconsistent.")

    network_config = manifest.get("network_config")
    project_root = Path(str(manifest.get("project_root", ""))).resolve()
    sumocfg_path = Path(str(manifest.get("sumocfg_path", ""))).expanduser()
    if not isinstance(network_config, Mapping) or not str(manifest.get("project_root", "")).strip():
        _fail("Suite manifest lacks its network configuration or project root.")
    configured_sumocfg = Path(str(network_config.get("sumocfg", ""))).expanduser()
    if not configured_sumocfg.is_absolute():
        configured_sumocfg = project_root / configured_sumocfg
    if not sumocfg_path.is_absolute():
        sumocfg_path = project_root / sumocfg_path
    if configured_sumocfg.resolve() != sumocfg_path.resolve() or sumocfg_path.resolve() not in input_paths:
        _fail("SUMO configuration path does not match the recorded input provenance.")

    session_base = Path(str(manifest.get("session_output_base", ""))).resolve()
    try:
        session_base.relative_to(suite_root)
    except ValueError as exc:
        raise EvaluationSuiteAggregationError("Session output base is outside the suite root.") from exc
    if session_base == suite_root:
        _fail("Session output base must be a child of suite root.")
    for item in strategies:
        sid = item["strategy_id"]
        run_id = item.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            _fail(f"Strategy {sid!r} has an invalid run ID.")
        expected_root = (session_base / _slug_with_digest(sid) / run_id).resolve()
        declared_root = Path(str(item.get("output_root", ""))).resolve()
        if declared_root != expected_root:
            _fail(f"Strategy {sid!r} output root does not match the suite session layout.")
        try:
            declared_root.relative_to(suite_root)
        except ValueError as exc:
            raise EvaluationSuiteAggregationError(f"Strategy {sid!r} output is outside suite root.") from exc

    context = {
        "suite_root": suite_root,
        "suite_id": manifest.get("suite_id"),
        "dataset_id": dataset_id,
        "payload_sha256": payload_hash,
        "dataset_config_sha256": payload["dataset_config_sha256"],
        "simulation_config_sha256": payload["simulation_config_sha256"],
        "demand": dict(demand),
        "sumo_seed": manifest.get("sumo_seed"),
        "solver_seed": manifest.get("ramp_flow_solver_seed"),
        "schedule": schedule,
        "simulation_config": dict(simulation_config),
        "session_output_base": session_base,
        "input_paths": input_paths,
        "payload_path": payload_path,
    }
    return manifest, suite_root, context


def _validate_event_identity(
    rows: Sequence[Mapping[str, str]],
    *,
    strategy_id: str,
    run_id: str,
    dataset_id: str,
    family: str,
    label: str,
) -> None:
    if not rows:
        _fail(f"{label} is empty for strategy {strategy_id!r}.")
    for row in rows:
        if row.get("schema_version") != str(EVENT_SCHEMA_VERSION):
            _fail(f"{label} has unsupported schema version for {strategy_id!r}.")
        if row.get("strategy_id") != strategy_id or row.get("run_id") != run_id:
            _fail(f"{label} strategy/run identity mismatch for {strategy_id!r}.")
        if row.get("dataset_id") != dataset_id:
            _fail(f"{label} dataset identity mismatch for {strategy_id!r}.")
        if row.get("strategy_family") != family:
            _fail(f"{label} strategy family mismatch for {strategy_id!r}.")


def _row_int(row: Mapping[str, str], key: str, label: str) -> int:
    return _integer(row.get(key), f"{label}.{key}")


def _row_float(row: Mapping[str, str], key: str, label: str) -> float:
    return _number(row.get(key), f"{label}.{key}")


def _validate_decisions(
    rows: list[dict[str, str]], strategy_id: str, run_id: str, dataset_id: str
) -> dict[int, int]:
    family = "fixed_vsl" if strategy_id in FIXED_SPEEDS_KMH else strategy_id
    _validate_event_identity(
        rows, strategy_id=strategy_id, run_id=run_id, dataset_id=dataset_id,
        family=family, label="decision_events.csv",
    )
    if len(rows) != 1440:
        _fail(f"Strategy {strategy_id!r} must have 1,440 decision events; found {len(rows)}.")
    counts = {speed: 0 for speed in VSL_ACTIONS_KMH}
    for index, row in enumerate(rows):
        hour, minute = divmod(index, 60)
        if (
            _row_int(row, "hour_index", "decision") != hour
            or _row_int(row, "minute_index", "decision") != minute
            or _row_int(row, "dataset_row_index", "decision") != index
            or _row_int(row, "decision_index", "decision") != index
        ):
            _fail(f"Decision event row {index} is missing, duplicated, or out of order for {strategy_id!r}.")
        if not math.isclose(_row_float(row, "simulation_time_seconds", "decision"), index * 60.0):
            _fail(f"Decision event time is inconsistent at row {index} for {strategy_id!r}.")
        if not math.isclose(_row_float(row, "decision_time_seconds", "decision"), index * 60.0):
            _fail(f"Decision timestamp is inconsistent at row {index} for {strategy_id!r}.")
        action_index = _row_int(row, "selected_action_index", "decision")
        if action_index >= len(VSL_ACTIONS_KMH):
            _fail(f"Invalid action index in decision event for {strategy_id!r}.")
        expected_speed = VSL_ACTIONS_KMH[action_index]
        selected_speed = _row_int(row, "selected_action_kmh", "decision")
        applied_speed = _row_int(row, "applied_vsl_kmh", "decision")
        if selected_speed != expected_speed or applied_speed != expected_speed:
            _fail(f"Selected and applied VSL do not match action index for {strategy_id!r}, row {index}.")
        counts[expected_speed] += 1
    if sum(counts.values()) != len(rows):
        _fail(f"Action counts do not reconcile with decision events for {strategy_id!r}.")
    return counts


def _validate_intervals(
    rows: list[dict[str, str]], strategy_id: str, run_id: str, dataset_id: str
) -> tuple[float, float, float, float, float]:
    family = "fixed_vsl" if strategy_id in FIXED_SPEEDS_KMH else strategy_id
    _validate_event_identity(
        rows, strategy_id=strategy_id, run_id=run_id, dataset_id=dataset_id,
        family=family, label="interval_observations.csv",
    )
    if len(rows) != 1440:
        _fail(f"Strategy {strategy_id!r} must have 1,440 completed intervals; found {len(rows)}.")
    counts: list[float] = []
    speeds: list[float] = []
    occupancies: list[float] = []
    halting: list[float] = []
    max_halting: list[float] = []
    for index, row in enumerate(rows):
        hour, minute = divmod(index, 60)
        expected = {
            "hour_index": hour,
            "minute_index": minute,
            "dataset_row_index": index,
        }
        for key, value in expected.items():
            if _row_int(row, key, "interval") != value:
                _fail(f"Interval row {index} is missing, duplicated, or out of order for {strategy_id!r}.")
        times = {
            "global_start_time_seconds": index * 60.0,
            "global_end_time_seconds": (index + 1) * 60.0,
            "session_start_time_seconds": minute * 60.0,
            "session_end_time_seconds": (minute + 1) * 60.0,
        }
        for key, value in times.items():
            if not math.isclose(_row_float(row, key, "interval"), value):
                _fail(f"Interval {key} mismatch at row {index} for {strategy_id!r}.")
        counts.append(_row_float(row, "completed_vehicle_count", "interval"))
        speeds.append(_row_float(row, "completed_mean_speed_kmh", "interval"))
        occupancies.append(_row_float(row, "completed_occupancy_raw", "interval"))
        halting.append(_row_float(row, "interval_average_halting", "interval"))
        max_halting.append(_row_float(row, "interval_maximum_halting", "interval"))
    return (
        sum(speeds) / len(speeds),
        sum(counts) / len(counts),
        sum(occupancies) / len(occupancies),
        sum(halting) / len(halting),
        max(max_halting),
    )


def _validate_hourly(
    rows: list[dict[str, str]],
    strategy_id: str,
    run_id: str,
    dataset_id: str,
    schedule: Mapping[str, Any],
) -> None:
    family = "fixed_vsl" if strategy_id in FIXED_SPEEDS_KMH else strategy_id
    _validate_event_identity(
        rows, strategy_id=strategy_id, run_id=run_id, dataset_id=dataset_id,
        family=family, label="hourly_summary.csv",
    )
    if len(rows) != 24:
        _fail(f"Strategy {strategy_id!r} must have 24 hourly summaries; found {len(rows)}.")
    decisions_per_hour = schedule["demand_interval_count"] // schedule["hours"]
    steps_per_hour = schedule["total_steps"] // schedule["hours"]
    duration_per_hour = schedule["duration_seconds"] // schedule["hours"]
    for hour, row in enumerate(rows):
        values = {
            "hour_index": hour,
            "global_start_time_seconds": hour * 3600,
            "global_end_time_seconds": (hour + 1) * 3600,
            "completed_decisions": decisions_per_hour,
            "completed_intervals": decisions_per_hour,
            "completed_simulation_steps": steps_per_hour,
            "completed_duration_seconds": duration_per_hour,
        }
        for key, expected in values.items():
            if _row_int(row, key, "hourly") != expected:
                _fail(f"Hourly summary {key} mismatch for {strategy_id!r}, hour {hour}.")
        for key in ("mean_vehicle_count", "mean_speed_kmh", "mean_occupancy_raw", "mean_halting"):
            _row_float(row, key, "hourly")


def _validate_summary(
    summary: Mapping[str, Any],
    record: Mapping[str, Any],
    context: Mapping[str, Any],
    interval_means: tuple[float, float, float, float, float],
) -> None:
    sid = str(record["strategy_id"])
    schedule = context["schedule"]
    expected = {
        "schema_version": EVENT_SCHEMA_VERSION,
        "status": "completed",
        "run_id": record["run_id"],
        "strategy_id": sid,
        "strategy_family": "fixed_vsl" if sid in FIXED_SPEEDS_KMH else sid,
        "dataset_id": context["dataset_id"],
        "completed_hour_count": 24,
        "decision_count": schedule["demand_interval_count"],
        "completed_interval_count": schedule["demand_interval_count"],
        "metric_interval_count": schedule["demand_interval_count"],
        "completed_simulation_steps": schedule["total_steps"],
        "completed_demand_duration_seconds": schedule["duration_seconds"],
    }
    for key, value in expected.items():
        if isinstance(value, int) and not isinstance(value, bool):
            _strict_json_integer(summary.get(key), f"{sid}.{key}")
        if summary.get(key) != value:
            _fail(f"Strategy {sid!r} summary field {key!r} must be {value!r}, found {summary.get(key)!r}.")
    if record.get("result_summary") != dict(summary):
        _fail(f"Strategy {sid!r} summary differs from the completed result recorded in suite manifest.")
    mean_speed, mean_count, mean_occupancy, mean_halting, maximum_halting = interval_means
    _same_number(summary.get("mean_speed_kmh"), mean_speed, f"{sid}.mean_speed_kmh")
    _same_number(summary.get("mean_vehicle_count"), mean_count, f"{sid}.mean_vehicle_count")
    _same_number(summary.get("mean_occupancy_raw"), mean_occupancy, f"{sid}.mean_occupancy_raw")
    _same_number(summary.get("mean_halting"), mean_halting, f"{sid}.mean_halting")
    _same_number(summary.get("maximum_halting"), maximum_halting, f"{sid}.maximum_halting")


def _csv_bytes(columns: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> bytes:
    from io import StringIO

    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(columns), extrasaction="raise", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def _strategy_outputs(
    manifest: Mapping[str, Any], context: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    comparison_rows: list[dict[str, Any]] = []
    metric_rows: list[dict[str, Any]] = []
    action_rows: list[dict[str, Any]] = []
    schedule = context["schedule"]
    sim_config = context["simulation_config"]
    for record in manifest["strategies"]:
        sid = record["strategy_id"]
        run_id = record["run_id"]
        output_root = Path(record["output_root"]).resolve()
        result_dir = output_root / RESULT_DIRECTORY_NAME
        if not result_dir.is_dir():
            _fail(f"Missing per-strategy event output directory: {result_dir}")
        summary_path = result_dir / "strategy_summary.json"
        decision_path = result_dir / "decision_events.csv"
        interval_path = result_dir / "interval_observations.csv"
        hourly_path = result_dir / "hourly_summary.csv"
        summary = _read_json(summary_path, "strategy summary")
        if not isinstance(summary.get("aggregation"), Mapping) or not isinstance(summary.get("schema_semantics"), Mapping):
            _fail(f"Strategy {sid!r} summary is missing aggregation/schema semantics.")
        decision_rows = _read_csv(decision_path, DECISION_COLUMNS, "decision events")
        interval_rows = _read_csv(interval_path, INTERVAL_COLUMNS, "interval observations")
        hourly_rows = _read_csv(hourly_path, HOURLY_COLUMNS, "hourly summary")
        action_counts = _validate_decisions(
            decision_rows, sid, run_id, context["dataset_id"]
        )
        interval_means = _validate_intervals(
            interval_rows, sid, run_id, context["dataset_id"]
        )
        _validate_hourly(
            hourly_rows, sid, run_id, context["dataset_id"], schedule
        )
        _validate_summary(summary, record, context, interval_means)

        mean_speed, mean_count, mean_occupancy, mean_halting, maximum_halting = interval_means
        common = {
            "suite_id": context["suite_id"],
            "strategy_id": sid,
            "run_id": run_id,
            "strategy_family": summary["strategy_family"],
            "dataset_id": context["dataset_id"],
            "payload_sha256": context["payload_sha256"],
            "dataset_config_sha256": context["dataset_config_sha256"],
            "simulation_config_sha256": context["simulation_config_sha256"],
            "demand_mode": context["demand"]["mode"],
            "demand_path": context["demand"]["path"],
            "demand_sha256": context["demand"]["sha256"],
            "sumo_seed": context["sumo_seed"],
            "ramp_flow_solver_seed": context["solver_seed"],
            "step_length_seconds": sim_config["step_length"],
            "decision_interval_seconds": sim_config["decision_interval_seconds"],
            "completed_duration_seconds": schedule["duration_seconds"],
            "completed_simulation_steps": schedule["total_steps"],
            "decision_interval_count": len(decision_rows),
            "observation_interval_count": len(interval_rows),
            "hourly_session_count": len(hourly_rows),
            "mean_vehicle_speed_kmh": mean_speed,
            "mean_vehicle_count": mean_count,
            "mean_occupancy_raw": mean_occupancy,
            "mean_halting_vehicles": mean_halting,
            "maximum_halting_vehicles": maximum_halting,
        }
        comparison_rows.append(common)
        metric_definitions = (
            ("mean_vehicle_speed_kmh", mean_speed, "km/h", "1,440 completed intervals", "Arithmetic mean of interval mean speeds; interval speed averages samples with vehicles, or is zero if none."),
            ("mean_vehicle_count", mean_count, "vehicles", "1,440 completed intervals", "Arithmetic mean of interval-average vehicle counts."),
            ("mean_occupancy_raw", mean_occupancy, "raw SUMO occupancy; unconverted", "1,440 completed intervals", "Arithmetic mean of raw interval occupancy; source schema does not assert a converted unit."),
            ("mean_halting_vehicles", mean_halting, "vehicles", "1,440 completed intervals", "Arithmetic mean of interval-average halting counts."),
            ("maximum_halting_vehicles", maximum_halting, "vehicles", "all completed intervals", "Maximum of interval maximum halting counts."),
            ("completed_duration_seconds", schedule["duration_seconds"], "seconds", "one full evaluation", "Completed demand duration recorded by the validated strategy summary."),
            ("completed_simulation_steps", schedule["total_steps"], "steps", "one full evaluation", "Completed SUMO steps recorded by the validated strategy summary."),
            ("decision_intervals", len(decision_rows), "decisions", "one full evaluation", "Count of validated decision-event rows."),
            ("observation_intervals", len(interval_rows), "intervals", "one full evaluation", "Count of validated completed interval-observation rows."),
            ("hourly_sessions", len(hourly_rows), "sessions", "one full evaluation", "Count of validated hourly summary rows."),
        )
        for name, value, unit, denominator, method in metric_definitions:
            metric_rows.append({
                "suite_id": context["suite_id"],
                "strategy_id": sid,
                "metric_name": name,
                "metric_value": value,
                "unit": unit,
                "denominator": denominator,
                "aggregation_method": method,
                "cross_family_comparable": True,
            })
        total_decisions = len(decision_rows)
        for speed in VSL_ACTIONS_KMH:
            count = action_counts[speed]
            action_rows.append({
                "suite_id": context["suite_id"],
                "strategy_id": sid,
                "vsl_action_kmh": speed,
                "decision_count": count,
                "decision_percentage": (100.0 * count / total_decisions),
                "total_decisions": total_decisions,
            })
        if sum(row["decision_count"] for row in action_rows[-len(VSL_ACTIONS_KMH):]) != total_decisions:
            _fail(f"Action distribution does not reconcile for {sid!r}.")
    if [row["strategy_id"] for row in comparison_rows] != list(EXPECTED_STRATEGY_IDS):
        _fail("Aggregation did not produce every strategy exactly once.")
    return comparison_rows, metric_rows, action_rows


def aggregate_evaluation_suite(manifest_path: str | Path) -> Path:
    """Validate a completed suite and atomically publish three comparison CSVs.

    Output is fixed at ``<suite_root>/comparison_results_v1``. Any pre-existing
    destination is treated as a collision and left untouched.
    """
    manifest, suite_root, context = _validate_manifest(Path(manifest_path).expanduser())
    destination = suite_root / COMPARISON_DIRECTORY_NAME
    if os.path.lexists(destination):
        raise FileExistsError(f"Comparison output already exists: {destination}")
    protected_inputs = set(context["input_paths"])
    protected_inputs.add(context["payload_path"].resolve())
    for record in manifest["strategies"]:
        checkpoint = record.get("checkpoint_path")
        if checkpoint:
            protected_inputs.add(Path(checkpoint).resolve().parent)
    for protected in protected_inputs:
        if destination == protected or destination in protected.parents or protected in destination.parents:
            _fail(f"Comparison directory overlaps protected input {protected}.")
    for record in manifest["strategies"]:
        strategy_root = Path(record["output_root"]).resolve()
        if destination == strategy_root or destination in strategy_root.parents or strategy_root in destination.parents:
            _fail("Comparison directory overlaps a strategy output root.")

    comparison, metrics, actions = _strategy_outputs(manifest, context)
    artifacts = {
        "comparison.csv": _csv_bytes(tuple(comparison[0]), comparison),
        "metrics.csv": _csv_bytes(
            ("suite_id", "strategy_id", "metric_name", "metric_value", "unit", "denominator", "aggregation_method", "cross_family_comparable"),
            metrics,
        ),
        "action_distribution.csv": _csv_bytes(
            ("suite_id", "strategy_id", "vsl_action_kmh", "decision_count", "decision_percentage", "total_decisions"),
            actions,
        ),
    }

    staging = suite_root / f".{COMPARISON_DIRECTORY_NAME}.{uuid.uuid4().hex}.tmp"
    staging.mkdir(parents=False, exist_ok=False)
    try:
        for filename in OUTPUT_FILENAMES:
            target = staging / filename
            with target.open("xb") as handle:
                handle.write(artifacts[filename])
                handle.flush()
                os.fsync(handle.fileno())
        if os.path.lexists(destination):
            raise FileExistsError(f"Comparison output appeared during publication: {destination}")
        os.rename(staging, destination)
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging)
        raise
    return destination


__all__ = [
    "COMPARISON_DIRECTORY_NAME",
    "EvaluationSuiteAggregationError",
    "aggregate_evaluation_suite",
]
