"""Isolated SimulationRunner tests; subprocess execution is always mocked."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from prepared_dataset_io import write_prepared_dataset
from dataset_registry import DatasetRegistry
from simulation_runner import SimulationRunner


class SimulationRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.script = self.root / "dummy_simulation.py"
        self.script.write_text("# never executed by these tests\n", encoding="utf-8")
        self.payload_dir = self.root / "payloads"
        self.records = {"Detector_A": [[10, 80, 2, 60]]}
        self.labels = ["2022-03-24-00-00"]
        self.source_path = self.root / "dataset.xlsx"
        self.source_path.write_bytes(b"synthetic workbook")
        self.dataset_config = {"file_path": str(self.source_path.resolve())}
        self.simulation_config = {"simulation_duration_hours": 1}
        self.dataset_id = DatasetRegistry.identify_dataset(
            self.dataset_config
        )["dataset_id"]
        self.payload_path = write_prepared_dataset(
            self.records,
            self.labels,
            self.payload_dir,
            self.dataset_config,
            self.simulation_config,
            dataset_id=self.dataset_id,
        )
        self.output_dir = self.root / "simulation_outputs"
        self.output_dir.mkdir()
        self.runner = SimulationRunner(self.script)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_payload_object(self, payload, name="custom.json"):
        path = self.root / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def _payload_object(self):
        return json.loads(self.payload_path.read_text(encoding="utf-8"))

    def test_standalone_command_without_payload_is_unchanged(self):
        command = self.runner.build_command()
        self.assertEqual(command, [sys.executable, str(self.script)])

    def test_valid_payload_is_added_as_separate_command_arguments(self):
        command = self.runner.build_command(
            self.payload_path, self.output_dir,
            dataset_config=self.dataset_config,
            simulation_config=self.simulation_config,
        )
        self.assertEqual(command[-4], "--prepared-dataset")
        self.assertEqual(command[-3], str(self.payload_path.resolve()))
        self.assertEqual(command[-2], "--output-dir")
        self.assertEqual(command[-1], str(self.output_dir.resolve()))
        self.assertNotIn(self.payload_path.read_text(encoding="utf-8"), command)

    def test_missing_payload_is_rejected(self):
        missing = self.root / "missing.json"
        with self.assertRaisesRegex(FileNotFoundError, "does not exist"):
            self.runner.build_command(
                missing, self.output_dir,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )

    def test_malformed_json_payload_is_rejected(self):
        malformed = self.root / "malformed.json"
        malformed.write_text('{"schema_version": 1,', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid prepared dataset payload"):
            self.runner.build_command(
                malformed, self.output_dir,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )

    def test_unsupported_schema_version_is_rejected(self):
        payload = self._payload_object()
        payload["schema_version"] = 99
        unsupported = self._write_payload_object(payload, "unsupported.json")
        with self.assertRaisesRegex(ValueError, "Unsupported.*schema_version"):
            self.runner.build_command(
                unsupported, self.output_dir,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )

    def test_invalid_payload_structure_is_rejected(self):
        payload = self._payload_object()
        del payload["reporting_labels"]
        invalid = self._write_payload_object(payload, "invalid-structure.json")
        with self.assertRaisesRegex(ValueError, "missing keys.*reporting_labels"):
            self.runner.build_command(
                invalid, self.output_dir,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )

    def test_payload_directory_is_rejected_as_non_regular_file(self):
        with self.assertRaisesRegex(ValueError, "not a regular file"):
            self.runner.build_command(
                self.payload_dir, self.output_dir,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )

    def test_execution_is_disabled_by_default(self):
        with patch("simulation_runner.subprocess.run") as subprocess_run:
            with self.assertRaises(PermissionError):
                self.runner.run()
        subprocess_run.assert_not_called()

    def test_explicit_false_never_launches_subprocess(self):
        with patch("simulation_runner.subprocess.run") as subprocess_run:
            with self.assertRaises(PermissionError):
                self.runner.run(
                    allow_execution=False, prepared_dataset_path=self.payload_path,
                    output_dir=self.output_dir, dataset_config=self.dataset_config,
                    simulation_config=self.simulation_config,
                )
        subprocess_run.assert_not_called()

    def test_authorized_run_uses_expected_command_with_mocked_subprocess(self):
        completed = Mock(returncode=0)
        with patch("simulation_runner.subprocess.run", return_value=completed) as subprocess_run:
            result = self.runner.run(
                allow_execution=True,
                prepared_dataset_path=self.payload_path,
                output_dir=self.output_dir,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )

        self.assertEqual(result, 0)
        command = subprocess_run.call_args.args[0]
        self.assertEqual(command[0], sys.executable)
        self.assertEqual(command[1], str(self.script))
        self.assertEqual(command[2], "--prepared-dataset")
        self.assertEqual(command[3], str(self.payload_path.resolve()))
        self.assertEqual(command[4], "--output-dir")
        self.assertEqual(command[5], str(self.output_dir.resolve()))
        self.assertIs(subprocess_run.call_args.kwargs["check"], False)
        self.assertEqual(subprocess_run.call_args.kwargs["cwd"], str(self.root))

    def test_payload_mode_requires_an_existing_empty_output_directory(self):
        with self.assertRaisesRegex(ValueError, "requires --output-dir"):
            self.runner.build_command(
                self.payload_path,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )
        missing = self.root / "missing-output"
        with self.assertRaisesRegex(ValueError, "does not exist"):
            self.runner.build_command(
                self.payload_path, missing,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )

    def test_existing_output_directory_collision_is_rejected_without_overwrite(self):
        (self.output_dir / "historic.txt").write_text("preserve", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not empty"):
            self.runner.build_command(
                self.payload_path, self.output_dir,
                dataset_config=self.dataset_config,
                simulation_config=self.simulation_config,
            )
        self.assertEqual(
            (self.output_dir / "historic.txt").read_text(encoding="utf-8"), "preserve"
        )


if __name__ == "__main__":
    unittest.main()
