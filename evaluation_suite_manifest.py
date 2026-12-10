"""Versioned manifest and fail-closed preflight for shared evaluation suites.

This module plans an eight-controller suite but does not assemble controllers,
load checkpoint tensors, create strategy output directories, or execute SUMO.
Checkpoint preflight is limited to explicit path/hash and registry-contract
validation. The existing prepared-input validator remains authoritative for
payload provenance and configuration hashes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import uuid
import xml.etree.ElementTree as ET
from typing import Any, Mapping, Sequence

from dataset_compatibility_validator import DatasetCompatibilityValidator
from dqn_evaluation_controllers import ADAPTER_TYPES
from prepared_dataset_io import _canonical_config_hash
from shared_evaluation_assembler import (
    FIXED_STRATEGIES,
    _validate_geneva_configuration,
)
from shared_evaluation_prepared_input import (
    _selected_dqn_spec,
    _validate_payload_provenance,
)
from shared_sumo_evaluation_engine import EvaluationSchedule
from sumo_session_backend import (
    _slug_with_digest,
    _validate_original_flow_entry,
    _resolve_sumocfg_inputs,
    validate_sumo_flow_file,
)


SUITE_SCHEMA_VERSION = 1
EXPECTED_STRATEGY_IDS = (
    "original",
    "improved",
    "stability_aware",
    "adaptive_congestion",
    "fixed_vsl_60",
    "fixed_vsl_80",
    "fixed_vsl_100",
    "fixed_vsl_120",
)
DQN_STRATEGY_IDS = frozenset(ADAPTER_TYPES)
FIXED_SPEEDS_KMH = dict(FIXED_STRATEGIES)
SUITE_STATUSES = frozenset(
    {"pending", "preflight_passed", "running", "completed", "failed", "not_started", "blocked"}
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PLACEHOLDER_HASHES = {"0" * 64, "f" * 64}
_PREFLIGHT_SEAL = object()
RAMP_FLOW_RNG_POLICY = "independent_generator_per_strategy_same_seed"
OPERATIONAL_MANIFEST_METADATA_VERSION = 2
_OPERATIONAL_MANIFEST_FIELDS = {
    "schema_version", "operational_metadata_version", "suite_id", "created_at_utc",
    "suite_status", "suite_complete", "policy_verification_status",
    "policy_verification_error", "preparation_error", "suite_root", "project_root", "payload", "dataset_config", "network_config",
    "traffic_group_config", "simulation_config", "sumocfg_path",
    "demand_flow_selection", "flow_file_override", "ramp_flow_solver_seed",
    "approval_metadata", "seed_policy", "schedule", "session_output_base",
    "expected_strategy_ids", "strategies", "sumo_seed", "vsl_control_edge", "simulation_input_provenance", "runtime_provenance", "preflight_errors", "configuration_hashes", "dataset_source_identity", "effective_dataset_config",
}


class SuiteManifestError(ValueError):
    """Invalid suite plan, manifest, or status transition."""


class SuitePreflightError(SuiteManifestError):
    """One or more required preflight checks failed closed."""

    def __init__(self, errors: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]):
        self.errors = tuple(dict(item) for item in errors)
        self.manifest = dict(manifest)
        details = "; ".join(str(item.get("message", "preflight failed")) for item in errors)
        super().__init__(f"Evaluation suite preflight failed: {details}")


@dataclass(frozen=True)
class SuiteStrategyPlan:
    """Explicit output and optional DQN checkpoint selection for one strategy."""

    strategy_id: str
    run_id: str
    output_root: str | Path
    fixed_speed_kmh: int | None = None
    checkpoint_path: str | Path | None = None
    checkpoint_sha256: str | None = None
    checkpoint_seed: int | None = None


@dataclass(frozen=True)
class EvaluationSuitePlan:
    """Inputs shared by all eight independent strategy runs."""

    suite_id: str
    suite_root: str | Path
    session_output_base: str | Path
    payload_path: str | Path
    reporting_labels_path: str | Path | None
    project_root: str | Path
    dataset_config: Mapping[str, Any]
    network_config: Mapping[str, Any]
    traffic_group_config: Mapping[str, Any]
    simulation_config: Mapping[str, Any]
    demand_flow_selection: Mapping[str, Any] | None
    strategies: Sequence[SuiteStrategyPlan]
    ramp_flow_solver_seed: int | None
    flow_file_override: str | Path | None = None
    controller_registry_path: str | Path | None = None
    schedule: EvaluationSchedule | None = None
    sumo_seed_reset_each_hour: bool | None = None
    ramp_flow_rng_independence_policy: str | None = None
    replication_policy: Mapping[str, Any] | None = None
    approval_metadata: Mapping[str, Any] | None = None
    # Optional pins carried when an enriched, approved manifest is rebased
    # into a fresh runtime suite. Direct Python plans remain source-compatible.
    expected_payload_sha256: str | None = None
    expected_configuration_hashes: Mapping[str, Any] | None = None
    expected_dataset_source_identity: Mapping[str, Any] | None = None
    expected_effective_dataset_config: Mapping[str, Any] | None = None


def evaluation_suite_plan_from_manifest(manifest: Mapping[str, Any]) -> EvaluationSuitePlan:
    """Convert an enriched, fully approved v1 manifest to a typed plan.

    This parser is pure: it does not touch files, create directories, consult the
    registry, or load checkpoint tensors. It preserves hashes and resolved
    dataset provenance as expectations for the next preflight. Use
    ``prepare_evaluation_suite_from_manifest`` when rebasing this source record
    into a fresh runtime suite root.
    """
    if not isinstance(manifest, Mapping):
        raise SuiteManifestError("Operational manifest must be a JSON object.")
    if "candidate" in manifest or "unapproved_candidate" in manifest or manifest.get("operational_manifest") is False:
        raise SuiteManifestError("Candidate-only manifest is not an approved operational manifest.")
    if manifest.get("schema_version") != SUITE_SCHEMA_VERSION:
        raise SuiteManifestError(f"Unsupported suite manifest schema_version {manifest.get('schema_version')!r}.")
    if manifest.get("operational_metadata_version") != OPERATIONAL_MANIFEST_METADATA_VERSION:
        raise SuiteManifestError("Unsupported operational_metadata_version.")
    unknown = set(manifest) - _OPERATIONAL_MANIFEST_FIELDS
    missing = _OPERATIONAL_MANIFEST_FIELDS - set(manifest)
    if unknown:
        raise SuiteManifestError(f"Operational manifest has unsupported fields: {sorted(unknown)}.")
    if missing:
        raise SuiteManifestError(f"Operational manifest is missing fields: {sorted(missing)}.")
    if manifest.get("suite_status") not in {"pending", "preflight_passed"}:
        raise SuiteManifestError("Manifest suite_status must be pending or preflight_passed for conversion.")

    for name in ("payload", "dataset_config", "network_config", "traffic_group_config", "simulation_config", "demand_flow_selection", "schedule", "approval_metadata", "seed_policy"):
        if not isinstance(manifest.get(name), Mapping):
            raise SuiteManifestError(f"Operational manifest field {name!r} must be an object.")
    payload = manifest["payload"]
    if set(payload) - {"path", "sha256", "reporting_labels_path", "dataset_id", "dataset_config_sha256", "simulation_config_sha256"}:
        raise SuiteManifestError("Payload object contains unsupported fields.")
    if not isinstance(payload.get("path"), str) or not payload["path"].strip():
        raise SuiteManifestError("Payload path is required.")
    expected_payload_sha256 = _validate_hash(payload.get("sha256"), "preflighted payload SHA-256")
    configuration_hashes = manifest["configuration_hashes"]
    if not isinstance(configuration_hashes, Mapping) or set(configuration_hashes) != {"dataset_config_sha256", "simulation_config_sha256"}:
        raise SuiteManifestError("Enriched configuration_hashes must contain dataset and simulation SHA-256 values.")
    for key, value in configuration_hashes.items():
        _validate_hash(value, f"configuration_hashes.{key}")
    if not isinstance(manifest["dataset_source_identity"], Mapping) or not manifest["dataset_source_identity"]:
        raise SuiteManifestError("Preflighted dataset_source_identity must be a non-empty object.")
    if not isinstance(manifest["effective_dataset_config"], Mapping) or not manifest["effective_dataset_config"]:
        raise SuiteManifestError("Preflighted effective_dataset_config must be a non-empty object.")
    demand = manifest["demand_flow_selection"]
    if not isinstance(demand.get("path"), str) or not demand["path"].strip():
        raise SuiteManifestError("Approved demand selection path is required.")
    selected_demand_hash = _validate_hash(demand.get("sha256"), "selected demand SHA-256")
    approval = manifest["approval_metadata"]
    _validate_approval_record(approval.get("demand"), "Demand/route")
    if _validate_hash(approval["demand"].get("approved_configuration_sha256"), "approved demand configuration SHA-256") != selected_demand_hash:
        raise SuiteManifestError("Approved demand hash differs from selected demand hash.")
    _validate_approval_record(approval.get("checkpoints"), "DQN checkpoint")
    _validate_approval_record(approval.get("seed_policy"), "Evaluation seed policy")

    expected_ids = tuple(EXPECTED_STRATEGY_IDS)
    if tuple(manifest["expected_strategy_ids"]) != expected_ids:
        raise SuiteManifestError("expected_strategy_ids must be the canonical eight controller IDs.")
    raw_strategies = manifest["strategies"]
    if not isinstance(raw_strategies, list) or len(raw_strategies) != len(expected_ids):
        raise SuiteManifestError("Manifest must contain exactly eight strategy records.")
    ids = [item.get("strategy_id") if isinstance(item, Mapping) else None for item in raw_strategies]
    if len(set(ids)) != len(ids) or tuple(ids) != expected_ids:
        raise SuiteManifestError("Strategy records must contain each expected strategy exactly once in canonical order.")

    assignments = approval["checkpoints"].get("approved_assignments")
    if not isinstance(assignments, Mapping) or set(assignments) != set(DQN_STRATEGY_IDS):
        raise SuiteManifestError("Approved checkpoint assignments must cover exactly the four DQN strategies.")
    strategies: list[SuiteStrategyPlan] = []
    for item in raw_strategies:
        required_strategy_fields = {"strategy_id", "controller_type", "family_id", "run_id", "output_root", "fixed_speed_kmh", "checkpoint_path", "checkpoint_sha256", "checkpoint_seed"}
        allowed_strategy_fields = required_strategy_fields | {"preflight_status", "handoff_status", "policy_status", "execution_status", "error", "architecture"}
        if not required_strategy_fields.issubset(item) or set(item) - allowed_strategy_fields:
            raise SuiteManifestError(f"Strategy record {item.get('strategy_id')!r} has missing or unsupported fields.")
        strategy_id = item["strategy_id"]
        if item["controller_type"] != ("fixed_vsl" if strategy_id in FIXED_SPEEDS_KMH else "dqn"):
            raise SuiteManifestError(f"Invalid controller_type for {strategy_id!r}.")
        if item["family_id"] != ("fixed_vsl" if strategy_id in FIXED_SPEEDS_KMH else strategy_id):
            raise SuiteManifestError(f"Invalid family_id for {strategy_id!r}.")
        if not isinstance(item["run_id"], str) or not item["run_id"] or not isinstance(item["output_root"], str) or not item["output_root"]:
            raise SuiteManifestError(f"run_id and output_root are required for {strategy_id!r}.")
        if strategy_id in FIXED_SPEEDS_KMH:
            if item["fixed_speed_kmh"] != FIXED_SPEEDS_KMH[strategy_id] or any(item[key] is not None for key in ("checkpoint_path", "checkpoint_sha256", "checkpoint_seed")):
                raise SuiteManifestError(f"Fixed-VSL record {strategy_id!r} has invalid speed or checkpoint fields.")
            strategies.append(SuiteStrategyPlan(strategy_id, item["run_id"], item["output_root"], fixed_speed_kmh=FIXED_SPEEDS_KMH[strategy_id]))
            continue
        selected_path = item["checkpoint_path"]
        selected_hash = _validate_hash(item["checkpoint_sha256"], f"{strategy_id} selected checkpoint SHA-256")
        selected_seed = item["checkpoint_seed"]
        assignment = assignments[strategy_id]
        if not isinstance(selected_path, str) or not selected_path.strip() or not isinstance(assignment, Mapping):
            raise SuiteManifestError(f"Active checkpoint assignment is missing for {strategy_id!r}; candidates are not assignments.")
        if set(assignment) != {"checkpoint_path", "checkpoint_sha256", "checkpoint_seed"}:
            raise SuiteManifestError(f"Approved assignment for {strategy_id!r} has unsupported fields.")
        if (str(Path(assignment["checkpoint_path"]).resolve()) != str(Path(selected_path).resolve()) or assignment["checkpoint_sha256"] != selected_hash or isinstance(selected_seed, bool) or not isinstance(selected_seed, int) or assignment["checkpoint_seed"] != selected_seed):
            raise SuiteManifestError(f"Approved checkpoint path, hash, or seed differs from selected assignment for {strategy_id!r}.")
        strategies.append(SuiteStrategyPlan(strategy_id, item["run_id"], item["output_root"], checkpoint_path=selected_path, checkpoint_sha256=selected_hash, checkpoint_seed=selected_seed))

    schedule_data = manifest["schedule"]
    if set(schedule_data) != {"hours", "step_length_seconds", "decision_interval_seconds", "demand_interval_count", "steps_per_interval", "total_steps", "duration_seconds"}:
        raise SuiteManifestError("Schedule object has missing or unsupported fields.")
    schedule = EvaluationSchedule(hours=schedule_data["hours"], step_length_seconds=schedule_data["step_length_seconds"], decision_interval_seconds=schedule_data["decision_interval_seconds"])
    if schedule.hours != 24 or schedule_data["demand_interval_count"] != 1440 or schedule_data["steps_per_interval"] != 240 or schedule_data["total_steps"] != 345600 or schedule_data["duration_seconds"] != 86400:
        raise SuiteManifestError("Manifest schedule does not describe the required full-day production schedule.")
    seed_policy = manifest["seed_policy"]
    if set(seed_policy) != {"sumo_seed_reset_each_hour", "ramp_flow_rng_independence_policy", "replication_policy"}:
        raise SuiteManifestError("Seed policy has missing or unsupported fields.")
    if seed_policy["sumo_seed_reset_each_hour"] is not True or seed_policy["ramp_flow_rng_independence_policy"] != RAMP_FLOW_RNG_POLICY or not isinstance(seed_policy["replication_policy"], Mapping):
        raise SuiteManifestError("Seed policy is pending or unsupported.")
    sumo_seed = manifest["sumo_seed"]
    solver_seed = manifest["ramp_flow_solver_seed"]
    seed_approval = approval["seed_policy"]
    if isinstance(sumo_seed, bool) or not isinstance(sumo_seed, int) or seed_approval.get("sumo_seed") != sumo_seed or isinstance(solver_seed, bool) or not isinstance(solver_seed, int) or seed_approval.get("ramp_flow_solver_seed") != solver_seed or seed_approval.get("sumo_seed_reset_each_hour") is not True or seed_approval.get("ramp_flow_rng_independence_policy") != RAMP_FLOW_RNG_POLICY or seed_approval.get("replication_policy") != seed_policy["replication_policy"]:
        raise SuiteManifestError("Approved reproducibility settings are missing or inconsistent.")
    if manifest["simulation_config"].get("random_seed") != sumo_seed:
        raise SuiteManifestError("SUMO seed differs from simulation_config.random_seed.")
    if manifest["vsl_control_edge"] != "N_ES149" or manifest["simulation_config"].get("vsl", {}).get("control_edge") != "N_ES149":
        raise SuiteManifestError("VSL control edge must be N_ES149.")
    return EvaluationSuitePlan(
        suite_id=_validate_suite_id(manifest["suite_id"]), suite_root=manifest["suite_root"],
        session_output_base=manifest["session_output_base"], payload_path=payload["path"],
        reporting_labels_path=payload.get("reporting_labels_path"), project_root=manifest["project_root"],
        dataset_config=manifest["dataset_config"], network_config=manifest["network_config"],
        traffic_group_config=manifest["traffic_group_config"], simulation_config=manifest["simulation_config"],
        demand_flow_selection=demand, strategies=tuple(strategies), ramp_flow_solver_seed=solver_seed,
        flow_file_override=manifest["flow_file_override"], schedule=schedule,
        sumo_seed_reset_each_hour=True, ramp_flow_rng_independence_policy=RAMP_FLOW_RNG_POLICY,
        replication_policy=seed_policy["replication_policy"], approval_metadata=approval,
        expected_payload_sha256=expected_payload_sha256,
        expected_configuration_hashes=dict(configuration_hashes),
        expected_dataset_source_identity=dict(manifest["dataset_source_identity"]),
        expected_effective_dataset_config=dict(manifest["effective_dataset_config"]),
    )


def _pending_approvals() -> dict[str, Any]:
    """Return explicit unresolved approval slots; never infer owner consent."""
    pending = {
        "decision_status": "pending",
        "approver": None,
        "approval_date": None,
        "reference": None,
    }
    return {
        "demand": {**pending, "approved_configuration_sha256": None},
        "checkpoints": {**pending, "approved_assignments": {}},
        "seed_policy": {
            **pending,
            "sumo_seed": None,
            "ramp_flow_solver_seed": None,
            "sumo_seed_reset_each_hour": None,
            "ramp_flow_rng_independence_policy": None,
            "replication_policy": None,
        },
    }


def _validate_suite_id(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SuiteManifestError("suite_id must be a non-empty string.")
    if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in value):
        raise SuiteManifestError("suite_id may contain only letters, digits, underscore, and hyphen.")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value) or value in _PLACEHOLDER_HASHES:
        raise SuiteManifestError(f"{label} must be an explicit lowercase SHA-256 digest.")
    return value


def _validate_approval_record(record: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(record, Mapping):
        raise SuiteManifestError(f"{label} approval record is missing.")
    if record.get("decision_status") != "approved":
        raise SuiteManifestError(f"{label} decision is pending or not approved.")
    for key in ("approver", "reference"):
        value = record.get(key)
        if not isinstance(value, str) or not value.strip():
            raise SuiteManifestError(f"{label} approval requires {key}.")
    approval_date = record.get("approval_date")
    if not isinstance(approval_date, str):
        raise SuiteManifestError(f"{label} approval requires an ISO approval_date.")
    try:
        parsed_date = date.fromisoformat(approval_date)
    except ValueError as exc:
        raise SuiteManifestError(
            f"{label} approval_date must use canonical YYYY-MM-DD format."
        ) from exc
    if parsed_date.isoformat() != approval_date:
        raise SuiteManifestError(f"{label} approval_date must use canonical YYYY-MM-DD format.")
    return record


def _validate_approval_metadata(plan: EvaluationSuitePlan, demand: Mapping[str, Any] | None) -> None:
    approvals = plan.approval_metadata
    if not isinstance(approvals, Mapping):
        raise SuiteManifestError("Explicit approval_metadata is required for operational preflight.")

    demand_approval = _validate_approval_record(approvals.get("demand"), "Demand/route")
    demand_hash = None if demand is None else demand.get("sha256")
    approved_demand_hash = _validate_hash(
        demand_approval.get("approved_configuration_sha256"),
        "approved demand/route configuration SHA-256",
    )
    if approved_demand_hash != demand_hash:
        raise SuiteManifestError("Approved demand/route hash does not match the selected demand file.")

    checkpoint_approval = _validate_approval_record(approvals.get("checkpoints"), "DQN checkpoint")
    assignments = checkpoint_approval.get("approved_assignments")
    if not isinstance(assignments, Mapping) or set(assignments) != set(DQN_STRATEGY_IDS):
        raise SuiteManifestError("Approved checkpoint assignments must cover exactly the four DQN strategies.")
    by_id = {entry.strategy_id: entry for entry in plan.strategies}
    project_root = Path(plan.project_root).expanduser().resolve()
    for strategy_id in DQN_STRATEGY_IDS:
        assignment = assignments.get(strategy_id)
        if not isinstance(assignment, Mapping):
            raise SuiteManifestError(f"Approved checkpoint assignment is missing for {strategy_id!r}.")
        entry = by_id[strategy_id]
        raw_path = assignment.get("checkpoint_path")
        if not isinstance(raw_path, (str, Path)) or not str(raw_path).strip():
            raise SuiteManifestError(f"Approved checkpoint path is missing for {strategy_id!r}.")
        approved_path = Path(raw_path).expanduser()
        if not approved_path.is_absolute():
            approved_path = project_root / approved_path
        selected_path = None if entry.checkpoint_path is None else Path(entry.checkpoint_path).expanduser()
        if selected_path is not None and not selected_path.is_absolute():
            selected_path = project_root / selected_path
        if selected_path is None or approved_path.resolve() != selected_path.resolve():
            raise SuiteManifestError(f"Approved checkpoint path differs from the selected path for {strategy_id!r}.")
        approved_hash = _validate_hash(assignment.get("checkpoint_sha256"), f"{strategy_id} approved checkpoint SHA-256")
        if approved_hash != entry.checkpoint_sha256:
            raise SuiteManifestError(f"Approved checkpoint hash differs from the selected hash for {strategy_id!r}.")
        approved_seed = assignment.get("checkpoint_seed")
        if isinstance(approved_seed, bool) or not isinstance(approved_seed, int) or approved_seed < 0:
            raise SuiteManifestError(f"Approved checkpoint seed is missing or invalid for {strategy_id!r}.")
        if entry.checkpoint_seed != approved_seed:
            raise SuiteManifestError(f"Approved checkpoint seed differs from the selected seed for {strategy_id!r}.")

    seed_approval = _validate_approval_record(approvals.get("seed_policy"), "Evaluation seed policy")
    config_seed = plan.simulation_config.get("random_seed")
    if isinstance(config_seed, bool) or not isinstance(config_seed, int) or config_seed < 0:
        raise SuiteManifestError("simulation_config.random_seed must be a nonnegative integer SUMO seed.")
    approved_sumo_seed = seed_approval.get("sumo_seed")
    if isinstance(approved_sumo_seed, bool) or not isinstance(approved_sumo_seed, int) or approved_sumo_seed < 0:
        raise SuiteManifestError("Approved SUMO seed must be a nonnegative integer.")
    approved_solver_seed = seed_approval.get("ramp_flow_solver_seed")
    if isinstance(approved_solver_seed, bool) or not isinstance(approved_solver_seed, int) or approved_solver_seed < 0:
        raise SuiteManifestError("Approved ramp-flow solver seed must be a nonnegative integer.")
    if (
        isinstance(plan.ramp_flow_solver_seed, bool)
        or not isinstance(plan.ramp_flow_solver_seed, int)
        or plan.ramp_flow_solver_seed < 0
    ):
        raise SuiteManifestError("ramp_flow_solver_seed must be a nonnegative integer.")
    if seed_approval.get("sumo_seed") != config_seed:
        raise SuiteManifestError("Approved SUMO seed does not match simulation_config.random_seed.")
    if seed_approval.get("ramp_flow_solver_seed") != plan.ramp_flow_solver_seed:
        raise SuiteManifestError("Approved solver seed does not match ramp_flow_solver_seed.")
    if plan.ramp_flow_solver_seed is None:
        raise SuiteManifestError("ramp_flow_solver_seed is required for operational preflight.")
    reset_each_hour = seed_approval.get("sumo_seed_reset_each_hour")
    if not isinstance(reset_each_hour, bool) or reset_each_hour != plan.sumo_seed_reset_each_hour:
        raise SuiteManifestError("Approved hourly SUMO seed-reset policy is missing or inconsistent.")
    if reset_each_hour is not True:
        raise SuiteManifestError("Only the implemented same-seed reset at each hourly session is supported.")
    rng_policy = seed_approval.get("ramp_flow_rng_independence_policy")
    if rng_policy != RAMP_FLOW_RNG_POLICY or plan.ramp_flow_rng_independence_policy != RAMP_FLOW_RNG_POLICY:
        raise SuiteManifestError("Approved ramp-flow RNG policy is missing or unsupported.")
    replication = seed_approval.get("replication_policy")
    if not isinstance(replication, Mapping) or replication != plan.replication_policy:
        raise SuiteManifestError("Approved replication policy is missing or inconsistent.")
    replication_count = replication.get("replication_count")
    if isinstance(replication_count, bool) or not isinstance(replication_count, int) or replication_count != 1:
        raise SuiteManifestError("Replication count must be an integer equal to one.")
    plan_replication_count = (
        plan.replication_policy.get("replication_count")
        if isinstance(plan.replication_policy, Mapping)
        else None
    )
    if (
        isinstance(plan_replication_count, bool)
        or not isinstance(plan_replication_count, int)
        or plan_replication_count != replication_count
    ):
        raise SuiteManifestError("Plan replication_count must be an integer.")
    if replication.get("mode") != "single_paired_seed":
        raise SuiteManifestError("This suite implementation supports one paired-seed replication per suite.")


def _json_copy(value: Any, label: str) -> Any:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise SuiteManifestError(f"{label} must be finite JSON-compatible data: {exc}") from exc


def _strategy_records(
    strategies: Sequence[SuiteStrategyPlan],
    suite_root: Path,
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    if isinstance(strategies, (str, bytes)) or not isinstance(strategies, Sequence):
        raise SuiteManifestError("strategies must be an ordered sequence of eight strategy plans.")
    ids = [item.strategy_id for item in strategies if isinstance(item, SuiteStrategyPlan)]
    if len(ids) != len(strategies):
        raise SuiteManifestError("Every strategy entry must be a SuiteStrategyPlan.")
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    missing = sorted(set(EXPECTED_STRATEGY_IDS) - set(ids))
    unexpected = sorted(set(ids) - set(EXPECTED_STRATEGY_IDS))
    if duplicates or missing or unexpected or len(ids) != len(EXPECTED_STRATEGY_IDS):
        raise SuiteManifestError(
            "Suite strategy IDs must contain exactly the eight expected IDs once; "
            f"missing={missing}, duplicates={duplicates}, unexpected={unexpected}."
        )
    if tuple(ids) != EXPECTED_STRATEGY_IDS:
        raise SuiteManifestError(
            "Strategy entries must use the canonical eight-controller order: "
            + ", ".join(EXPECTED_STRATEGY_IDS)
        )

    run_ids: set[str] = set()
    roots: set[Path] = set()
    records = []
    for item in strategies:
        if not isinstance(item.run_id, str) or not item.run_id.strip() or any(
            ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in item.run_id
        ):
            raise SuiteManifestError(f"Invalid run_id for strategy {item.strategy_id!r}.")
        if item.run_id in run_ids:
            raise SuiteManifestError(f"Duplicate strategy run_id {item.run_id!r}.")
        run_ids.add(item.run_id)
        output_root = Path(item.output_root).expanduser().resolve()
        try:
            output_root.relative_to(suite_root)
        except ValueError as exc:
            raise SuiteManifestError(
                f"Strategy output root must be inside the new suite root: {output_root}"
            ) from exc
        if output_root == suite_root or output_root in roots:
            raise SuiteManifestError(f"Strategy output root is not unique: {output_root}")
        roots.add(output_root)
        expected_root = Path(item.output_root).expanduser().resolve()
        checkpoint_path = None
        if item.checkpoint_path is not None:
            checkpoint_path = Path(item.checkpoint_path).expanduser()
            if not checkpoint_path.is_absolute() and project_root is not None:
                checkpoint_path = project_root / checkpoint_path
            checkpoint_path = checkpoint_path.resolve()
        if item.strategy_id in FIXED_SPEEDS_KMH:
            expected_speed = FIXED_SPEEDS_KMH[item.strategy_id]
            if item.fixed_speed_kmh != expected_speed:
                raise SuiteManifestError(
                    f"{item.strategy_id} must declare fixed_speed_kmh={expected_speed}."
                )
            if (item.checkpoint_path is not None or item.checkpoint_sha256 is not None
                    or item.checkpoint_seed is not None):
                raise SuiteManifestError(
                    f"Fixed-VSL strategy {item.strategy_id!r} must not have a checkpoint."
                )
        else:
            if item.fixed_speed_kmh is not None:
                raise SuiteManifestError(
                    f"DQN strategy {item.strategy_id!r} cannot declare a fixed VSL speed."
                )
        records.append(
            {
                "strategy_id": item.strategy_id,
                "controller_type": "fixed_vsl" if item.strategy_id in FIXED_SPEEDS_KMH else "dqn",
                "family_id": "fixed_vsl" if item.strategy_id in FIXED_SPEEDS_KMH else item.strategy_id,
                "run_id": item.run_id,
                "output_root": str(expected_root),
                "fixed_speed_kmh": item.fixed_speed_kmh,
                "checkpoint_path": None if checkpoint_path is None else str(checkpoint_path),
                "checkpoint_sha256": item.checkpoint_sha256,
                "checkpoint_seed": item.checkpoint_seed,
                "preflight_status": "pending",
                "handoff_status": "not_started",
                "policy_status": "not_applicable" if item.strategy_id in FIXED_SPEEDS_KMH else "not_started",
                "execution_status": "not_started",
                "error": None,
            }
        )
    return records


def _validate_demand_selection(
    selection: Mapping[str, Any] | None,
    *,
    flow_file_override: str | Path | None,
    sumocfg_path: Path,
    project_root: Path | None = None,
) -> tuple[dict[str, Any], Path]:
    if not isinstance(selection, Mapping):
        raise SuiteManifestError("Demand-flow selection must be explicit for the suite.")
    mode = selection.get("mode")
    if mode not in {"original", "override"}:
        raise SuiteManifestError("Demand-flow mode must be explicitly 'original' or 'override'.")
    raw_path = selection.get("path")
    if not isinstance(raw_path, (str, Path)) or not str(raw_path).strip():
        raise SuiteManifestError("Demand-flow selection requires an explicit file path.")
    path = Path(raw_path).expanduser()
    base = project_root or sumocfg_path.parent
    if not path.is_absolute():
        path = base / path
    path = path.resolve()
    if not path.is_file():
        raise SuiteManifestError(f"Selected demand-flow input is not a regular file: {path}")
    expected_hash = _validate_hash(selection.get("sha256"), "demand-flow sha256")
    actual_hash = _sha256(path)
    if actual_hash != expected_hash:
        raise SuiteManifestError(
            f"Demand-flow hash mismatch for {path}: expected {expected_hash}, found {actual_hash}."
        )
    if mode == "original":
        if flow_file_override is not None:
            raise SuiteManifestError("Original demand selection requires flow_file_override=None.")
        configured = _configured_flow_references(sumocfg_path)
        matches = [candidate for candidate in configured if candidate == path]
        if len(matches) != 1:
            raise SuiteManifestError(
                "Selected original demand must match exactly one route/additional flow input "
                f"in the SUMO configuration; found {len(matches)} matches."
            )
    else:
        if flow_file_override is None:
            raise SuiteManifestError("Override demand selection requires the exact flow_file_override.")
        override = Path(flow_file_override).expanduser()
        if not override.is_absolute():
            override = base / override
        override = override.resolve()
        if override != path:
            raise SuiteManifestError("Demand selection path differs from flow_file_override.")
        _validate_original_flow_entry(sumocfg_path)
        validate_sumo_flow_file(path)
    return ({"mode": mode, "path": str(path), "sha256": actual_hash}, path)


def _configured_flow_references(sumocfg_path: Path) -> list[Path]:
    """Resolve explicit route/additional SUMO entries without guessing filenames."""
    try:
        root = ET.parse(sumocfg_path).getroot()
    except (OSError, ET.ParseError, UnicodeError) as exc:
        raise SuiteManifestError(f"Could not parse SUMO configuration {sumocfg_path}: {exc}") from exc
    input_node = root.find("./input")
    if input_node is None:
        raise SuiteManifestError(f"SUMO configuration has no input section: {sumocfg_path}")
    resolved: list[Path] = []
    for tag in ("route-files", "additional-files"):
        node = input_node.find(f"./{tag}")
        if node is None or not node.get("value"):
            continue
        for raw in node.get("value", "").split(","):
            raw = raw.strip()
            if not raw:
                continue
            path = Path(raw).expanduser()
            if not path.is_absolute():
                path = sumocfg_path.parent / path
            resolved.append(path.resolve())
    return resolved


def _sumocfg_input_provenance(sumocfg_path: Path) -> list[dict[str, str]]:
    """Hash the configuration and every direct file input used by SUMO."""
    # Keep backend validation authoritative for its required net/additional inputs.
    protected = set(_resolve_sumocfg_inputs(sumocfg_path))
    try:
        root = ET.parse(sumocfg_path).getroot()
    except (OSError, ET.ParseError, UnicodeError) as exc:
        raise SuiteManifestError(f"Could not parse SUMO configuration {sumocfg_path}: {exc}") from exc
    input_node = root.find("./input")
    if input_node is not None:
        for node in list(input_node):
            tag = node.tag
            if not (tag.endswith("-file") or tag.endswith("-files")) or not node.get("value"):
                continue
            for raw in node.get("value", "").split(","):
                raw = raw.strip()
                if not raw:
                    continue
                path = Path(raw).expanduser()
                if not path.is_absolute():
                    path = sumocfg_path.parent / path
                resolved = path.resolve()
                if not resolved.is_file():
                    raise FileNotFoundError(f"SUMO input file does not exist: {resolved}")
                protected.add(resolved)
    protected.add(sumocfg_path.resolve())
    return [
        {"path": str(path), "sha256": _sha256(path)}
        for path in sorted(protected, key=lambda item: str(item).casefold())
    ]


def _production_schedule(simulation_config: Mapping[str, Any], schedule: EvaluationSchedule | None) -> EvaluationSchedule:
    expected = EvaluationSchedule(
        hours=24,
        step_length_seconds=simulation_config.get("step_length"),
        decision_interval_seconds=simulation_config.get("decision_interval_seconds"),
    )
    selected = expected if schedule is None else schedule
    if not isinstance(selected, EvaluationSchedule) or selected != expected:
        raise SuiteManifestError("Suite schedule must equal the configured 24-hour production schedule.")
    if selected.is_bounded_integration_test or (
        selected.hours != 24
        or selected.demand_interval_count != 1440
        or selected.total_steps != 345600
        or selected.duration_seconds != 86400
    ):
        raise SuiteManifestError("Suite schedule must cover 24 hours, 1,440 intervals and 345,600 steps.")
    return selected


def _schedule_record(schedule: EvaluationSchedule) -> dict[str, Any]:
    return {
        "hours": schedule.hours,
        "step_length_seconds": schedule.step_length_seconds,
        "decision_interval_seconds": schedule.decision_interval_seconds,
        "demand_interval_count": schedule.demand_interval_count,
        "steps_per_interval": schedule.steps_per_interval,
        "total_steps": schedule.total_steps,
        "duration_seconds": schedule.duration_seconds,
    }


def _validate_output_layout(plan: EvaluationSuitePlan, suite_root: Path, strategy_records: Sequence[Mapping[str, Any]]) -> None:
    session_base = Path(plan.session_output_base).expanduser().resolve()
    try:
        session_base.relative_to(suite_root)
    except ValueError as exc:
        raise SuiteManifestError("session_output_base must be inside the new suite root.") from exc
    if session_base == suite_root:
        raise SuiteManifestError("session_output_base must be a separate child of suite_root.")
    if session_base.exists():
        raise FileExistsError(f"Session output base already exists: {session_base}")
    seen_roots: list[Path] = []
    run_ids: set[str] = set()
    for record in strategy_records:
        strategy_id = record["strategy_id"]
        run_id = record["run_id"]
        if run_id in run_ids:
            raise SuiteManifestError(f"Duplicate run_id: {run_id}")
        run_ids.add(run_id)
        expected = (session_base / _slug_with_digest(strategy_id) / run_id).resolve()
        output_root = Path(record["output_root"]).resolve()
        if output_root != expected:
            raise SuiteManifestError(
                f"Output root for {strategy_id!r} must match SumoSessionFactory layout: {expected}."
            )
        if output_root.exists():
            raise FileExistsError(f"Refusing to reuse strategy output root: {output_root}")
        for previous in seen_roots:
            if output_root == previous or output_root in previous.parents or previous in output_root.parents:
                raise SuiteManifestError("Strategy output roots overlap.")
        seen_roots.append(output_root)


def _manifest_from_plan(plan: EvaluationSuitePlan, suite_root: Path) -> dict[str, Any]:
    suite_id = _validate_suite_id(plan.suite_id)
    project_root = Path(plan.project_root).expanduser().resolve()
    payload_path = Path(plan.payload_path).expanduser().resolve()
    schedule = _production_schedule(plan.simulation_config, plan.schedule)
    records = _strategy_records(plan.strategies, suite_root, project_root)
    try:
        sumocfg_value = plan.network_config.get("sumocfg")
        if not isinstance(sumocfg_value, str) or not sumocfg_value.strip():
            raise SuiteManifestError("network_config.sumocfg must be explicit.")
        sumocfg_path = Path(sumocfg_value).expanduser()
        if not sumocfg_path.is_absolute():
            sumocfg_path = project_root / sumocfg_path
        sumocfg_path = sumocfg_path.resolve()
    except (TypeError, OSError) as exc:
        raise SuiteManifestError(f"Invalid SUMO configuration path: {exc}") from exc
    simulation_config = _json_copy(dict(plan.simulation_config), "simulation_config")
    dataset_config = _json_copy(dict(plan.dataset_config), "dataset_config")
    network_config = _json_copy(dict(plan.network_config), "network_config")
    traffic_group_config = _json_copy(dict(plan.traffic_group_config), "traffic_group_config")
    if plan.ramp_flow_solver_seed is not None and (
        isinstance(plan.ramp_flow_solver_seed, bool)
        or not isinstance(plan.ramp_flow_solver_seed, int)
        or not 0 <= plan.ramp_flow_solver_seed <= 0xFFFFFFFF
    ):
        raise SuiteManifestError("ramp_flow_solver_seed must be an integer from 0 to 2^32-1 when selected.")
    demand_record = None
    if isinstance(plan.demand_flow_selection, Mapping):
        demand_record = _json_copy(dict(plan.demand_flow_selection), "demand_flow_selection")
        raw_demand_path = demand_record.get("path")
        if isinstance(raw_demand_path, str) and raw_demand_path.strip():
            resolved_demand_path = Path(raw_demand_path).expanduser()
            if not resolved_demand_path.is_absolute():
                resolved_demand_path = project_root / resolved_demand_path
            demand_record["path"] = str(resolved_demand_path.resolve())
    flow_override = None
    if plan.flow_file_override is not None:
        flow_override = Path(plan.flow_file_override).expanduser()
        if not flow_override.is_absolute():
            flow_override = project_root / flow_override
        flow_override = flow_override.resolve()
    manifest = {
        "schema_version": SUITE_SCHEMA_VERSION,
        "operational_metadata_version": 2,
        "suite_id": suite_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "suite_status": "pending",
        "suite_complete": False,
        "policy_verification_status": "not_started",
        "policy_verification_error": None,
        "preparation_error": None,
        "suite_root": str(suite_root),
        "project_root": str(project_root),
        "payload": {
            "path": str(payload_path),
            "sha256": None,
            "dataset_id": None,
            "dataset_config_sha256": None,
            "simulation_config_sha256": None,
            "reporting_labels_path": None if plan.reporting_labels_path is None else str(Path(plan.reporting_labels_path).expanduser().resolve()),
        },
        "dataset_config": dataset_config,
        "network_config": network_config,
        "traffic_group_config": traffic_group_config,
        "simulation_config": simulation_config,
        "sumocfg_path": str(sumocfg_path),
        "simulation_input_provenance": [],
        "demand_flow_selection": demand_record,
        "flow_file_override": None if flow_override is None else str(flow_override),
        "sumo_seed": simulation_config.get("random_seed"),
        "ramp_flow_solver_seed": plan.ramp_flow_solver_seed,
        "seed_policy": {
            "sumo_seed_reset_each_hour": plan.sumo_seed_reset_each_hour,
            "ramp_flow_rng_independence_policy": plan.ramp_flow_rng_independence_policy,
            "replication_policy": None if plan.replication_policy is None else _json_copy(dict(plan.replication_policy), "replication_policy"),
        },
        "approval_metadata": _json_copy(
            _pending_approvals() if plan.approval_metadata is None else dict(plan.approval_metadata),
            "approval_metadata",
        ),
        "runtime_provenance": {
            "capture_status": "pending_runtime",
            "python_version": None,
            "sumo_version": None,
            "traci_version": None,
            "framework_version": None,
            "source_revision": None,
            "note": "Actual runtime values are captured in strategy summaries when available.",
        },
        "schedule": _schedule_record(schedule),
        "vsl_control_edge": (simulation_config.get("vsl") or {}).get("control_edge") if isinstance(simulation_config.get("vsl"), Mapping) else None,
        "session_output_base": str(Path(plan.session_output_base).expanduser().resolve()),
        "expected_strategy_ids": list(EXPECTED_STRATEGY_IDS),
        "strategies": records,
        "preflight_errors": [],
    }
    # When rebasing a preflighted approval-input manifest, retain its
    # independently verified provenance as an expectation for the next
    # preflight. Unenriched, directly constructed plans keep the historical
    # initial-manifest shape and receive these fields during preflight.
    if plan.expected_payload_sha256 is not None:
        manifest["payload"]["sha256"] = _validate_hash(
            plan.expected_payload_sha256, "expected prepared payload SHA-256"
        )
    if plan.expected_configuration_hashes is not None:
        manifest["configuration_hashes"] = _json_copy(
            dict(plan.expected_configuration_hashes), "expected configuration hashes"
        )
    if plan.expected_dataset_source_identity is not None:
        manifest["dataset_source_identity"] = _json_copy(
            dict(plan.expected_dataset_source_identity), "expected dataset source identity"
        )
    if plan.expected_effective_dataset_config is not None:
        manifest["effective_dataset_config"] = _json_copy(
            dict(plan.expected_effective_dataset_config), "expected effective dataset config"
        )
    return manifest


class SuiteManifestStore:
    """Exclusive suite-root creation and atomic, no-overwrite manifest updates."""

    MANIFEST_NAME = "suite_manifest.json"

    def __init__(self, suite_root: Path, manifest: dict[str, Any]):
        self.suite_root = suite_root
        self.manifest_path = suite_root / self.MANIFEST_NAME
        self.manifest = manifest

    @classmethod
    def create(cls, plan: EvaluationSuitePlan) -> "SuiteManifestStore":
        suite_root = Path(plan.suite_root).expanduser().resolve()
        if suite_root.exists():
            raise FileExistsError(f"Refusing to reuse existing suite root: {suite_root}")
        manifest = _manifest_from_plan(plan, suite_root)
        # mkdir is exclusive; parent must already exist, so the suite cannot
        # accidentally create a different or guessed parent hierarchy.
        suite_root.mkdir(parents=False, exist_ok=False)
        store = cls(suite_root, manifest)
        encoded = store._encode(manifest)
        with store.manifest_path.open("xb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        return store

    @staticmethod
    def _encode(manifest: Mapping[str, Any]) -> bytes:
        try:
            return (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise SuiteManifestError(f"Manifest is not valid JSON: {exc}") from exc

    def _persist(self) -> None:
        temp_path = self.suite_root / f".suite_manifest.{uuid.uuid4().hex}.tmp"
        try:
            with temp_path.open("xb") as handle:
                handle.write(self._encode(self.manifest))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.manifest_path)
        finally:
            if temp_path.exists():
                temp_path.unlink()

    def _record_preflight(
        self, errors: Sequence[Mapping[str, Any]], *, seal: object
    ) -> None:
        if seal is not _PREFLIGHT_SEAL:
            raise SuiteManifestError("Only the suite preflight validator may set preflight status.")
        if self.manifest.get("suite_status") != "pending":
            raise SuiteManifestError("Preflight may only be recorded for a pending suite.")
        normalized = [dict(item) for item in errors]
        self.manifest["preflight_errors"] = normalized
        self.manifest["suite_complete"] = False
        if normalized:
            self.manifest["suite_status"] = "blocked"
            for strategy in self.manifest["strategies"]:
                matching = [item for item in normalized if item.get("strategy_id") in (None, strategy["strategy_id"])]
                strategy["preflight_status"] = "failed" if any(item.get("strategy_id") == strategy["strategy_id"] for item in matching) else "blocked"
                strategy["execution_status"] = "not_started"
                strategy["error"] = matching or None
        else:
            self.manifest["suite_status"] = "preflight_passed"
            for strategy in self.manifest["strategies"]:
                strategy["preflight_status"] = "preflight_passed"
                strategy["execution_status"] = "not_started"
                strategy["error"] = None
        self._persist()

    def require_execution_ready(self) -> None:
        if self.manifest.get("suite_status") not in {"preflight_passed", "running"} or any(
            item.get("preflight_status") != "preflight_passed"
            for item in self.manifest.get("strategies", [])
        ):
            raise SuiteManifestError("Suite is not preflight-passed; execution must remain blocked.")
        if any(item.get("handoff_status") != "completed" for item in self.manifest["strategies"]):
            raise SuiteManifestError("All eight prepared handoffs must complete before execution.")
        if self.manifest.get("policy_verification_status") != "completed":
            raise SuiteManifestError("All DQN policies must be explicitly verified before execution.")

    def mark_handoff_prepared(self, strategy_id: str) -> None:
        if self.manifest.get("suite_status") != "preflight_passed":
            raise SuiteManifestError("Prepared handoffs require a passed suite preflight.")
        strategy = self._strategy(strategy_id)
        if strategy.get("preflight_status") != "preflight_passed" or strategy.get("handoff_status") != "not_started":
            raise SuiteManifestError(f"Strategy {strategy_id!r} cannot complete a prepared handoff from its current state.")
        strategy["handoff_status"] = "completed"
        self._persist()

    def mark_handoff_failed(self, strategy_id: str, error: BaseException | str) -> None:
        strategy = self._strategy(strategy_id)
        if self.manifest.get("suite_status") != "preflight_passed" or strategy.get("handoff_status") != "not_started":
            raise SuiteManifestError(f"Strategy {strategy_id!r} cannot record a handoff failure from its current state.")
        detail = {"type": type(error).__name__, "message": str(error)} if isinstance(error, BaseException) else {"type": "PreparedHandoffError", "message": str(error)}
        strategy["handoff_status"] = "failed"
        strategy["error"] = detail
        self.manifest["preparation_error"] = {"strategy_id": strategy_id, **detail}
        self.manifest["suite_status"] = "blocked"
        self.manifest["suite_complete"] = False
        self._persist()

    def start_policy_verification(self) -> None:
        if self.manifest.get("suite_status") != "preflight_passed":
            raise SuiteManifestError("Policy verification requires a preflight-passed suite.")
        if any(item.get("handoff_status") != "completed" for item in self.manifest["strategies"]):
            raise SuiteManifestError("Policy verification requires all eight prepared handoffs.")
        if self.manifest.get("policy_verification_status") != "not_started":
            raise SuiteManifestError("Policy verification may be performed only once per suite.")
        self.manifest["policy_verification_status"] = "running"
        for item in self.manifest["strategies"]:
            if item["strategy_id"] in DQN_STRATEGY_IDS:
                item["policy_status"] = "running"
        self._persist()

    def finish_policy_verification(self) -> None:
        if self.manifest.get("policy_verification_status") != "running":
            raise SuiteManifestError("Policy verification is not running.")
        self.manifest["policy_verification_status"] = "completed"
        self.manifest["policy_verification_error"] = None
        for item in self.manifest["strategies"]:
            if item["strategy_id"] in DQN_STRATEGY_IDS:
                item["policy_status"] = "completed"
        self._persist()

    def fail_policy_verification(self, strategy_id: str, error: BaseException | str) -> None:
        if self.manifest.get("policy_verification_status") != "running":
            raise SuiteManifestError("Policy verification is not running.")
        if strategy_id not in DQN_STRATEGY_IDS:
            raise SuiteManifestError("Policy failure must identify one of the four DQN strategies.")
        detail = {"type": type(error).__name__, "message": str(error)} if isinstance(error, BaseException) else {"type": "PolicyVerificationError", "message": str(error)}
        self.manifest["policy_verification_status"] = "failed"
        self.manifest["policy_verification_error"] = {"strategy_id": strategy_id, **detail}
        self.manifest["suite_status"] = "blocked"
        self.manifest["suite_complete"] = False
        for item in self.manifest["strategies"]:
            if item["strategy_id"] == strategy_id:
                item["policy_status"] = "failed"
            elif item["strategy_id"] in DQN_STRATEGY_IDS and item["policy_status"] == "running":
                item["policy_status"] = "blocked"
        self._persist()

    def mark_strategy_running(self, strategy_id: str) -> None:
        self.require_execution_ready()
        strategy = self._strategy(strategy_id)
        if strategy["execution_status"] != "not_started":
            raise SuiteManifestError(f"Strategy {strategy_id!r} cannot start from {strategy['execution_status']!r}.")
        strategy["execution_status"] = "running"
        strategy["error"] = None
        self.manifest["suite_status"] = "running"
        self._persist()

    def mark_strategy_failed(self, strategy_id: str, error: BaseException | str) -> None:
        strategy = self._strategy(strategy_id)
        if strategy["execution_status"] != "running":
            raise SuiteManifestError(f"Strategy {strategy_id!r} is not running.")
        strategy["execution_status"] = "failed"
        strategy["error"] = {"type": type(error).__name__, "message": str(error)} if isinstance(error, BaseException) else {"type": "ExecutionError", "message": str(error)}
        self.manifest["suite_status"] = "failed"
        self.manifest["suite_complete"] = False
        self._persist()

    def mark_strategy_completed(self, strategy_id: str, summary: Mapping[str, Any]) -> None:
        strategy = self._strategy(strategy_id)
        if strategy["execution_status"] != "running":
            raise SuiteManifestError(f"Strategy {strategy_id!r} is not running.")
        expected = self.manifest["schedule"]
        required = {
            "status": "completed",
            "completed_hour_count": 24,
            "completed_interval_count": expected["demand_interval_count"],
            "metric_interval_count": expected["demand_interval_count"],
            "completed_simulation_steps": expected["total_steps"],
            "completed_demand_duration_seconds": expected["duration_seconds"],
            "decision_count": expected["demand_interval_count"],
        }
        mismatches = [f"{key} expected {value!r}, found {summary.get(key)!r}" for key, value in required.items() if summary.get(key) != value]
        if mismatches:
            raise SuiteManifestError("Strategy result is incomplete: " + "; ".join(mismatches))
        strategy["execution_status"] = "completed"
        strategy["result_summary"] = _json_copy(dict(summary), "strategy summary")
        self._persist()

    def mark_suite_completed(self) -> None:
        statuses = {item["strategy_id"]: item["execution_status"] for item in self.manifest["strategies"]}
        if (
            tuple(statuses) != EXPECTED_STRATEGY_IDS
            or any(status != "completed" for status in statuses.values())
            or self.manifest.get("policy_verification_status") != "completed"
            or any(item.get("handoff_status") != "completed" for item in self.manifest["strategies"])
        ):
            raise SuiteManifestError("An incomplete or failed suite cannot be marked completed.")
        self.manifest["suite_status"] = "completed"
        self.manifest["suite_complete"] = True
        self._persist()

    def _strategy(self, strategy_id: str) -> dict[str, Any]:
        for item in self.manifest["strategies"]:
            if item["strategy_id"] == strategy_id:
                return item
        raise SuiteManifestError(f"Unknown suite strategy {strategy_id!r}.")


def preflight_suite(plan: EvaluationSuitePlan, store: SuiteManifestStore) -> Mapping[str, Any]:
    """Validate all shared inputs, selections, and outputs without executing.

    Payload provenance/config hashes and compatibility are checked by the
    existing project validators. Checkpoint files are only stat'ed/hashed and
    their family registry contracts validated; no checkpoint loader is called.
    """
    errors: list[dict[str, Any]] = []
    manifest = store.manifest
    project_root = Path(plan.project_root).expanduser().resolve()
    if Path(plan.suite_root).expanduser().resolve() != store.suite_root:
        raise SuiteManifestError("Preflight plan suite_root differs from the created manifest root.")
    if plan.suite_id != manifest.get("suite_id"):
        raise SuiteManifestError("Preflight plan suite_id differs from the created manifest.")
    if [item.strategy_id for item in plan.strategies] != [item["strategy_id"] for item in manifest["strategies"]]:
        raise SuiteManifestError("Strategy set changed after suite manifest creation.")
    if [item.run_id for item in plan.strategies] != [item["run_id"] for item in manifest["strategies"]]:
        raise SuiteManifestError("Strategy run IDs changed after suite manifest creation.")
    computed_configuration_hashes: dict[str, str] | None = None
    try:
        payload_path = Path(plan.payload_path).expanduser().resolve()
        if not payload_path.is_file():
            raise FileNotFoundError(f"Prepared payload is not a regular file: {payload_path}")
        declared_payload_hash = manifest["payload"].get("sha256")
        actual_payload_hash = _sha256(payload_path)
        if declared_payload_hash is not None and declared_payload_hash != actual_payload_hash:
            raise SuiteManifestError("Prepared payload hash differs from manifest selection.")
        resolved_labels = plan.reporting_labels_path
        path, records, labels, metadata, effective_dataset, identity = _validate_payload_provenance(
            payload_path,
            plan.dataset_config,
            plan.simulation_config,
            project_root,
        )
        if resolved_labels is not None:
            expected_labels_path = Path(resolved_labels).expanduser().resolve()
            configured_labels = effective_dataset.get("reporting_labels_file_path")
            if configured_labels is None or Path(configured_labels).resolve() != expected_labels_path:
                raise SuiteManifestError("Reporting-label source does not match effective dataset configuration.")
        if plan.expected_dataset_source_identity is not None and dict(plan.expected_dataset_source_identity) != dict(identity):
            raise SuiteManifestError("Dataset source identity differs from the approved preflight provenance.")
        if plan.expected_effective_dataset_config is not None and dict(plan.expected_effective_dataset_config) != dict(effective_dataset):
            raise SuiteManifestError("Effective dataset configuration differs from the approved preflight provenance.")
        computed_configuration_hashes = {
            "dataset_config_sha256": _canonical_config_hash(effective_dataset, "dataset_config"),
            "simulation_config_sha256": _canonical_config_hash(dict(plan.simulation_config), "simulation_config"),
        }
        if plan.expected_configuration_hashes is not None and dict(plan.expected_configuration_hashes) != computed_configuration_hashes:
            raise SuiteManifestError("Configuration hashes differ from the approved preflight provenance.")
        validation = DatasetCompatibilityValidator(
            dataset_config=effective_dataset,
            network_config=plan.network_config,
            traffic_group_config=plan.traffic_group_config,
            simulation_config=plan.simulation_config,
            project_dir=project_root,
        ).validate(records, labels)
        if not validation.get("can_proceed"):
            raise SuiteManifestError("Prepared payload compatibility failed: " + "; ".join(validation.get("errors", [])))
        manifest["payload"].update(
            {
                "path": str(path),
                "sha256": actual_payload_hash,
                "dataset_id": metadata["dataset_id"],
                "dataset_config_sha256": _canonical_config_hash(effective_dataset, "dataset_config"),
                "simulation_config_sha256": _canonical_config_hash(dict(plan.simulation_config), "simulation_config"),
                "reporting_labels_path": None if plan.reporting_labels_path is None else str(Path(plan.reporting_labels_path).expanduser().resolve()),
            }
        )
        manifest["dataset_source_identity"] = _json_copy(identity, "dataset source identity")
        manifest["effective_dataset_config"] = _json_copy(effective_dataset, "effective_dataset_config")
    except Exception as exc:
        errors.append({"scope": "payload", "message": f"Payload provenance/compatibility failed: {exc}"})

    try:
        _validate_geneva_configuration(plan.network_config, plan.simulation_config)
        schedule = _production_schedule(plan.simulation_config, plan.schedule)
        manifest["schedule"] = _schedule_record(schedule)
        if isinstance(plan.simulation_config.get("random_seed"), bool) or not isinstance(plan.simulation_config.get("random_seed"), int):
            raise SuiteManifestError("simulation_config.random_seed must be an integer SUMO seed.")
        manifest["sumo_seed"] = plan.simulation_config["random_seed"]
        manifest["seed_policy"] = {
            "sumo_seed_reset_each_hour": plan.sumo_seed_reset_each_hour,
            "ramp_flow_rng_independence_policy": plan.ramp_flow_rng_independence_policy,
            "replication_policy": None if plan.replication_policy is None else _json_copy(dict(plan.replication_policy), "replication_policy"),
        }
        vsl = plan.simulation_config.get("vsl")
        if not isinstance(vsl, Mapping) or vsl.get("control_edge") != "N_ES149":
            raise SuiteManifestError("VSL control edge must remain N_ES149.")
    except Exception as exc:
        errors.append({"scope": "configuration", "message": f"Production configuration/schedule failed: {exc}"})

    try:
        sumocfg_path = Path(manifest["sumocfg_path"]).resolve()
        selection, selected_flow = _validate_demand_selection(
            plan.demand_flow_selection,
            flow_file_override=plan.flow_file_override,
            sumocfg_path=sumocfg_path,
            project_root=project_root,
        )
        manifest["demand_flow_selection"] = selection
        input_provenance = _sumocfg_input_provenance(sumocfg_path)
        known_paths = {item["path"] for item in input_provenance}
        if selected_flow.is_file() and str(selected_flow) not in known_paths:
            input_provenance.append({"path": str(selected_flow), "sha256": _sha256(selected_flow)})
            input_provenance.sort(key=lambda item: item["path"].casefold())
        manifest["simulation_input_provenance"] = input_provenance
        manifest["flow_file_override"] = None if plan.flow_file_override is None else str(
            (project_root / Path(plan.flow_file_override).expanduser()).resolve()
            if not Path(plan.flow_file_override).expanduser().is_absolute()
            else Path(plan.flow_file_override).expanduser().resolve()
        )
    except Exception as exc:
        errors.append({"scope": "demand", "message": f"Demand-flow selection failed: {exc}"})

    try:
        _validate_approval_metadata(plan, manifest.get("demand_flow_selection"))
        manifest["approval_metadata"] = _json_copy(dict(plan.approval_metadata), "approval_metadata")
    except Exception as exc:
        errors.append({"scope": "approval", "message": f"Required approval metadata failed: {exc}"})

    try:
        _validate_output_layout(plan, Path(plan.suite_root).expanduser().resolve(), manifest["strategies"])
    except Exception as exc:
        errors.append({"scope": "output", "message": f"Output isolation failed: {exc}"})

    registry_path = plan.controller_registry_path or (project_root / "evaluation_controller_registry.json")
    seen_checkpoint_paths: dict[Path, str] = {}
    seen_checkpoint_hashes: dict[str, str] = {}
    for entry in plan.strategies:
        if entry.strategy_id not in DQN_STRATEGY_IDS:
            continue
        try:
            if entry.checkpoint_path is None:
                raise SuiteManifestError("DQN checkpoint path is missing; no automatic selection is allowed.")
            if entry.checkpoint_sha256 is None:
                raise SuiteManifestError("DQN checkpoint SHA-256 is missing; no automatic selection is allowed.")
            if isinstance(entry.checkpoint_seed, bool) or not isinstance(entry.checkpoint_seed, int) or entry.checkpoint_seed < 0:
                raise SuiteManifestError("DQN checkpoint seed metadata is missing or invalid.")
            adapter = ADAPTER_TYPES[entry.strategy_id]()
            spec = _selected_dqn_spec(
                strategy_id=entry.strategy_id,
                controller=adapter,
                controller_registry_path=registry_path,
                checkpoint_path=entry.checkpoint_path,
                expected_checkpoint_sha256=entry.checkpoint_sha256,
                project_root=project_root,
            )
            resolved_checkpoint = Path(spec["checkpoint_path"]).expanduser().resolve()
            digest = spec["checkpoint_sha256"]
            if resolved_checkpoint in seen_checkpoint_paths:
                raise SuiteManifestError(
                    f"Checkpoint path is ambiguously assigned to both {seen_checkpoint_paths[resolved_checkpoint]!r} "
                    f"and {entry.strategy_id!r}."
                )
            if digest in seen_checkpoint_hashes:
                raise SuiteManifestError(
                    f"Identical checkpoint content is ambiguously assigned to both {seen_checkpoint_hashes[digest]!r} "
                    f"and {entry.strategy_id!r}."
                )
            seen_checkpoint_paths[resolved_checkpoint] = entry.strategy_id
            seen_checkpoint_hashes[digest] = entry.strategy_id
            record = next(item for item in manifest["strategies"] if item["strategy_id"] == entry.strategy_id)
            record["checkpoint_path"] = spec["checkpoint_path"]
            record["checkpoint_sha256"] = spec["checkpoint_sha256"]
            record["checkpoint_seed"] = entry.checkpoint_seed
            record["architecture"] = _json_copy(spec["architecture"], "controller architecture")
        except Exception as exc:
            errors.append({"scope": "strategy", "strategy_id": entry.strategy_id, "message": f"DQN selection failed: {exc}"})

    # Ensure the declared output roots do not contain any protected payload,
    # source, checkpoint, or SUMO input path even if a plan was manipulated.
    protected: list[Path] = []
    for raw in (plan.payload_path, *([plan.reporting_labels_path] if plan.reporting_labels_path else [])):
        protected.append(Path(raw).expanduser().resolve())
    protected.extend(Path(item["path"]).resolve() for item in manifest.get("simulation_input_provenance", []))
    protected.extend(Path(item["checkpoint_path"]).resolve().parent for item in manifest["strategies"] if item.get("checkpoint_path"))
    for output in (Path(item["output_root"]).resolve() for item in manifest["strategies"]):
        for source in protected:
            if output == source or output in source.parents or source in output.parents:
                errors.append({"scope": "output", "message": f"Output {output} overlaps protected input {source}."})
                break

    # Record independently computed hashes only after the corresponding checks.
    if computed_configuration_hashes is not None and not any(item["scope"] in {"configuration", "payload"} for item in errors):
        manifest["configuration_hashes"] = computed_configuration_hashes
    if not errors:
        manifest["ramp_flow_solver_seed"] = plan.ramp_flow_solver_seed
    store._record_preflight(errors, seal=_PREFLIGHT_SEAL)
    if errors:
        raise SuitePreflightError(errors, manifest)
    return manifest


__all__ = [
    "DQN_STRATEGY_IDS",
    "EXPECTED_STRATEGY_IDS",
    "EvaluationSuitePlan",
    "FIXED_SPEEDS_KMH",
    "SUITE_SCHEMA_VERSION",
    "SUITE_STATUSES",
    "SuiteManifestError",
    "SuiteManifestStore",
    "SuitePreflightError",
    "SuiteStrategyPlan",
    "evaluation_suite_plan_from_manifest",
    "preflight_suite",
]
