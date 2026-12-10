"""Deterministic unit tests for evaluation event records and summaries."""

from __future__ import annotations

import csv
import ast
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dqn_evaluation_controllers import TrafficObservation
from evaluation_event_sinks import (
    DECISION_COLUMNS,
    EVENT_SCHEMA_VERSION,
    HOURLY_COLUMNS,
    INTERVAL_COLUMNS,
    DQNRewardReporter,
    EvaluationEventCollector,
)
import evaluation_event_sinks
from shared_sumo_evaluation_engine import (
    CalibratorInterval,
    EvaluationBoundaryEvent,
    EvaluationResult,
    EvaluationSchedule,
    HourCompleteEvent,
    IntervalCompletionEvent,
    ObservationKind,
    RewardTransition,
)


def _observation(count=4.0, speed=80.0, occupancy=7.25, average_halt=2.0, max_halt=5.0):
    return TrafficObservation(count, speed, occupancy, average_halt, max_halt)


def _boundary(row, *, observation=None, reward=None, transition=None, action=1, vsl=80):
    hour, minute = divmod(row, 60)
    return EvaluationBoundaryEvent(
        hour_index=hour,
        minute_index=minute,
        global_time_seconds=row * 60,
        demand_row_index=row,
        calibrator_interval=CalibratorInterval.for_minute(minute),
        reporting_label=f"label-{hour}",
        observation=observation,
        observation_kind=(ObservationKind.COMPLETED_INTERVAL if row else ObservationKind.INITIAL_INSTANTANEOUS),
        state=None,
        action_index=action,
        applied_vsl_kmh=vsl,
        reward=reward,
        reward_transition=transition,
        transition_context=None,
    )


def _interval(row, *, observation=None, action=1, vsl=80):
    hour, minute = divmod(row, 60)
    return IntervalCompletionEvent(
        hour_index=hour,
        minute_index=minute,
        demand_row_index=row,
        global_start_time_seconds=row * 60,
        global_end_time_seconds=(row + 1) * 60,
        session_start_time_seconds=minute * 60,
        session_end_time_seconds=(minute + 1) * 60,
        completed_observation=observation,
        action_index=action,
        applied_vsl_kmh=vsl,
        reference_flow_values={"f_E_in_ref": 1.5},
        live_flow_measurements={"f_E_in": 2.5},
        tts_contribution=3.0,
        tts_cumulative=3.0,
        reporting_label=f"label-{hour}",
    )


class EvaluationEventSinkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "run"
        self.root.mkdir()
        self.schedule = EvaluationSchedule(hours=1)

    def _collector(self, *, family="original", strategy="original", reward_id="reward_v2",
                   schedule=None, output_root=None, runtime_provenance_provider=None,
                   runtime_identity=None):
        return EvaluationEventCollector(
            output_root=output_root or self.root,
            run_id="run-abc",
            strategy_id=strategy,
            strategy_family=family,
            dataset_id="d" * 64,
            reward_contract_id=reward_id,
            schedule=schedule or self.schedule,
            runtime_provenance_provider=runtime_provenance_provider,
            runtime_identity=runtime_identity,
        )

    def test_runtime_provenance_is_recorded_from_provider_without_fabricated_defaults(self):
        runtime = {
            "capture_status": "captured",
            "sessions": [{
                "evaluation_session_id": "run-abc:hour_00",
                "python_version": "test-python-version",
                "sumo_version": "test-sumo-version",
                "traci_version": "test-traci-version",
                "session_started_at_utc": "2026-01-01T00:00:00+00:00",
                "session_ended_at_utc": "2026-01-01T01:00:00+00:00",
                "effective_random_seeds": {"sumo_seed": 111, "ramp_flow_solver_seed": 222},
            }],
        }
        collector = self._collector(
            runtime_provenance_provider=lambda: runtime,
            runtime_identity={"controller_id": "original", "checkpoint_sha256": "a" * 64},
        )
        summary = collector.finalize(error=RuntimeError("synthetic partial"))
        self.assertEqual(summary["runtime_provenance"]["capture_status"], "captured")
        self.assertEqual(summary["runtime_provenance"]["controller_id"], "original")
        self.assertEqual(summary["runtime_provenance"]["checkpoint_sha256"], "a" * 64)
        self.assertEqual(summary["runtime_provenance"]["sessions"][0]["sumo_version"], "test-sumo-version")

    def test_runtime_provenance_provider_failure_is_explicit(self):
        def fail_capture():
            raise RuntimeError("metadata unavailable")

        collector = self._collector(runtime_provenance_provider=fail_capture)
        summary = collector.finalize(error=RuntimeError("synthetic partial"))
        self.assertEqual(summary["runtime_provenance"]["capture_status"], "failed")
        self.assertIn("metadata unavailable", summary["runtime_provenance"]["capture_error"])

    def test_import_is_side_effect_free_by_static_top_level_inspection(self):
        source = Path(evaluation_event_sinks.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        executable_expressions = [
            node for index, node in enumerate(tree.body)
            if isinstance(node, ast.Expr)
            and not (index == 0 and isinstance(node.value, ast.Constant)
                     and isinstance(node.value.value, str))
        ]
        self.assertFalse(executable_expressions)
        self.assertFalse(any(
            isinstance(node, (ast.Import, ast.ImportFrom))
            and any(alias.name in {"traci", "torch", "subprocess"} for alias in node.names)
            for node in tree.body
        ))
        before = tuple(self.root.iterdir())
        importlib.reload(evaluation_event_sinks)
        self.assertEqual(tuple(self.root.iterdir()), before)

    def test_experimental_flow_metadata_is_emitted_only_for_explicit_override(self):
        ordinary = self._collector()
        ordinary_summary = ordinary.finalize(error=RuntimeError("mock failure"))
        self.assertNotIn("experimental_flow_override", ordinary_summary)
        self.assertNotIn("run_mode", ordinary_summary)

        second_root = self.root.parent / "experimental-run"
        second_root.mkdir()
        flow_path = self.root.parent / "flows.flows.experimental.xml"
        flow_path.write_text("<routes/>", encoding="utf-8")
        experimental = EvaluationEventCollector(
            output_root=second_root,
            run_id="experimental-run",
            strategy_id="fixed_vsl_100",
            strategy_family="fixed_vsl",
            dataset_id="d" * 64,
            reward_contract_id=None,
            experimental_flow_override=flow_path,
        )
        summary = experimental.finalize(error=RuntimeError("mock failure"))
        self.assertEqual(summary["run_mode"], "experimental_flow_override")
        self.assertEqual(
            summary["experimental_flow_override"]["resolved_path"],
            str(flow_path.resolve()),
        )
        self.assertIn("not confirmed research demand", summary["experimental_flow_override"]["warning"])

    def test_versioned_decision_csv_has_stable_order_and_exact_event_fields(self):
        collector = self._collector()
        transition = RewardTransition(
            previous_state=(0.2, 0.6),
            previous_action_index=2,
            previous_applied_vsl_kmh=100.0,
            previous_demand_row_index=59,
            current_observation=_observation(3, 70, 12.5, 1, 4),
            previous_rewarded_vsl_kmh=80.0,
        )
        collector.on_boundary(_boundary(
            60, observation=transition.current_observation, reward=0.42,
            transition=transition, action=3, vsl=120,
        ))
        collector.finalize(error=RuntimeError("mock interrupted run"))
        path = self.root / "evaluation_results_v1" / "decision_events.csv"
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
            headers = tuple(rows[0].keys())
        self.assertEqual(headers, DECISION_COLUMNS)
        self.assertEqual(rows[0]["schema_version"], str(EVENT_SCHEMA_VERSION))
        self.assertEqual(rows[0]["run_id"], "run-abc")
        self.assertEqual(rows[0]["strategy_id"], "original")
        self.assertEqual(rows[0]["hour_index"], "1")
        self.assertEqual(rows[0]["minute_index"], "0")
        self.assertEqual(rows[0]["dataset_row_index"], "60")
        self.assertEqual(rows[0]["decision_time_seconds"], "3600")
        self.assertEqual(rows[0]["selected_action_kmh"], "120")
        self.assertEqual(rows[0]["occupancy_raw"], "12.5")
        self.assertEqual(rows[0]["transition_reward"], "0.42")
        self.assertEqual(rows[0]["rewarded_dataset_row_index"], "59")
        self.assertEqual(rows[0]["rewarded_action_index"], "2")

    def test_interval_csv_preserves_raw_occupancy_and_distinct_halting_values(self):
        collector = self._collector()
        collector.on_interval(_interval(0, observation=_observation(6, 40, 31.75, 2.5, 9)))
        collector.finalize(error=RuntimeError("incomplete"))
        with (self.root / "evaluation_results_v1" / "interval_observations.csv").open(
            encoding="utf-8", newline=""
        ) as handle:
            reader = csv.DictReader(handle)
            row = next(reader)
            self.assertEqual(tuple(reader.fieldnames), INTERVAL_COLUMNS)
        self.assertEqual(row["completed_occupancy_raw"], "31.75")
        self.assertEqual(row["interval_average_halting"], "2.5")
        self.assertEqual(row["interval_maximum_halting"], "9.0")
        self.assertEqual(json.loads(row["reference_flow_values_json"]), {"f_E_in_ref": 1.5})

    def test_optional_observations_are_blank_and_fixed_reward_is_not_applicable(self):
        collector = self._collector(family="fixed_vsl", strategy="fixed_vsl_80", reward_id=None)
        collector.on_boundary(_boundary(0, observation=None, reward=0.8))
        collector.on_interval(_interval(0, observation=None))
        summary = collector.finalize(error=RuntimeError("stopped"))
        self.assertIsNone(summary["reward_summary"]["mean"])
        self.assertEqual(summary["reward_summary"]["status"], "not_applicable")
        with (self.root / "evaluation_results_v1" / "decision_events.csv").open(
            encoding="utf-8", newline=""
        ) as handle:
            row = next(csv.DictReader(handle))
        self.assertEqual(row["transition_reward"], "")
        self.assertEqual(row["reward_contract_id"], "")
        self.assertEqual(row["vehicle_count"], "")

    def test_reward_v2_uses_existing_formula_parameters_without_training_apis(self):
        config = {"reward": {
            "target_speed": 90.0,
            "congestion_normalization": 10.0,
            "congestion_weight": 0.7,
        }}
        reporter = DQNRewardReporter("original", config)
        transition = RewardTransition(
            previous_state=(0.2, 0.5),
            previous_action_index=1,
            previous_applied_vsl_kmh=80.0,
            previous_demand_row_index=0,
            current_observation=_observation(4.0, 80.0),
            previous_rewarded_vsl_kmh=None,
        )
        expected = 1 - abs(80 - 90) / 90 - 0.7 * min(4 / 10, 1)
        self.assertAlmostEqual(reporter(transition), expected)
        self.assertEqual(reporter.reward_contract_id, "reward_v2")

    def test_improved_and_stability_aware_use_reward_v2_and_stability_contracts(self):
        config = {"reward": {
            "target_speed": 90.0,
            "congestion_normalization": 10.0,
            "congestion_weight": 0.7,
        }}
        self.assertEqual(DQNRewardReporter("improved", config).reward_contract_id, "reward_v2")
        for family in ("stability_aware", "adaptive_congestion"):
            self.assertEqual(DQNRewardReporter(family, config).reward_contract_id, "stability_aware")

    def test_stability_reward_matches_contract_and_adaptive_uses_maximum_halting(self):
        config = {"reward": {
            "target_speed": 90.0,
            "congestion_normalization": 10.0,
            "congestion_weight": 0.7,
        }}
        transition = RewardTransition(
            previous_state=(0.2, 0.5, 0.2, 0.3),
            previous_action_index=1,
            previous_applied_vsl_kmh=80.0,
            previous_demand_row_index=0,
            current_observation=_observation(2, 80, 20, 3, 8),
            previous_rewarded_vsl_kmh=60.0,
        )
        expected_common = 1 - 0.35 * min(abs(80 - 90) / 90, 1) \
            - 0.15 * min(abs(80 - 60) / 120, 1) - 0.15 * min(abs(80 - 60) / 60, 1)
        standard_q = 0.45 * 0.2 + 0.35 * 0.2 + 0.20 * 0.3
        standard_expected = expected_common - 0.45 * standard_q - 0.20 * standard_q * (80 - 60) / 60
        standard = DQNRewardReporter("stability_aware", config)(transition)
        self.assertAlmostEqual(standard, standard_expected)

        adaptive_q = 0.45 * (2 / 23) + 0.35 * (20 / 0.1391 if 20 / 0.1391 < 1 else 1) + 0.20 * 0.8
        adaptive_expected = expected_common - 0.45 * adaptive_q - 0.20 * adaptive_q * (80 - 60) / 60
        adaptive = DQNRewardReporter("adaptive_congestion", config)(transition)
        self.assertAlmostEqual(adaptive, adaptive_expected)
        self.assertNotAlmostEqual(adaptive, standard)

    def test_hourly_and_full_run_metrics_are_interval_weighted_and_separate(self):
        collector = self._collector(family="fixed_vsl", strategy="fixed_vsl_80", reward_id=None)
        observations = (_observation(2, 30, 10, 1, 4), _observation(4, 50, 30, 3, 8))
        intervals = tuple(_interval(row, observation=obs, action=row, vsl=(60 if row == 0 else 80))
                          for row, obs in enumerate(observations))
        for row, (obs, item) in enumerate(zip(observations, intervals)):
            collector.on_boundary(_boundary(row, observation=None, action=item.action_index,
                                            vsl=item.applied_vsl_kmh))
            collector.on_interval(item)
        hour = HourCompleteEvent(0, 0, 3600, "label-0", intervals)
        collector.on_hour_complete(hour)
        result = EvaluationResult(0, 0, 0, 0)
        summary = collector.finalize(error=RuntimeError("synthetic partial"))
        hourly_path = self.root / "evaluation_results_v1" / "hourly_summary.csv"
        with hourly_path.open(encoding="utf-8", newline="") as handle:
            hourly = next(csv.DictReader(handle))
        self.assertEqual(tuple(HOURLY_COLUMNS), tuple(hourly.keys()))
        self.assertEqual(hourly["completed_intervals"], "2")
        self.assertEqual(float(hourly["mean_vehicle_count"]), 3.0)
        self.assertEqual(float(hourly["mean_speed_kmh"]), 40.0)
        self.assertEqual(hourly["action_change_count"], "1")
        self.assertEqual(summary["status"], "failed")
        self.assertEqual(summary["completed_interval_count"], 2)
        self.assertEqual(summary["completed_demand_duration_seconds"], 120)
        self.assertEqual(summary["action_change_count"], 1)

    def test_empty_run_has_null_metrics_and_failed_status_without_division(self):
        collector = self._collector()
        summary = collector.finalize(error=RuntimeError("startup failure"))
        self.assertEqual(summary["status"], "failed")
        self.assertIsNone(summary["mean_vehicle_count"])
        self.assertIsNone(summary["mean_speed_kmh"])
        # No engine count was supplied, so unknown remains explicit as null.
        self.assertIsNone(summary["completed_simulation_steps"])
        self.assertEqual(summary["decision_count"], 0)

    def test_complete_status_requires_engine_result_and_full_event_coverage(self):
        collector = self._collector(family="fixed_vsl", strategy="fixed_vsl_60", reward_id=None)
        # A small schedule allows an exact complete-run contract without SUMO.
        collector.schedule = EvaluationSchedule(hours=1)
        for row in range(60):
            collector.on_boundary(_boundary(row, observation=None, action=0, vsl=60))
            collector.on_interval(_interval(row, observation=_observation(), action=0, vsl=60))
        intervals = tuple(_interval(row, observation=_observation(), action=0, vsl=60)
                          for row in range(60))
        collector.on_hour_complete(HourCompleteEvent(0, 0, 3600, "label-0", intervals))
        result = EvaluationResult(1, 14400, 60, 3600)
        summary = collector.finalize(engine_result=result)
        self.assertEqual(summary["status"], "completed")
        self.assertEqual(summary["completed_simulation_steps"], 14400)
        self.assertEqual(summary["mean_speed_kmh"], 80.0)
        self.assertEqual(summary["vsl_distribution"]["60"], 60)
        self.assertNotIn("run_mode", summary)
        self.assertNotIn("bounded_run", summary)

    def test_bounded_three_interval_run_publishes_as_partial_integration_test(self):
        schedule = EvaluationSchedule.three_interval_integration_test()
        collector = self._collector(
            family="fixed_vsl", strategy="fixed_vsl_100", reward_id=None,
            schedule=schedule,
        )
        for row in range(3):
            collector.on_boundary(_boundary(row, observation=None, action=2, vsl=100))
            collector.on_interval(_interval(row, observation=_observation(), action=2, vsl=100))

        summary = collector.finalize(engine_result=EvaluationResult(1, 720, 3, 180))
        self.assertEqual(summary["status"], "bounded_integration_test_completed")
        self.assertEqual(summary["run_mode"], "bounded_integration_test")
        self.assertEqual(summary["decision_count"], 3)
        self.assertEqual(summary["completed_interval_count"], 3)
        self.assertEqual(summary["completed_simulation_steps"], 720)
        self.assertEqual(summary["completed_demand_duration_seconds"], 180)
        self.assertEqual(summary["completed_hour_count"], 0)
        self.assertEqual(summary["bounded_run"]["full_hour_report_generated"], False)
        self.assertEqual(summary["vsl_distribution"]["100"], 3)
        self.assertEqual(collector.hourly_records, [])

        output = self.root / "evaluation_results_v1"
        with (output / "decision_events.csv").open(encoding="utf-8", newline="") as handle:
            decision_rows = list(csv.DictReader(handle))
        with (output / "interval_observations.csv").open(encoding="utf-8", newline="") as handle:
            interval_rows = list(csv.DictReader(handle))
        with (output / "hourly_summary.csv").open(encoding="utf-8", newline="") as handle:
            hourly_rows = list(csv.DictReader(handle))
        self.assertEqual([row["simulation_time_seconds"] for row in decision_rows], ["0", "60", "120"])
        self.assertEqual([row["dataset_row_index"] for row in interval_rows], ["0", "1", "2"])
        self.assertEqual(hourly_rows, [])

    def test_bounded_collector_rejects_missing_coverage_wrong_steps_and_terminal_decision(self):
        schedule = EvaluationSchedule.three_interval_integration_test()
        cases = (
            ("missing", 720, range(3), range(2)),
            ("wrong_steps", 480, range(3), range(3)),
            ("terminal_decision", 720, range(4), range(3)),
        )
        for name, steps, decisions, intervals in cases:
            with self.subTest(name=name):
                output = Path(self.temp.name) / f"{name}-run"
                output.mkdir()
                collector = self._collector(
                    family="fixed_vsl", strategy="fixed_vsl_100", reward_id=None,
                    schedule=schedule, output_root=output,
                )
                for row in decisions:
                    collector.on_boundary(_boundary(row, observation=None, action=2, vsl=100))
                for row in intervals:
                    collector.on_interval(_interval(row, observation=_observation(), action=2, vsl=100))
                summary = collector.finalize(
                    engine_result=EvaluationResult(1, steps, 3, 180)
                )
                self.assertEqual(summary["status"], "incomplete")
                self.assertEqual(summary["completed_simulation_steps"], steps)
                self.assertEqual(summary["run_mode"], "bounded_integration_test")

    def test_failed_run_serializes_engine_attached_zero_step_count(self):
        collector = self._collector(
            family="fixed_vsl", strategy="fixed_vsl_100", reward_id=None,
            schedule=EvaluationSchedule.three_interval_integration_test(),
        )
        error = RuntimeError("SUMO closed before first successful step")
        error._shared_evaluation_completed_simulation_steps = 0

        summary = collector.finalize(error=error)

        self.assertEqual(summary["status"], "failed")
        self.assertEqual(summary["completed_simulation_steps"], 0)
        self.assertEqual(summary["completed_interval_count"], 0)

    def test_invalid_engine_attached_step_count_is_rejected_not_coerced(self):
        collector = self._collector()
        error = RuntimeError("invalid progress")
        error._shared_evaluation_completed_simulation_steps = float("nan")

        with self.assertRaisesRegex(
            evaluation_event_sinks.EvaluationEventSinkError,
            "nonnegative integer",
        ):
            collector.finalize(error=error)

    def test_all_eight_strategy_ids_are_supported_without_shared_reward_assumptions(self):
        strategies = [(family, family, "reward_v2" if family in {"original", "improved"}
                       else "stability_aware") for family in
                      ("original", "improved", "stability_aware", "adaptive_congestion")]
        strategies.extend(("fixed_vsl", f"fixed_vsl_{speed}", None)
                          for speed in (60, 80, 100, 120))
        for family, strategy, reward_id in strategies:
            with self.subTest(strategy=strategy):
                collector = self._collector(family=family, strategy=strategy, reward_id=reward_id)
                self.assertEqual(collector.strategy_id, strategy)
                self.assertEqual(collector.reward_contract_id, reward_id)

    def test_existing_result_directory_is_never_overwritten(self):
        result_dir = self.root / "evaluation_results_v1"
        result_dir.mkdir()
        sentinel = result_dir / "keep.txt"
        sentinel.write_text("historical", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self._collector()
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "historical")

    def test_failed_run_publishes_valid_incomplete_artifacts_without_replacing_outputs(self):
        collector = self._collector()
        collector.on_boundary(_boundary(0, observation=_observation()))
        summary = collector.finalize(error=RuntimeError("mock callback failure"))
        output_dir = self.root / "evaluation_results_v1"
        self.assertEqual(summary["status"], "failed")
        self.assertTrue((output_dir / "decision_events.csv").is_file())
        with (output_dir / "strategy_summary.json").open(encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertEqual(saved["status"], "failed")
        self.assertEqual(saved["error"]["message"], "mock callback failure")

    def test_failed_publish_leaves_no_partial_final_directory(self):
        collector = self._collector()
        collector.on_boundary(_boundary(0, observation=_observation()))
        with patch("evaluation_event_sinks.os.rename", side_effect=OSError("mock publish failure")):
            with self.assertRaisesRegex(OSError, "mock publish failure"):
                collector.finalize(error=RuntimeError("mock failed run"))
        self.assertFalse((self.root / "evaluation_results_v1").exists())
        self.assertFalse(any(self.root.glob(".evaluation_results_v1.*.tmp")))


if __name__ == "__main__":
    unittest.main()
