"""Run-scoped, versioned event CSVs and summaries for shared evaluation.

The collector buffers events in memory and publishes one completed artifact
directory only when the run ends (successfully or with a recorded failure).
Importing this module creates no files and mutates no global state.
"""

from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import uuid
from typing import Any, Callable, Mapping, Sequence

from dqn_evaluation_controllers import VSL_ACTIONS_KMH
from shared_sumo_evaluation_engine import EvaluationSchedule, RewardTransition


EVENT_SCHEMA_VERSION = 1
RESULT_DIRECTORY_NAME = "evaluation_results_v1"
SCHEMA_SEMANTICS = {
    "decision_events.csv": (
        "One row per pre-step decision boundary. Simulation and decision time are equal "
        "and identify the start of the row's half-open demand interval. decision_index "
        "equals the global dataset row index. "
        "The observation is instantaneous for the initial DQN action and otherwise the "
        "engine's completed-interval decision observation. transition_reward belongs to "
        "the preceding transition identified by rewarded_dataset_row_index and "
        "rewarded_action_index; blank values mean unavailable/not applicable."
    ),
    "interval_observations.csv": (
        "One row per completed half-open 60-second demand interval. Traffic observation "
        "fields are engine-produced interval aggregates over its per-step observations; "
        "mean speed is averaged over samples with vehicles, or zero when there are none. "
        "occupancy_raw is not converted; interval_average_halting and "
        "interval_maximum_halting are separate measures."
    ),
    "hourly_summary.csv": (
        "One row per completed reporting hour. Metrics are arithmetic means of the "
        "hour's completed 60-second interval observations, except maximum_halting, "
        "which is the maximum of interval maxima."
    ),
}

DECISION_COLUMNS = (
    "schema_version", "run_id", "strategy_id", "strategy_family", "dataset_id",
    "reward_contract_id", "reward_provider_source", "hour_index", "minute_index", "dataset_row_index",
    "decision_index", "simulation_time_seconds", "decision_time_seconds",
    "reporting_label",
    "observation_kind", "vehicle_count", "mean_speed_kmh", "occupancy_raw",
    "average_halting", "maximum_halting", "selected_action_index",
    "selected_action_kmh", "applied_vsl_kmh", "transition_reward",
    "rewarded_dataset_row_index", "rewarded_action_index", "rewarded_vsl_kmh",
)
INTERVAL_COLUMNS = (
    "schema_version", "run_id", "strategy_id", "strategy_family", "dataset_id",
    "hour_index", "minute_index", "dataset_row_index", "global_start_time_seconds",
    "global_end_time_seconds", "session_start_time_seconds", "session_end_time_seconds",
    "reporting_label", "completed_vehicle_count", "completed_mean_speed_kmh",
    "completed_occupancy_raw", "interval_average_halting", "interval_maximum_halting",
    "action_index", "action_kmh", "applied_vsl_kmh", "reference_flow_values_json",
    "live_flow_measurements_json", "tts_contribution", "tts_cumulative",
)
HOURLY_COLUMNS = (
    "schema_version", "run_id", "strategy_id", "strategy_family", "dataset_id",
    "hour_index", "reporting_label", "global_start_time_seconds",
    "global_end_time_seconds", "completed_decisions", "completed_intervals",
    "completed_simulation_steps", "completed_duration_seconds", "mean_vehicle_count",
    "mean_speed_kmh", "mean_occupancy_raw", "mean_halting", "maximum_halting",
    "vsl_distribution_json", "action_change_count",
)


class EvaluationEventSinkError(RuntimeError):
    """Raised when an event stream is malformed or cannot be safely published."""


