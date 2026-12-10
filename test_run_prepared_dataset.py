"""Isolated tests for prepared-payload runner preflight; never launch a process."""

import hashlib
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from prepared_dataset_io import write_prepared_dataset
from dataset_registry import DatasetRegistry
from run_prepared_dataset import (
    ALLOW_PREPARED_SIMULATION_EXECUTION,
    DEFAULT_PREPARED_DATASET,
    load_effective_configurations,
    plan_unique_output_paths,
    run_prepared_dataset,
    validate_payload_provenance,
)
from simulation_runner import SimulationRunner


PROJECT_DIR = Path(__file__).resolve().parent
FAILED_RUN_DIR = (
    PROJECT_DIR
    / "prepared_dataset_runs"
    / "600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0"
)


class SpyRunner:
    instances = []

    def __init__(self, script_name, *, allow_execution=False):
        self.script_name = Path(script_name)
        self.allow_execution = allow_execution
        self.build_calls = []
        self.run_calls = []
        self.__class__.instances.append(self)

    def build_command(
        self, prepared_dataset_path=None, output_dir=None,
        *, allow_not_created_output_dir=False, dataset_config=None,
        simulation_config=None
    ):
        self.build_calls.append((
            prepared_dataset_path, output_dir, allow_not_created_output_dir,
            dataset_config, simulation_config,
        ))
        return [
            sys.executable,
            str(self.script_name),
            "--prepared-dataset",
            str(prepared_dataset_path),
            "--output-dir",
            str(output_dir),
        ]

    def run(self, **kwargs):
        self.run_calls.append(kwargs)
        raise AssertionError("run() must not be called in default-deny tests")


class RunPreparedDatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.runs_root = self.root / "prepared_dataset_runs"
        self.runs_root.mkdir()
        workbook = self.root / "workbook.xlsx"
        workbook.write_bytes(b"temporary workbook fixture")
        self.dataset_config = {
            "file_path": str(workbook.resolve()),
            "timestamp_column": "timestamp",
            "column_mapping": {
                "carFlows": "carFlows",
                "carSpeeds": "carSpeeds",
                "truckFlows": "truckFlows",
                "truckSpeeds": "truckSpeeds",
            },
            "detector_mapping": {},
            "flow_unit": "vehicles/hour",
            "speed_unit": "km/h",
        }
        dataset_id = DatasetRegistry.identify_dataset(
            self.dataset_config
        )["dataset_id"]
        self.simulation_config = {"simulation_duration_hours": 1}
        self.records = {"Detector_A": [[120, 80, 12, 60]]}
        self.labels = ["2022-03-24-00-00"]
        self.payload_dir = self.root / "payloads"
        self.payload_path = write_prepared_dataset(
            self.records,
            self.labels,
            self.payload_dir,
            self.dataset_config,
            self.simulation_config,
            dataset_id=dataset_id,
        )
        SpyRunner.instances.clear()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _read_payload(self):
        return json.loads(self.payload_path.read_text(encoding="utf-8"))

    def _write_payload(self, payload, name):
        path = self.root / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_existing_payload_matches_effective_configuration_hashes(self):
        self.assertTrue(DEFAULT_PREPARED_DATASET.is_file())
        dataset_config, simulation_config = load_effective_configurations()
        path, records, labels, metadata = validate_payload_provenance(
            DEFAULT_PREPARED_DATASET, dataset_config, simulation_config
        )
        self.assertEqual(path, DEFAULT_PREPARED_DATASET.resolve())
        self.assertEqual(len(records), 14)
        self.assertEqual({len(rows) for rows in records.values()}, {1441})
        self.assertEqual(len(labels), 24)
        self.assertEqual(metadata["dataset_id"], "600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93")

    def test_dataset_hash_mismatch_is_rejected(self):
        config = dict(self.dataset_config)
        config["speed_unit"] = "m/s"
        with self.assertRaisesRegex(ValueError, "dataset_config_sha256 mismatch"):
            validate_payload_provenance(self.payload_path, config, self.simulation_config)

    def test_simulation_hash_mismatch_is_rejected(self):
        config = dict(self.simulation_config)
        config["simulation_duration_hours"] = 2
        with self.assertRaisesRegex(ValueError, "simulation_config_sha256 mismatch"):
            validate_payload_provenance(self.payload_path, self.dataset_config, config)

    def test_missing_payload_is_rejected(self):
        with self.assertRaisesRegex(FileNotFoundError, "does not exist"):
            validate_payload_provenance(
                self.root / "missing.json", self.dataset_config, self.simulation_config
            )

    def test_malformed_payload_is_rejected(self):
        malformed = self.root / "malformed.json"
        malformed.write_text('{"schema_version":1,', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid prepared dataset payload"):
            validate_payload_provenance(
                malformed, self.dataset_config, self.simulation_config
            )

    def test_default_deny_constructs_command_without_creating_output(self):
        self.assertIs(ALLOW_PREPARED_SIMULATION_EXECUTION, False)
        fixed_uuid = uuid.UUID(int=1)
        result = run_prepared_dataset(
            self.payload_path,
            dataset_config=self.dataset_config,
            simulation_config=self.simulation_config,
            runner_factory=SpyRunner,
            runs_root=self.runs_root,
            uuid_factory=lambda: fixed_uuid,
        )
        runner = SpyRunner.instances[-1]
        self.assertEqual(result["status"], "EXECUTION_DISABLED")
        self.assertIs(runner.allow_execution, False)
        self.assertEqual(len(runner.build_calls), 1)
        self.assertEqual(runner.build_calls[0][0], self.payload_path.resolve())
        self.assertTrue(runner.build_calls[0][2])
        self.assertEqual(runner.run_calls, [])
        self.assertFalse(result["run_directory"].exists())
        self.assertFalse(result["output_directory"].exists())

    def test_no_subprocess_call_during_preflight(self):
        with patch("simulation_runner.subprocess.run") as subprocess_run:
            result = run_prepared_dataset(
                self.payload_path,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
                runner_factory=SimulationRunner,
                runs_root=self.runs_root,
                uuid_factory=lambda: uuid.UUID(int=2),
            )
        self.assertEqual(result["status"], "EXECUTION_DISABLED")
        subprocess_run.assert_not_called()

    def test_exact_existing_payload_path_is_passed_to_runner(self):
        result = run_prepared_dataset(
            DEFAULT_PREPARED_DATASET,
            dataset_config=load_effective_configurations()[0],
            simulation_config=load_effective_configurations()[1],
            runner_factory=SpyRunner,
            runs_root=self.runs_root,
            uuid_factory=lambda: uuid.UUID(int=3),
        )
        runner = SpyRunner.instances[-1]
        self.assertEqual(result["payload_path"], DEFAULT_PREPARED_DATASET.resolve())
        self.assertEqual(runner.build_calls[0][0], DEFAULT_PREPARED_DATASET.resolve())
        self.assertEqual(runner.run_calls, [])

    def test_unique_output_directory_naming_uses_dataset_id_and_uuid(self):
        run_dir, output_dir = plan_unique_output_paths(
            "b" * 64, self.runs_root, lambda: uuid.UUID(int=4)
        )
        self.assertEqual(run_dir.name, f"{'b' * 64}_{uuid.UUID(int=4).hex}")
        self.assertEqual(output_dir, run_dir / "simulation_outputs")
        self.assertFalse(run_dir.exists())
        self.assertFalse(output_dir.exists())

    def test_run_directory_collision_is_rejected_without_reuse(self):
        run_id = f"{'c' * 64}_{uuid.UUID(int=5).hex}"
        existing = self.runs_root / run_id
        existing.mkdir()
        marker = existing / "preserve.txt"
        marker.write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(FileExistsError, "already exists"):
            plan_unique_output_paths("c" * 64, self.runs_root, lambda: uuid.UUID(int=5))
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_previous_failed_run_remains_untouched(self):
        self.assertTrue(FAILED_RUN_DIR.is_dir())
        before = {
            path.relative_to(FAILED_RUN_DIR): hashlib.sha256(path.read_bytes()).digest()
            for path in FAILED_RUN_DIR.rglob("*") if path.is_file()
        }
        dataset_config, simulation_config = load_effective_configurations()
        result = run_prepared_dataset(
            DEFAULT_PREPARED_DATASET,
            dataset_config=dataset_config,
            simulation_config=simulation_config,
            runner_factory=SpyRunner,
            runs_root=self.runs_root,
            uuid_factory=lambda: uuid.UUID(int=6),
        )
        after = {
            path.relative_to(FAILED_RUN_DIR): hashlib.sha256(path.read_bytes()).digest()
            for path in FAILED_RUN_DIR.rglob("*") if path.is_file()
        }
        self.assertEqual(result["status"], "EXECUTION_DISABLED")
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
