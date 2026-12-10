"""Safe tests for pipeline-to-runner payload integration; no pipeline import."""

import ast
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pipeline_dataset_handoff import complete_validated_dataset
from pipeline_simulation_integration import run_simulation_from_payload
from prepared_dataset_io import write_prepared_dataset
from dataset_registry import DatasetRegistry
from simulation_runner import SimulationRunner


PROJECT_DIR = Path(__file__).resolve().parent
PIPELINE_PATH = PROJECT_DIR / "run_pipeline.py"


def _pipeline_tree():
    return ast.parse(PIPELINE_PATH.read_text(encoding="utf-8"))


def _main_node():
    return next(
        node for node in _pipeline_tree().body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    )


class PipelineSimulationIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.output_dir = self.root / "simulation_outputs"
        self.output_dir.mkdir()
        self.dataset_config = {
            "file_path": str((self.root / "traffic.xlsx").resolve()),
            "column_mapping": {"carFlows": "cf"},
            "detector_mapping": {"source": "Detector_A"},
        }
        Path(self.dataset_config["file_path"]).write_bytes(b"synthetic workbook")
        self.dataset_id = DatasetRegistry.identify_dataset(
            self.dataset_config
        )["dataset_id"]
        self.simulation_config = {"simulation_duration_hours": 1}
        self.records = {"Detector_A": [[10, 80, 2, 60]]}
        self.labels = ["2022-03-24-00-00"]
        self.payload_path = write_prepared_dataset(
            self.records, self.labels, self.root / "payloads",
            self.dataset_config, self.simulation_config,
            dataset_id=self.dataset_id,
        )
        self.script = self.root / "dummy_simulation.py"
        self.script.write_text("# never executed\n", encoding="utf-8")
        self.runner = Mock()
        self.runner.run.return_value = 0
        self.runner_factory = Mock(return_value=self.runner)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run(self, **overrides):
        values = {
            "payload_path": self.payload_path,
            "dataset_config": self.dataset_config,
            "simulation_config": self.simulation_config,
            "allow_execution": True,
            "runner_factory": self.runner_factory,
            "simulation_script": self.script,
            "output_dir": self.output_dir,
        }
        values.update(overrides)
        return run_simulation_from_payload(**values)

    def test_exact_exported_path_reaches_runner(self):
        result = self._run()
        self.assertEqual(result["status"], "SIMULATION_COMPLETED")
        self.runner_factory.assert_called_once_with(self.script)
        self.runner.run.assert_called_once_with(
            allow_execution=True,
            prepared_dataset_path=self.payload_path,
            output_dir=self.output_dir.resolve(),
            dataset_config=self.dataset_config,
            simulation_config=self.simulation_config,
        )

    def test_dataset_configuration_hash_mismatch_prevents_runner(self):
        changed_config = dict(self.dataset_config, detector_mapping={"source": "Other"})
        result = self._run(dataset_config=changed_config)
        self.assertEqual(result["status"], "CONFIGURATION_HASH_MISMATCH")
        self.assertIn("dataset_config_sha256", result["error"])
        self.runner_factory.assert_not_called()
        self.runner.run.assert_not_called()

    def test_simulation_configuration_hash_mismatch_prevents_runner(self):
        changed_config = dict(self.simulation_config, simulation_duration_hours=2)
        result = self._run(simulation_config=changed_config)
        self.assertEqual(result["status"], "CONFIGURATION_HASH_MISMATCH")
        self.assertIn("simulation_config_sha256", result["error"])
        self.runner_factory.assert_not_called()
        self.runner.run.assert_not_called()

    def test_missing_payload_prevents_runner(self):
        missing = self.root / "missing.json"
        result = self._run(payload_path=missing)
        self.assertEqual(result["status"], "PAYLOAD_MISSING")
        self.runner_factory.assert_not_called()
        self.runner.run.assert_not_called()

    def test_missing_or_nonempty_output_directory_prevents_runner(self):
        result = self._run(output_dir=None)
        self.assertEqual(result["status"], "OUTPUT_DIRECTORY_MISSING")
        self.runner_factory.assert_not_called()
        (self.output_dir / "old.txt").write_text("keep", encoding="utf-8")
        result = self._run()
        self.assertEqual(result["status"], "OUTPUT_DIRECTORY_NOT_EMPTY")
        self.runner_factory.assert_not_called()

    def test_execution_disabled_does_not_construct_runner_or_launch_subprocess(self):
        with patch("simulation_runner.subprocess.run") as subprocess_run:
            result = self._run(allow_execution=False)
        self.assertEqual(result["status"], "SKIPPED_DISABLED")
        self.runner_factory.assert_not_called()
        subprocess_run.assert_not_called()

    def test_explicit_invalid_payload_does_not_fall_back_or_invoke_runner(self):
        invalid_payload = self.root / "invalid.json"
        invalid_payload.write_text("{bad json", encoding="utf-8")
        result = self._run(payload_path=invalid_payload)
        self.assertEqual(result["status"], "PAYLOAD_INVALID")
        self.runner_factory.assert_not_called()
        self.runner.run.assert_not_called()

    def test_pipeline_export_failure_still_stops_before_registration(self):
        registry = Mock()
        dataset_info = {"dataset_id": "dataset-id-1"}
        with patch(
            "pipeline_dataset_handoff.write_prepared_dataset",
            side_effect=OSError("export failed"),
        ):
            result = complete_validated_dataset(
                registry, dataset_info, {"can_proceed": True}, self.records,
                self.labels, self.dataset_config, self.simulation_config,
                True, self.root / "handoff",
            )
        self.assertEqual(result["status"], "EXPORT_FAILED")
        registry.register_dataset.assert_not_called()

    def test_standalone_runner_command_remains_compatible(self):
        command = SimulationRunner(self.script).build_command()
        self.assertEqual(command[-1], str(self.script))
        self.assertNotIn("--prepared-dataset", command)

    def test_pipeline_prepares_once_and_passes_exported_path(self):
        main = _main_node()
        calls = [node for node in ast.walk(main) if isinstance(node, ast.Call)]
        named_calls = [
            node.func.id for node in calls if isinstance(node.func, ast.Name)
        ]
        self.assertEqual(named_calls.count("prepare_dataset"), 1)
        self.assertEqual(named_calls.count("complete_validated_dataset"), 1)
        self.assertEqual(named_calls.count("run_simulation_from_payload"), 1)
        self.assertNotIn("GenericDatasetManager", named_calls)
        self.assertNotIn("SUMODataAdapter", named_calls)

        simulation_call = next(
            node for node in calls
            if isinstance(node.func, ast.Name)
            and node.func.id == "run_simulation_from_payload"
        )
        payload_argument = next(
            keyword.value for keyword in simulation_call.keywords
            if keyword.arg == "payload_path"
        )
        self.assertIsInstance(payload_argument, ast.Subscript)
        self.assertIsInstance(payload_argument.value, ast.Name)
        self.assertEqual(payload_argument.value.id, "completion")
        self.assertEqual(payload_argument.slice.value, "payload_path")
        output_argument = next(
            keyword.value for keyword in simulation_call.keywords
            if keyword.arg == "output_dir"
        )
        self.assertIsInstance(output_argument, ast.Subscript)
        self.assertEqual(output_argument.slice.value, "simulation_output_dir")

    def test_all_pipeline_execution_and_regeneration_flags_default_false(self):
        expected = {
            "ALLOW_PREPARED_DATASET_EXPORT",
            "ALLOW_PIPELINE_EXECUTION",
            "ALLOW_EVALUATION_REGENERATION",
            "ALLOW_LEGACY_REPORT_REGENERATION",
            "ALLOW_GENERIC_REPORT_GENERATION",
        }
        assignments = {}
        for node in _pipeline_tree().body:
            if not isinstance(node, ast.Assign) or len(node.targets) != 1:
                continue
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in expected:
                assignments[target.id] = node.value
        self.assertEqual(set(assignments), expected)
        self.assertTrue(all(
            isinstance(value, ast.Constant) and value.value is False
            for value in assignments.values()
        ))

    def test_pipeline_execution_gate_returns_before_runner_call_when_disabled(self):
        main = _main_node()
        gate = next(
            node for node in ast.walk(main)
            if isinstance(node, ast.If)
            and any(
                isinstance(name, ast.Name)
                and name.id == "ALLOW_PIPELINE_EXECUTION"
                for name in ast.walk(node.test)
            )
        )
        runner_call = next(
            node for node in ast.walk(main)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "run_simulation_from_payload"
        )
        self.assertLess(gate.lineno, runner_call.lineno)
        self.assertTrue(any(isinstance(node, ast.Return) for node in gate.body))

    def test_successful_execution_footer_does_not_report_simulation_as_skipped(self):
        source = PIPELINE_PATH.read_text(encoding="utf-8")
        self.assertIn('print("SUMO simulation launched: YES")', source)
        self.assertIn('print("DQN training launched: YES")', source)
        self.assertNotIn('print("SUMO simulation launched: NO")', source)
        self.assertNotIn('print("DQN training launched: NO")', source)


if __name__ == "__main__":
    unittest.main()