def _finite_nonnegative(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EvaluationEventSinkError(f"{label} must be numeric.")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise EvaluationEventSinkError(f"{label} must be finite and nonnegative.")
    return number


def _mean(values: Sequence[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _distribution(records: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    distribution = {str(speed): 0 for speed in VSL_ACTIONS_KMH}
    for record in records:
        speed = record.get("applied_vsl_kmh")
        if speed is not None:
            key = str(int(speed))
            if key not in distribution:
                raise EvaluationEventSinkError(f"Unsupported applied VSL {speed!r}.")
            distribution[key] += 1
    return distribution


def _action_changes(records: Sequence[Mapping[str, Any]]) -> int:
    ordered = sorted(records, key=lambda row: row["global_start_time_seconds"])
    speeds = [row.get("applied_vsl_kmh") for row in ordered]
    return sum(left != right for left, right in zip(speeds, speeds[1:])
               if left is not None and right is not None)


def _observation_values(observation: Any, prefix: str = "") -> dict[str, Any]:
    if observation is None:
        return {
            f"{prefix}vehicle_count": None,
            f"{prefix}mean_speed_kmh": None,
            f"{prefix}occupancy_raw": None,
            f"{prefix}average_halting": None,
            f"{prefix}maximum_halting": None,
        }
    try:
        values = observation.validated_values()
    except (AttributeError, TypeError, ValueError) as exc:
        raise EvaluationEventSinkError(f"Invalid event observation: {exc}") from exc
    names = ("vehicle_count", "mean_speed_kmh", "occupancy_raw",
             "average_halting", "maximum_halting")
    return {f"{prefix}{name}": value for name, value in zip(names, values)}


def _json_cell(value: Any) -> str | None:
    return None if value is None else json.dumps(value, sort_keys=True, separators=(",", ":"))


class DQNRewardReporter:
    """Reporting-only implementation of the existing DQN reward contracts.

    It is called by the engine for a completed transition and returns a reward
    for event reporting/context only. The engine does not pass this value to
    the controller or use it to choose an action.
    """

    _STABILITY_NORMALIZATIONS = {
        "improved": (10.0, 100.0, "average_halting"),
        "stability_aware": (10.0, 100.0, "average_halting"),
        "adaptive_congestion": (23.0, 0.1391, "maximum_halting"),
    }

    def __init__(self, family_id: str, simulation_config: Mapping[str, Any]) -> None:
        if family_id not in {"original", "improved", "stability_aware", "adaptive_congestion"}:
            raise ValueError(f"Unsupported DQN reward family {family_id!r}.")
        self.family_id = family_id
        self.reward_contract_id = (
            "reward_v2" if family_id in {"original", "improved"} else "stability_aware"
        )
        if self.reward_contract_id == "reward_v2":
            reward_config = simulation_config.get("reward")
            if not isinstance(reward_config, Mapping):
                raise ValueError("simulation_config.reward must define reward-v2 parameters.")
            self.target_speed = _positive_config(reward_config, "target_speed")
            self.congestion_normalization = _positive_config(
                reward_config, "congestion_normalization"
            )
            self.congestion_weight = _nonnegative_config(reward_config, "congestion_weight")

    def __call__(self, transition: RewardTransition) -> float:
        if not isinstance(transition, RewardTransition):
            raise TypeError("transition must be a RewardTransition.")
        observation = transition.current_observation
        vehicle_count, speed, occupancy, average_halting, maximum_halting = (
            observation.validated_values()
        )
        if self.reward_contract_id == "reward_v2":
            speed_error = abs(speed - self.target_speed) / self.target_speed
            congestion_penalty = min(vehicle_count / self.congestion_normalization, 1.0)
            return 1.0 - speed_error - self.congestion_weight * congestion_penalty

        if transition.previous_state is None or len(transition.previous_state) != 4:
            raise ValueError("Stability-aware reward requires the previous four-value DQN state.")
        previous_state = tuple(_finite_nonnegative(value, "previous_state value")
                               for value in transition.previous_state)
        count_divisor, occupancy_divisor, halting_name = self._STABILITY_NORMALIZATIONS[
            self.family_id
        ]
        halting_value = average_halting if halting_name == "average_halting" else maximum_halting
        normalized_count = min(vehicle_count / count_divisor, 1.0)
        normalized_occupancy = min(occupancy / occupancy_divisor, 1.0)
        normalized_halting = min(halting_value / 10.0, 1.0)
        congestion_level = (
            0.45 * normalized_count
            + 0.35 * normalized_occupancy
            + 0.20 * normalized_halting
        )
        target_speed = 90.0
        speed_error = min(abs(speed - target_speed) / target_speed, 1.0)
        previous_speed = previous_state[1] * 120.0
        speed_stability_penalty = min(abs(speed - previous_speed) / 120.0, 1.0)
        applied_vsl = _validate_vsl(transition.previous_applied_vsl_kmh)
        previous_vsl = transition.previous_rewarded_vsl_kmh
        vsl_change_penalty = (
            0.0 if previous_vsl is None
            else min(abs(applied_vsl - _validate_vsl(previous_vsl)) / 60.0, 1.0)
        )
        vsl_congestion_penalty = congestion_level * (applied_vsl - 60.0) / 60.0
        return (
            1.0
            - 0.35 * speed_error
            - 0.45 * congestion_level
            - 0.15 * speed_stability_penalty
            - 0.15 * vsl_change_penalty
            - 0.20 * vsl_congestion_penalty
        )


def _positive_config(config: Mapping[str, Any], key: str) -> float:
    value = _finite_nonnegative(config.get(key), f"simulation_config.reward.{key}")
    if value <= 0:
        raise ValueError(f"simulation_config.reward.{key} must be greater than zero.")
    return value


def _nonnegative_config(config: Mapping[str, Any], key: str) -> float:
    return _finite_nonnegative(config.get(key), f"simulation_config.reward.{key}")


def _validate_vsl(value: Any) -> float:
    number = _finite_nonnegative(value, "VSL")
    if number not in VSL_ACTIONS_KMH:
        raise ValueError(f"VSL must be one of {list(VSL_ACTIONS_KMH)} km/h.")
    return number


class EvaluationEventCollector:
    """Buffer shared-engine events and safely publish per-run artifacts."""

    def __init__(self, *, output_root: str | Path, run_id: str,
                 strategy_id: str, strategy_family: str, dataset_id: str,
                 reward_contract_id: str | None,
                 reward_provider_source: str = "built_in_contract",
                 schedule: EvaluationSchedule = EvaluationSchedule(),
                 experimental_flow_override: str | Path | None = None,
                 runtime_provenance_provider: Callable[[], Mapping[str, Any]] | None = None,
                 runtime_identity: Mapping[str, Any] | None = None) -> None:
        self.output_root = Path(output_root).expanduser().resolve()
        if not self.output_root.is_dir():
            raise ValueError(f"Event output root must already exist: {self.output_root}")
        if not all(isinstance(value, str) and value.strip() for value in
                   (run_id, strategy_id, strategy_family, dataset_id)):
            raise ValueError("run_id, strategy_id, strategy_family and dataset_id are required.")
        self.run_id = run_id
        self.strategy_id = strategy_id
        self.strategy_family = strategy_family
        self.dataset_id = dataset_id
        self.reward_contract_id = reward_contract_id
        self.reward_provider_source = reward_provider_source
        self.schedule = schedule
        self.runtime_provenance_provider = runtime_provenance_provider
        self.runtime_identity = dict(runtime_identity or {})
        self.experimental_flow_override = (
            None if experimental_flow_override is None
            else str(Path(experimental_flow_override).expanduser().resolve())
        )
        self.result_directory = self.output_root / RESULT_DIRECTORY_NAME
        if self.result_directory.exists():
            raise FileExistsError(f"Evaluation result directory already exists: {self.result_directory}")
        self.decision_records: list[dict[str, Any]] = []
        self.interval_records: list[dict[str, Any]] = []
        self.hourly_records: list[dict[str, Any]] = []
        self._finalized = False

    def on_boundary(self, event: Any) -> None:
        if self._finalized:
            raise EvaluationEventSinkError("Cannot record events after finalization.")
        observation_values = _observation_values(event.observation)
        transition = event.reward_transition
        action_index = event.action_index
        if action_index is not None and (isinstance(action_index, bool)
                or not isinstance(action_index, int) or not 0 <= action_index < len(VSL_ACTIONS_KMH)):
            raise EvaluationEventSinkError(f"Invalid action index {action_index!r}.")
        if self.strategy_family == "fixed_vsl":
            reward = None
            reward_row = reward_action = reward_vsl = None
            reward_contract = None
            reward_source = "not_applicable"
        else:
            reward = event.reward
            reward_row = None if transition is None else transition.previous_demand_row_index
            reward_action = None if transition is None else transition.previous_action_index
            reward_vsl = None if transition is None else transition.previous_applied_vsl_kmh
            reward_contract = self.reward_contract_id
            reward_source = self.reward_provider_source
        self.decision_records.append({
            "schema_version": EVENT_SCHEMA_VERSION,
            "run_id": self.run_id,
            "strategy_id": self.strategy_id,
            "strategy_family": self.strategy_family,
            "dataset_id": self.dataset_id,
            "reward_contract_id": reward_contract,
            "reward_provider_source": reward_source,
            "hour_index": event.hour_index,
            "minute_index": event.minute_index,
            "dataset_row_index": event.demand_row_index,
            "decision_index": event.demand_row_index,
            "simulation_time_seconds": event.global_time_seconds,
            "decision_time_seconds": event.global_time_seconds,
            "reporting_label": event.reporting_label,
            "observation_kind": None if event.observation_kind is None else event.observation_kind.value,
            **observation_values,
            "selected_action_index": action_index,
            "selected_action_kmh": None if action_index is None else VSL_ACTIONS_KMH[action_index],
            "applied_vsl_kmh": event.applied_vsl_kmh,
            "transition_reward": reward,
            "rewarded_dataset_row_index": reward_row,
            "rewarded_action_index": reward_action,
            "rewarded_vsl_kmh": reward_vsl,
        })

    def on_interval(self, event: Any) -> None:
        if self._finalized:
            raise EvaluationEventSinkError("Cannot record events after finalization.")
        values = _observation_values(event.completed_observation, "completed_")
        action_index = event.action_index
        if action_index is not None and (isinstance(action_index, bool)
                or not isinstance(action_index, int) or not 0 <= action_index < len(VSL_ACTIONS_KMH)):
            raise EvaluationEventSinkError(f"Invalid interval action index {action_index!r}.")
        self.interval_records.append({
            "schema_version": EVENT_SCHEMA_VERSION,
            "run_id": self.run_id,
            "strategy_id": self.strategy_id,
            "strategy_family": self.strategy_family,
            "dataset_id": self.dataset_id,
            "hour_index": event.hour_index,
            "minute_index": event.minute_index,
            "dataset_row_index": event.demand_row_index,
            "global_start_time_seconds": event.global_start_time_seconds,
            "global_end_time_seconds": event.global_end_time_seconds,
            "session_start_time_seconds": event.session_start_time_seconds,
            "session_end_time_seconds": event.session_end_time_seconds,
            "reporting_label": event.reporting_label,
            "completed_vehicle_count": values["completed_vehicle_count"],
            "completed_mean_speed_kmh": values["completed_mean_speed_kmh"],
            "completed_occupancy_raw": values["completed_occupancy_raw"],
            "interval_average_halting": values["completed_average_halting"],
            "interval_maximum_halting": values["completed_maximum_halting"],
            "action_index": event.action_index,
            "action_kmh": None if event.action_index is None else VSL_ACTIONS_KMH[event.action_index],
            "applied_vsl_kmh": event.applied_vsl_kmh,
            "reference_flow_values_json": _json_cell(event.reference_flow_values),
            "live_flow_measurements_json": _json_cell(event.live_flow_measurements),
            "tts_contribution": event.tts_contribution,
            "tts_cumulative": event.tts_cumulative,
        })

    def on_hour_complete(self, event: Any) -> None:
        if self._finalized:
            raise EvaluationEventSinkError("Cannot record events after finalization.")
        intervals = [
            record for record in self.interval_records
            if record["hour_index"] == event.hour_index
        ]
        if len(intervals) != len(event.intervals):
            raise EvaluationEventSinkError(
                f"Hour {event.hour_index} interval event count does not match collected records."
            )
        metric_rows = [row for row in intervals if row["completed_vehicle_count"] is not None]
        speeds = [row["completed_mean_speed_kmh"] for row in metric_rows]
        counts = [row["completed_vehicle_count"] for row in metric_rows]
        occupancies = [row["completed_occupancy_raw"] for row in metric_rows]
        mean_halt = [row["interval_average_halting"] for row in metric_rows]
        max_halt = [row["interval_maximum_halting"] for row in metric_rows]
        decisions = [row for row in self.decision_records if row["hour_index"] == event.hour_index]
        self.hourly_records.append({
            "schema_version": EVENT_SCHEMA_VERSION,
            "run_id": self.run_id,
            "strategy_id": self.strategy_id,
            "strategy_family": self.strategy_family,
            "dataset_id": self.dataset_id,
            "hour_index": event.hour_index,
            "reporting_label": event.reporting_label,
            "global_start_time_seconds": event.global_start_time_seconds,
            "global_end_time_seconds": event.global_end_time_seconds,
            "completed_decisions": len(decisions),
            "completed_intervals": len(intervals),
            "completed_simulation_steps": len(intervals) * self.schedule.steps_per_interval,
            "completed_duration_seconds": event.global_end_time_seconds - event.global_start_time_seconds,
            "mean_vehicle_count": _mean(counts),
            "mean_speed_kmh": _mean(speeds),
            "mean_occupancy_raw": _mean(occupancies),
            "mean_halting": _mean(mean_halt),
            "maximum_halting": max(max_halt) if max_halt else None,
            "vsl_distribution_json": _json_cell(_distribution(intervals)),
            "action_change_count": _action_changes(intervals),
        })

    def finalize(self, *, engine_result: Any = None,
                 error: BaseException | None = None) -> dict[str, Any]:
        """Publish collected files once; failed runs are explicitly incomplete."""
        if self._finalized:
            raise EvaluationEventSinkError("Event collector was already finalized.")
        self._finalized = True
        if self.schedule.is_bounded_integration_test:
            completed = self._bounded_test_completed(engine_result, error)
            status = (
                "bounded_integration_test_completed" if completed
                else "failed" if error is not None else "incomplete"
            )
        else:
            completed = (
                error is None
                and engine_result is not None
                and engine_result.hourly_sessions == self.schedule.hours
                and engine_result.simulation_steps == self.schedule.total_steps
                and engine_result.demand_intervals == self.schedule.demand_interval_count
                and engine_result.final_global_time_seconds == self.schedule.duration_seconds
                and len(self.decision_records) == self.schedule.demand_interval_count
                and len(self.interval_records) == self.schedule.demand_interval_count
                and len(self.hourly_records) == self.schedule.hours
            )
            status = "completed" if completed else ("failed" if error is not None else "incomplete")
        interval_rows = self.interval_records
        metric_rows = [row for row in interval_rows if row["completed_vehicle_count"] is not None]
        counts = [row["completed_vehicle_count"] for row in metric_rows]
        speeds = [row["completed_mean_speed_kmh"] for row in metric_rows]
        occupancies = [row["completed_occupancy_raw"] for row in metric_rows]
        halting = [row["interval_average_halting"] for row in metric_rows]
        maximum_halting = [row["interval_maximum_halting"] for row in metric_rows]
        rewards = [row["transition_reward"] for row in self.decision_records
                   if row["transition_reward"] is not None]
        duration = (
            engine_result.final_global_time_seconds if completed
            else sum(row["global_end_time_seconds"] - row["global_start_time_seconds"]
                     for row in interval_rows)
        )
        if engine_result is not None:
            completed_steps = engine_result.simulation_steps
        elif error is not None:
            completed_steps = getattr(
                error, "_shared_evaluation_completed_simulation_steps", None
            )
        else:
            completed_steps = None
        if completed_steps is not None and (
            isinstance(completed_steps, bool)
            or not isinstance(completed_steps, int)
            or completed_steps < 0
        ):
            raise EvaluationEventSinkError(
                "completed simulation-step count must be a nonnegative integer "
                "when provided."
            )
        summary = {
            "schema_version": EVENT_SCHEMA_VERSION,
            "status": status,
            "run_id": self.run_id,
            "strategy_id": self.strategy_id,
            "strategy_family": self.strategy_family,
            "dataset_id": self.dataset_id,
            "reward_contract_id": self.reward_contract_id,
            "reward_provider_source": self.reward_provider_source,
            "reward_comparison_note": "Rewards use family-specific contracts and are not cross-family comparable.",
            "completed_hour_count": len(self.hourly_records),
            "decision_count": len(self.decision_records),
            "completed_interval_count": len(interval_rows),
            "metric_interval_count": len(metric_rows),
            "completed_simulation_steps": completed_steps,
            "completed_demand_duration_seconds": duration,
            "mean_vehicle_count": _mean(counts),
            "mean_speed_kmh": _mean(speeds),
            "mean_occupancy_raw": _mean(occupancies),
            "mean_halting": _mean(halting),
            "maximum_halting": max(maximum_halting) if maximum_halting else None,
            "vsl_distribution": _distribution(interval_rows),
            "action_change_count": _action_changes(interval_rows),
            "reward_summary": {
                "contract_id": None if self.strategy_family == "fixed_vsl" else self.reward_contract_id,
                "count": 0 if self.strategy_family == "fixed_vsl" else len(rewards),
                "mean": None if self.strategy_family == "fixed_vsl" else _mean(rewards),
                "status": "not_applicable" if self.strategy_family == "fixed_vsl" else (
                    "available" if rewards else "not_available"
                ),
            },
            "aggregation": {
                "traffic_metrics": "arithmetic mean of completed 60-second interval observations; occupancy remains raw; max halting is the maximum interval maximum.",
                "vsl_distribution": "counts applied VSL once per completed demand interval.",
                "action_change_count": "adjacent applied-VSL changes across the ordered interval stream; hourly counts reset at each hour.",
                "hourly_metrics": "arithmetic mean of completed interval observations within each reporting hour.",
                "reward": "mean of non-null boundary transition rewards; each reward is attributed to its prior row/action columns in decision_events.csv.",
            },
            "schema_semantics": SCHEMA_SEMANTICS,
            "error": None if error is None else {"type": type(error).__name__, "message": str(error)},
        }
        runtime_provenance: dict[str, Any] = {
            "capture_status": "not_available",
            **self.runtime_identity,
        }
        if self.runtime_provenance_provider is not None:
            try:
                captured = self.runtime_provenance_provider()
                if isinstance(captured, Mapping):
                    runtime_provenance.update(dict(captured))
                    runtime_provenance.setdefault("capture_status", "captured")
                else:
                    runtime_provenance["capture_status"] = "failed"
                    runtime_provenance["capture_error"] = "provider returned a non-mapping value"
            except Exception as provenance_error:
                runtime_provenance["capture_status"] = "failed"
                runtime_provenance["capture_error"] = (
                    f"{type(provenance_error).__name__}: {provenance_error}"
                )
        summary["runtime_provenance"] = runtime_provenance
        if self.schedule.is_bounded_integration_test:
            summary["run_mode"] = "bounded_integration_test"
            summary["bounded_run"] = {
                "test_only": True,
                "expected_demand_intervals": self.schedule.demand_interval_count,
                "expected_simulation_steps": self.schedule.total_steps,
                "expected_duration_seconds": self.schedule.duration_seconds,
                "expected_session_count": self.schedule.hours,
                "full_hour_report_generated": False,
            }
        if self.experimental_flow_override is not None:
            if not self.schedule.is_bounded_integration_test:
                summary["run_mode"] = "experimental_flow_override"
            summary["experimental_flow_override"] = {
                "enabled": True,
                "resolved_path": self.experimental_flow_override,
                "warning": (
                    "Experimental flow configuration; route intent is not "
                    "confirmed research demand and results require approval."
                ),
            }
        artifacts = self._render_artifacts(summary)
        self._publish(artifacts)
        return summary

    def _bounded_test_completed(self, engine_result: Any, error: BaseException | None) -> bool:
        """Require exact bounded-run coverage without treating it as a full day."""
        if error is not None or engine_result is None:
            return False
        expected_rows = list(range(self.schedule.demand_interval_count))
        expected_times = [row * self.schedule.decision_interval_seconds for row in expected_rows]
        expected_interval_ends = [
            time + self.schedule.decision_interval_seconds for time in expected_times
        ]
        return (
            engine_result.hourly_sessions == 1
            and engine_result.simulation_steps == self.schedule.total_steps
            and engine_result.demand_intervals == self.schedule.demand_interval_count
            and engine_result.final_global_time_seconds == self.schedule.duration_seconds
            and [row["dataset_row_index"] for row in self.decision_records] == expected_rows
            and [row["simulation_time_seconds"] for row in self.decision_records] == expected_times
            and [row["dataset_row_index"] for row in self.interval_records] == expected_rows
            and [row["global_start_time_seconds"] for row in self.interval_records] == expected_times
            and [row["global_end_time_seconds"] for row in self.interval_records] == expected_interval_ends
            and [row["session_start_time_seconds"] for row in self.interval_records] == expected_times
            and [row["session_end_time_seconds"] for row in self.interval_records] == expected_interval_ends
            and not self.hourly_records
        )

    def _render_artifacts(self, summary: Mapping[str, Any]) -> dict[str, bytes]:
        return {
            "decision_events.csv": _csv_bytes(DECISION_COLUMNS, self.decision_records),
            "interval_observations.csv": _csv_bytes(INTERVAL_COLUMNS, self.interval_records),
            "hourly_summary.csv": _csv_bytes(HOURLY_COLUMNS, self.hourly_records),
            "strategy_summary.json": (json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"),
        }

    def _publish(self, artifacts: Mapping[str, bytes]) -> None:
        if self.result_directory.exists():
            raise FileExistsError(f"Refusing to overwrite evaluation results: {self.result_directory}")
        staging = self.output_root / f".{RESULT_DIRECTORY_NAME}.{uuid.uuid4().hex}.tmp"
        staging.mkdir(exist_ok=False)
        try:
            for name, content in artifacts.items():
                path = staging / name
                with path.open("xb") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
            if self.result_directory.exists():
                raise FileExistsError(
                    f"Refusing to overwrite evaluation results: {self.result_directory}"
                )
            os.rename(staging, self.result_directory)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise


def _csv_bytes(columns: Sequence[str], records: Sequence[Mapping[str, Any]]) -> bytes:
    from io import StringIO

    stream = StringIO(newline="")
    writer = csv.DictWriter(
        stream, fieldnames=columns, extrasaction="raise", lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(records)
    return stream.getvalue().encode("utf-8")


__all__ = [
    "DECISION_COLUMNS",
    "EVENT_SCHEMA_VERSION",
    "EvaluationEventCollector",
    "EvaluationEventSinkError",
    "HOURLY_COLUMNS",
    "INTERVAL_COLUMNS",
    "DQNRewardReporter",
    "RESULT_DIRECTORY_NAME",
    "SCHEMA_SEMANTICS",
]
