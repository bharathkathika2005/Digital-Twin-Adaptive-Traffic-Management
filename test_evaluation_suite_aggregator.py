"""Mock-only tests for read-only eight-strategy output aggregation."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import evaluation_suite_aggregator as aggregator
from evaluation_event_sinks import DECISION_COLUMNS, HOURLY_COLUMNS, INTERVAL_COLUMNS
from evaluation_suite_manifest import (
    DQN_STRATEGY_IDS,
    EXPECTED_STRATEGY_IDS,
    FIXED_SPEEDS_KMH,
    SUITE_SCHEMA_VERSION,
    _slug_with_digest,
)
from prepared_dataset_io import _canonical_config_hash, write_prepared_dataset
from dqn_evaluation_controllers import VSL_ACTIONS_KMH


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_csv(path: Path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _read_csv_rows(path: Path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _action_for(strategy_id: str, index: int) -> int:
    if strategy_id in FIXED_SPEEDS_KMH:
        return FIXED_SPEEDS_KMH[strategy_id]
    return (60, 80, 100, 120)[(index // 360) % 4]


def _summary(strategy_id: str, run_id: str, dataset_id: str) -> dict:
    speeds = [80.0 + (index % 10) for index in range(1440)]
    counts = [12.0 + (index % 5) for index in range(1440)]
    occupancies = [0.25] * 1440
    halting = [float(index % 3) for index in range(1440)]
    maximum_halting = [float(index % 4) for index in range(1440)]
    return {
        "schema_version": 1,
        "status": "completed",
        "run_id": run_id,
        "strategy_id": strategy_id,
        "strategy_family": "fixed_vsl" if strategy_id in FIXED_SPEEDS_KMH else strategy_id,
        "dataset_id": dataset_id,
        "reward_contract_id": None if strategy_id in FIXED_SPEEDS_KMH else "reward_v2",
        "reward_provider_source": "not_applicable" if strategy_id in FIXED_SPEEDS_KMH else "built_in_contract",
        "reward_comparison_note": "Rewards use family-specific contracts and are not cross-family comparable.",
        "completed_hour_count": 24,
        "decision_count": 1440,
        "completed_interval_count": 1440,
        "metric_interval_count": 1440,
        "completed_simulation_steps": 345600,
        "completed_demand_duration_seconds": 86400,
        "mean_vehicle_count": sum(counts) / len(counts),
        "mean_speed_kmh": sum(speeds) / len(speeds),
        "mean_occupancy_raw": sum(occupancies) / len(occupancies),
        "mean_halting": sum(halting) / len(halting),
        "maximum_halting": max(maximum_halting),
        "vsl_distribution": {},
        "action_change_count": 0,
        "reward_summary": {"status": "available", "count": 0, "mean": None},
        "aggregation": {"traffic_metrics": "fixture"},
        "schema_semantics": {"decision_events.csv": "fixture"},
        "error": None,
    }


def _fixture(root: Path) -> tuple[Path, dict, list[Path]]:
    suite_root = root / "suite"
    suite_root.mkdir()
    suite_id = "suite_fixture"
    session_base = suite_root / "strategies"
    session_base.mkdir()
    payload_path = root / "payload.json"
    dataset_id = "a" * 64
    dataset_config = {"file_path": "source.csv"}
    sim_config = {
        "step_length": 0.25,
        "decision_interval_seconds": 60,
        "random_seed": 28815,
    }
    payload_path = write_prepared_dataset(
        {"detector_fixture": [[1, 50, 2, 40]]},
        [f"hour_{hour:02d}" for hour in range(24)],
        root,
        dataset_config,
        sim_config,
        dataset_id=dataset_id,
        filename="payload.json",
    )
    flow_path = root / "flows.xml"
    flow_path.write_text("<routes/>", encoding="utf-8")
    flow_hash = _sha(flow_path)
    sumocfg_path = root / "scenario.sumocfg"
    sumocfg_path.write_text("<configuration/>", encoding="utf-8")
    effective_dataset = dict(dataset_config)
    records = []
    source_paths = [payload_path, flow_path]

    for strategy_id in EXPECTED_STRATEGY_IDS:
        run_id = f"run_{strategy_id}"
        output_root = session_base / _slug_with_digest(strategy_id) / run_id
        result_dir = output_root / "evaluation_results_v1"
        result_dir.mkdir(parents=True)
        family = "fixed_vsl" if strategy_id in FIXED_SPEEDS_KMH else strategy_id

        decisions = []
        intervals = []
        for index in range(1440):
            hour, minute = divmod(index, 60)
            speed = _action_for(strategy_id, index)
            action_index = VSL_ACTIONS_KMH.index(speed)
            decisions.append({
                "schema_version": 1,
                "run_id": run_id,
                "strategy_id": strategy_id,
                "strategy_family": family,
                "dataset_id": dataset_id,
                "hour_index": hour,
                "minute_index": minute,
                "dataset_row_index": index,
                "decision_index": index,
                "simulation_time_seconds": index * 60,
                "decision_time_seconds": index * 60,
                "selected_action_index": action_index,
                "selected_action_kmh": speed,
                "applied_vsl_kmh": speed,
            })
            intervals.append({
                "schema_version": 1,
                "run_id": run_id,
                "strategy_id": strategy_id,
                "strategy_family": family,
                "dataset_id": dataset_id,
                "hour_index": hour,
                "minute_index": minute,
                "dataset_row_index": index,
                "global_start_time_seconds": index * 60,
                "global_end_time_seconds": (index + 1) * 60,
                "session_start_time_seconds": minute * 60,
                "session_end_time_seconds": (minute + 1) * 60,
                "completed_vehicle_count": 12 + (index % 5),
                "completed_mean_speed_kmh": 80 + (index % 10),
                "completed_occupancy_raw": 0.25,
                "interval_average_halting": index % 3,
                "interval_maximum_halting": index % 4,
            })
        hourly = []
        for hour in range(24):
            hourly.append({
                "schema_version": 1,
                "run_id": run_id,
                "strategy_id": strategy_id,
                "strategy_family": family,
                "dataset_id": dataset_id,
                "hour_index": hour,
                "global_start_time_seconds": hour * 3600,
                "global_end_time_seconds": (hour + 1) * 3600,
                "completed_decisions": 60,
                "completed_intervals": 60,
                "completed_simulation_steps": 14400,
                "completed_duration_seconds": 3600,
                "mean_vehicle_count": 14,
                "mean_speed_kmh": 84.5,
                "mean_occupancy_raw": 0.25,
                "mean_halting": 1,
            })
        summary = _summary(strategy_id, run_id, dataset_id)
        (result_dir / "strategy_summary.json").write_text(
            json.dumps(summary, sort_keys=True), encoding="utf-8"
        )
        _write_csv(result_dir / "decision_events.csv", DECISION_COLUMNS, decisions)
        _write_csv(result_dir / "interval_observations.csv", INTERVAL_COLUMNS, intervals)
        _write_csv(result_dir / "hourly_summary.csv", HOURLY_COLUMNS, hourly)
        source_paths.extend(result_dir / name for name in (
            "strategy_summary.json", "decision_events.csv", "interval_observations.csv", "hourly_summary.csv"
        ))
        records.append({
            "strategy_id": strategy_id,
            "run_id": run_id,
            "output_root": str(output_root.resolve()),
            "preflight_status": "preflight_passed",
            "handoff_status": "completed",
            "policy_status": "completed" if strategy_id in DQN_STRATEGY_IDS else "not_applicable",
            "execution_status": "completed",
            "result_summary": summary,
            "fixed_speed_kmh": FIXED_SPEEDS_KMH.get(strategy_id),
            "checkpoint_path": None if strategy_id not in DQN_STRATEGY_IDS else str(root / "models" / f"{strategy_id}.pth"),
            "checkpoint_sha256": None if strategy_id not in DQN_STRATEGY_IDS else hashlib.sha256(strategy_id.encode()).hexdigest(),
        })

    dataset_hash = _canonical_config_hash(effective_dataset, "dataset_config")
    simulation_hash = _canonical_config_hash(sim_config, "simulation_config")
    manifest = {
        "schema_version": SUITE_SCHEMA_VERSION,
        "suite_id": suite_id,
        "suite_root": str(suite_root.resolve()),
        "project_root": str(root.resolve()),
        "suite_status": "completed",
        "suite_complete": True,
        "policy_verification_status": "completed",
        "expected_strategy_ids": list(EXPECTED_STRATEGY_IDS),
        "payload": {
            "path": str(payload_path.resolve()),
            "sha256": _sha(payload_path),
            "dataset_id": dataset_id,
            "dataset_config_sha256": dataset_hash,
            "simulation_config_sha256": simulation_hash,
        },
        "effective_dataset_config": effective_dataset,
        "simulation_config": sim_config,
        "network_config": {"sumocfg": str(sumocfg_path.resolve())},
        "sumocfg_path": str(sumocfg_path.resolve()),
        "demand_flow_selection": {"mode": "original", "path": str(flow_path.resolve()), "sha256": flow_hash},
        "flow_file_override": None,
        "simulation_input_provenance": [
            {"path": str(flow_path.resolve()), "sha256": flow_hash},
            {"path": str(sumocfg_path.resolve()), "sha256": _sha(sumocfg_path)},
        ],
        "sumo_seed": sim_config["random_seed"],
        "ramp_flow_solver_seed": 4721,
        "schedule": {
            "hours": 24,
            "step_length_seconds": 0.25,
            "decision_interval_seconds": 60,
            "demand_interval_count": 1440,
            "steps_per_interval": 240,
            "total_steps": 345600,
            "duration_seconds": 86400,
        },
        "session_output_base": str(session_base.resolve()),
        "strategies": records,
    }
    manifest_path = suite_root / "suite_manifest.json"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    source_paths.append(manifest_path)
    return manifest_path, manifest, source_paths


def _v2_approval_fixture(root: Path):
    project_root = root.resolve()
    strategies = []
    assignments = {}
    for strategy_id in EXPECTED_STRATEGY_IDS:
        record = {"strategy_id": strategy_id}
        if strategy_id in DQN_STRATEGY_IDS:
            checkpoint = project_root / "checkpoints" / f"{strategy_id}.pth"
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            checkpoint.write_bytes(strategy_id.encode("utf-8"))
            digest = _sha(checkpoint)
            seed = 42
            record.update({"checkpoint_path": str(checkpoint), "checkpoint_sha256": digest,
                           "checkpoint_seed": seed})
            assignments[strategy_id] = {"checkpoint_path": str(checkpoint),
                                        "checkpoint_sha256": digest, "checkpoint_seed": seed}
        strategies.append(record)
    common = {"decision_status": "approved", "approver": "fixture-owner",
              "approval_date": "2026-11-23", "reference": "fixture-decision"}
    manifest = {
        "operational_metadata_version": 2,
        "project_root": str(project_root),
        "simulation_config": {"random_seed": 1},
        "sumo_seed": 1,
        "ramp_flow_solver_seed": 2,
        "seed_policy": {
            "sumo_seed_reset_each_hour": True,
            "ramp_flow_rng_independence_policy": "independent_generator_per_strategy_same_seed",
            "replication_policy": {"mode": "single_paired_seed", "replication_count": 1},
        },
        "demand_flow_selection": {"sha256": "a" * 64},
        "strategies": strategies,
        "approval_metadata": {
            "demand": {**common, "approved_configuration_sha256": "a" * 64},
            "checkpoints": {**common, "approved_assignments": assignments},
            "seed_policy": {**common, "sumo_seed": 1, "ramp_flow_solver_seed": 2,
                             "sumo_seed_reset_each_hour": True,
                             "ramp_flow_rng_independence_policy": "independent_generator_per_strategy_same_seed",
                             "replication_policy": {"mode": "single_paired_seed", "replication_count": 1}},
        },
    }
    return manifest, strategies, assignments


class EvaluationSuiteAggregatorTests(unittest.TestCase):
    def test_operational_v2_requires_approval_block_and_valid_structure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest, strategies, _ = _v2_approval_fixture(root)
            self.assertTrue(aggregator._has_operational_v2_metadata(manifest, strategies))
            aggregator._validate_v2_approvals(manifest, strategies, "a" * 64)
            missing = dict(manifest)
            missing.pop("approval_metadata")
            with self.assertRaises(aggregator.EvaluationSuiteAggregationError):
                aggregator._validate_v2_approvals(missing, strategies, "a" * 64)
            for invalid in (None, "approved", {}):
                broken = dict(manifest)
                broken["approval_metadata"] = invalid
                with self.assertRaises(aggregator.EvaluationSuiteAggregationError):
                    aggregator._validate_v2_approvals(broken, strategies, "a" * 64)

    def test_genuine_legacy_manifest_remains_compatible_but_v2_downgrade_is_rejected(self):
        legacy_strategies = [{"strategy_id": sid} for sid in EXPECTED_STRATEGY_IDS]
        self.assertFalse(aggregator._has_operational_v2_metadata(
            {"schema_version": SUITE_SCHEMA_VERSION}, legacy_strategies
        ))
        with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "omits operational_metadata_version"):
            aggregator._has_operational_v2_metadata(
                {"approval_metadata": None}, legacy_strategies
            )

    def test_aggregator_json_reader_rejects_duplicate_assignment_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "duplicate.json"
            path.write_text('{"approved_assignments":{"original":{},"original":{}}}', encoding="utf-8")
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "Duplicate JSON object key"):
                aggregator._read_json(path, "fixture")

    def test_v2_checkpoint_approval_path_hash_and_seed_must_match(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest, strategies, assignments = _v2_approval_fixture(Path(temp))
            first = next(iter(DQN_STRATEGY_IDS))
            original = assignments[first]
            bad_cases = (
                {**original, "checkpoint_path": str(Path(temp) / "other.pth")},
                {**original, "checkpoint_sha256": "b" * 64},
                {**original, "checkpoint_seed": 43},
            )
            for bad in bad_cases:
                altered = dict(assignments)
                altered[first] = bad
                block = dict(manifest["approval_metadata"])
                block["checkpoints"] = {**block["checkpoints"], "approved_assignments": altered}
                changed = dict(manifest)
                changed["approval_metadata"] = block
                with self.assertRaises(aggregator.EvaluationSuiteAggregationError):
                    aggregator._validate_v2_approvals(changed, strategies, "a" * 64)

    def test_v2_checkpoint_file_hash_is_rechecked_against_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest, strategies, assignments = _v2_approval_fixture(Path(temp))
            first = next(iter(DQN_STRATEGY_IDS))
            checkpoint = Path(assignments[first]["checkpoint_path"])
            checkpoint.write_bytes(b"changed after approval")
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "file is missing or its SHA-256 differs"):
                aggregator._validate_v2_approvals(manifest, strategies, "a" * 64)

    def test_v2_checkpoint_approval_rejects_missing_unexpected_and_duplicate_assignments(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest, strategies, assignments = _v2_approval_fixture(Path(temp))
            cases = []
            missing = dict(assignments)
            missing.pop(next(iter(DQN_STRATEGY_IDS)))
            cases.append(missing)
            unexpected = dict(assignments)
            unexpected["extra_controller"] = {}
            cases.append(unexpected)
            duplicate = dict(assignments)
            duplicate_ids = list(DQN_STRATEGY_IDS)
            duplicate[duplicate_ids[1]] = dict(duplicate[duplicate_ids[0]])
            cases.append(duplicate)
            for invalid_assignments in cases:
                block = dict(manifest["approval_metadata"])
                block["checkpoints"] = {**block["checkpoints"], "approved_assignments": invalid_assignments}
                changed = dict(manifest)
                changed["approval_metadata"] = block
                with self.assertRaises(aggregator.EvaluationSuiteAggregationError):
                    aggregator._validate_v2_approvals(changed, strategies, "a" * 64)

    def test_v2_seed_and_replication_metadata_reject_boolean_values(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest, strategies, _ = _v2_approval_fixture(Path(temp))
            for field, value in (("sumo_seed", True), ("ramp_flow_solver_seed", True)):
                changed = dict(manifest)
                block = dict(manifest["approval_metadata"])
                seed_approval = dict(block["seed_policy"])
                seed_approval[field] = value
                block["seed_policy"] = seed_approval
                changed["approval_metadata"] = block
                with self.assertRaises(aggregator.EvaluationSuiteAggregationError):
                    aggregator._validate_v2_approvals(changed, strategies, "a" * 64)
            changed = dict(manifest)
            block = dict(manifest["approval_metadata"])
            seed_approval = dict(block["seed_policy"])
            seed_approval["replication_policy"] = {"mode": "single_paired_seed", "replication_count": True}
            block["seed_policy"] = seed_approval
            changed["approval_metadata"] = block
            policy = dict(manifest["seed_policy"])
            policy["replication_policy"] = dict(seed_approval["replication_policy"])
            changed["seed_policy"] = policy
            with self.assertRaises(aggregator.EvaluationSuiteAggregationError):
                aggregator._validate_v2_approvals(changed, strategies, "a" * 64)

    def test_integer_validator_rejects_boolean_and_fractional_values(self):
        for value in (True, 1.0, "1.0", -1):
            with self.assertRaises(aggregator.EvaluationSuiteAggregationError):
                aggregator._integer(value, "count")
        self.assertEqual(aggregator._integer("1", "count"), 1)

    def test_aggregates_exact_suite_and_action_percentages_without_mutating_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, manifest, source_paths = _fixture(Path(temp))
            before = {path: _sha(path) for path in source_paths}
            output = aggregator.aggregate_evaluation_suite(manifest_path)
            self.assertEqual(output.name, aggregator.COMPARISON_DIRECTORY_NAME)
            self.assertEqual(len(_read_csv_rows(output / "comparison.csv")), 8)
            action_rows = _read_csv_rows(output / "action_distribution.csv")
            self.assertEqual(len(action_rows), 8 * len(VSL_ACTIONS_KMH))
            original_actions = [row for row in action_rows if row["strategy_id"] == "original"]
            self.assertEqual([int(row["decision_count"]) for row in original_actions], [360] * 4)
            self.assertTrue(all(float(row["decision_percentage"]) == 25.0 for row in original_actions))
            self.assertTrue(all(int(row["total_decisions"]) == 1440 for row in action_rows))
            for strategy_id in EXPECTED_STRATEGY_IDS:
                strategy_actions = [row for row in action_rows if row["strategy_id"] == strategy_id]
                self.assertEqual(sum(int(row["decision_count"]) for row in strategy_actions), 1440)
                self.assertAlmostEqual(sum(float(row["decision_percentage"]) for row in strategy_actions), 100.0)
            metric_rows = _read_csv_rows(output / "metrics.csv")
            self.assertFalse(any("reward" in row["metric_name"].casefold() for row in metric_rows))
            self.assertTrue(all(row["cross_family_comparable"] == "True" for row in metric_rows))
            self.assertEqual(before, {path: _sha(path) for path in source_paths})

    def test_missing_strategy_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, manifest, _ = _fixture(Path(temp))
            manifest["strategies"].pop()
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "exactly once"):
                aggregator.aggregate_evaluation_suite(path)

    def test_duplicate_strategy_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, manifest, _ = _fixture(Path(temp))
            manifest["strategies"][1] = dict(manifest["strategies"][0])
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "exactly once"):
                aggregator.aggregate_evaluation_suite(path)

    def test_failed_strategy_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, manifest, _ = _fixture(Path(temp))
            manifest["strategies"][3]["execution_status"] = "failed"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "not completed"):
                aggregator.aggregate_evaluation_suite(path)

    def test_payload_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, manifest, _ = _fixture(Path(temp))
            manifest["payload"]["sha256"] = "f" * 64
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "content hash"):
                aggregator.aggregate_evaluation_suite(path)

    def test_configuration_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, manifest, _ = _fixture(Path(temp))
            manifest["payload"]["simulation_config_sha256"] = "b" * 64
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "simulation_config_sha256"):
                aggregator.aggregate_evaluation_suite(path)

    def test_incomplete_simulation_coverage_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, manifest, _ = _fixture(Path(temp))
            sid = "original"
            run_id = manifest["strategies"][0]["run_id"]
            out = Path(manifest["strategies"][0]["output_root"]) / "evaluation_results_v1"
            rows = _read_csv_rows(out / "decision_events.csv")
            _write_csv(out / "decision_events.csv", DECISION_COLUMNS, rows[:-1])
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "1,440 decision"):
                aggregator.aggregate_evaluation_suite(path)

    def test_invalid_summary_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, manifest, _ = _fixture(Path(temp))
            record = manifest["strategies"][0]
            result_path = Path(record["output_root"]) / "evaluation_results_v1" / "strategy_summary.json"
            summary = json.loads(result_path.read_text(encoding="utf-8"))
            summary["schema_version"] = 99
            result_path.write_text(json.dumps(summary), encoding="utf-8")
            record["result_summary"] = summary
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "schema_version"):
                aggregator.aggregate_evaluation_suite(path)

    def test_action_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, manifest, _ = _fixture(Path(temp))
            out = Path(manifest["strategies"][0]["output_root"]) / "evaluation_results_v1" / "decision_events.csv"
            rows = _read_csv_rows(out)
            rows[0]["selected_action_kmh"] = "120"
            _write_csv(out, DECISION_COLUMNS, rows)
            with self.assertRaisesRegex(aggregator.EvaluationSuiteAggregationError, "do not match action index"):
                aggregator.aggregate_evaluation_suite(path)

    def test_existing_comparison_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            path, _, _ = _fixture(Path(temp))
            collision = path.parent / aggregator.COMPARISON_DIRECTORY_NAME
            collision.mkdir()
            marker = collision / "preserve.txt"
            marker.write_text("historical", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                aggregator.aggregate_evaluation_suite(path)
            self.assertEqual(marker.read_text(encoding="utf-8"), "historical")


if __name__ == "__main__":
    unittest.main()
