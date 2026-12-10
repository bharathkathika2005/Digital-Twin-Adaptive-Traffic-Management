"""Isolated tests for pipeline handoff ordering without importing run_pipeline."""

import ast
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pipeline_dataset_handoff import complete_validated_dataset
from prepared_dataset_io import write_prepared_dataset


PROJECT_DIR = Path(__file__).resolve().parent
PIPELINE_PATH = PROJECT_DIR / "run_pipeline.py"


def _pipeline_tree():
    return ast.parse(PIPELINE_PATH.read_text(encoding="utf-8"))


def _find_function(tree, name):
    return next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )


class PipelineDatasetHandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.records = {
            "Detector_A": [[10.0, 80.0, 2.0, 60.0]],
            "Detector_B": [[11.0, 81.0, 3.0, 61.0]],
        }
        self.labels = [f"2022-03-24-{hour:02d}-00" for hour in range(24)]
        self.dataset_config = {
            "file_path": "input.xlsx",
            "column_mapping": {"carFlows": "cf", "carSpeeds": "cs"},
        }
        self.simulation_config = {"simulation_duration_hours": 24}
        self.dataset_info = {
            "dataset_id": "a" * 64,
            "file_hash": "b" * 64,
            "config_hash": "c" * 64,
            "file_name": "input.xlsx",
            "file_path": "input.xlsx",
        }
        self.registry = Mock()
        self.report = {"can_proceed": True, "overall_status": "ACCEPTED"}
        self.export_root = self.root / "prepared_dataset_runs"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_valid_prepared_data_and_separate_labels_reach_writer(self):
        with patch(
            "pipeline_dataset_handoff.write_prepared_dataset",
            wraps=write_prepared_dataset,
        ) as writer:
            result = complete_validated_dataset(
                self.registry, self.dataset_info, self.report, self.records,
                self.labels, self.dataset_config, self.simulation_config,
                True, self.export_root,
            )

        self.assertEqual(result["status"], "REGISTERED")
        self.assertIs(writer.call_args.args[0], self.records)
        self.assertIs(writer.call_args.args[1], self.labels)
        self.assertIs(writer.call_args.args[3], self.dataset_config)
        self.assertIs(writer.call_args.args[4], self.simulation_config)
        self.assertEqual(len(json.loads(Path(result["payload_path"]).read_text(
            encoding="utf-8"
        ))["reporting_labels"]), 24)
        self.registry.register_dataset.assert_called_once_with(self.dataset_info)

    def test_payload_configuration_hashes_match_validation_configurations(self):
        result = complete_validated_dataset(
            self.registry, self.dataset_info, self.report, self.records,
            self.labels, self.dataset_config, self.simulation_config,
            True, self.export_root,
        )
        payload = json.loads(Path(result["payload_path"]).read_text(encoding="utf-8"))
        expected_dataset_hash = hashlib.sha256(json.dumps(
            self.dataset_config, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")).hexdigest()
        expected_simulation_hash = hashlib.sha256(json.dumps(
            self.simulation_config, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")).hexdigest()
        self.assertEqual(
            payload["metadata"]["dataset_config_sha256"], expected_dataset_hash
        )
        self.assertEqual(
            payload["metadata"]["simulation_config_sha256"], expected_simulation_hash
        )

    def test_rejected_validation_prevents_payload_and_registration(self):
        rejected = {"can_proceed": False}
        with patch("pipeline_dataset_handoff.write_prepared_dataset") as writer:
            result = complete_validated_dataset(
                self.registry, self.dataset_info, rejected, self.records,
                self.labels, self.dataset_config, self.simulation_config,
                True, self.export_root,
            )
        self.assertEqual(result["status"], "VALIDATION_REJECTED")
        writer.assert_not_called()
        self.registry.register_dataset.assert_not_called()
        self.assertFalse(self.export_root.exists())

    def test_export_is_disabled_by_default_in_pipeline(self):
        tree = _pipeline_tree()
        expected_disabled_flags = {
            "ALLOW_PREPARED_DATASET_EXPORT",
            "ALLOW_PIPELINE_EXECUTION",
            "ALLOW_EVALUATION_REGENERATION",
            "ALLOW_LEGACY_REPORT_REGENERATION",
            "ALLOW_GENERIC_REPORT_GENERATION",
        }
        configured_flags = {}
        for node in tree.body:
            if not isinstance(node, ast.Assign) or len(node.targets) != 1:
                continue
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in expected_disabled_flags:
                configured_flags[target.id] = node.value
        self.assertEqual(set(configured_flags), expected_disabled_flags)
        self.assertTrue(all(
            isinstance(value, ast.Constant) and value.value is False
            for value in configured_flags.values()
        ))

        with patch("pipeline_dataset_handoff.write_prepared_dataset") as writer:
            result = complete_validated_dataset(
                self.registry, self.dataset_info, self.report, self.records,
                self.labels, self.dataset_config, self.simulation_config,
                False, self.export_root,
            )
        self.assertEqual(result["status"], "REGISTERED")
        self.assertIsNone(result["payload_path"])
        writer.assert_not_called()

    def test_main_reuses_one_preparation_result_without_reload_or_adapter(self):
        tree = _pipeline_tree()
        main = _find_function(tree, "main")
        calls = [
            node for node in ast.walk(main)
            if isinstance(node, ast.Call)
        ]
        named_calls = [
            node.func.id for node in calls if isinstance(node.func, ast.Name)
        ]
        self.assertEqual(named_calls.count("prepare_dataset"), 1)
        self.assertNotIn("GenericDatasetManager", named_calls)
        self.assertNotIn("SUMODataAdapter", named_calls)
        self.assertFalse(any(
            isinstance(node.func, ast.Attribute)
            and node.func.attr in {"load_dataset", "prepare"}
            for node in calls
        ))

        validate_line = next(
            node.lineno for node in calls
            if isinstance(node.func, ast.Attribute)
            and node.func.attr == "validate"
        )
        complete_line = next(
            node.lineno for node in calls
            if isinstance(node.func, ast.Name)
            and node.func.id == "complete_validated_dataset"
        )
        self.assertLess(validate_line, complete_line)

    def test_main_surfaces_export_failures_without_claiming_success(self):
        main_source = ast.get_source_segment(
            PIPELINE_PATH.read_text(encoding="utf-8"),
            _find_function(_pipeline_tree(), "main"),
        )
        self.assertIn('"handoff_status"', main_source)
        self.assertIn('"handoff_error"', main_source)
        self.assertIn('"pipeline_status"', main_source)
        self.assertIn("ERROR: Prepared dataset pipeline step", main_source)

    def test_export_uses_a_separate_directory_and_preserves_historical_files(self):
        results_dir = self.root / "Results"
        results_dir.mkdir()
        historical = results_dir / "historic.csv"
        historical.write_text("keep-this", encoding="utf-8")

        result = complete_validated_dataset(
            self.registry, self.dataset_info, self.report, self.records,
            self.labels, self.dataset_config, self.simulation_config,
            True, self.export_root,
        )
        self.assertEqual(historical.read_text(encoding="utf-8"), "keep-this")
        self.assertTrue(Path(result["payload_path"]).is_relative_to(self.export_root))
        self.assertTrue(historical.is_file())
        run_directory = Path(result["payload_path"]).parent
        self.assertEqual(run_directory.name, result["run_id"])
        self.assertEqual(
            Path(result["simulation_output_dir"]),
            run_directory / "simulation_outputs",
        )
        self.assertTrue(Path(result["simulation_output_dir"]).is_dir())

    def test_run_directory_uuid_collision_is_rejected_without_reuse(self):
        self.export_root.mkdir(parents=True)
        run_id = f"{self.dataset_info['dataset_id']}_{'f' * 32}"
        collision = self.export_root / run_id
        collision.mkdir()
        sentinel = collision / "existing.txt"
        sentinel.write_text("preserve", encoding="utf-8")
        with patch("pipeline_dataset_handoff.uuid.uuid4") as uuid4:
            uuid4.return_value.hex = "f" * 32
            result = complete_validated_dataset(
                self.registry, self.dataset_info, self.report, self.records,
                self.labels, self.dataset_config, self.simulation_config,
                True, self.export_root,
            )
        self.assertEqual(result["status"], "EXPORT_FAILED")
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserve")
        self.registry.register_dataset.assert_not_called()

    def test_export_error_is_reported_and_prevents_registration(self):
        with patch(
            "pipeline_dataset_handoff.write_prepared_dataset",
            side_effect=OSError("simulated disk error"),
        ):
            result = complete_validated_dataset(
                self.registry, self.dataset_info, self.report, self.records,
                self.labels, self.dataset_config, self.simulation_config,
                True, self.export_root,
            )
        self.assertEqual(result["status"], "EXPORT_FAILED")
        self.assertIn("simulated disk error", result["error"])
        self.registry.register_dataset.assert_not_called()

    def test_registry_identification_returns_full_info_for_existing_caller(self):
        tree = _pipeline_tree()
        identify = _find_function(tree, "identify_dataset")
        returned = next(node for node in ast.walk(identify) if isinstance(node, ast.Return))
        self.assertEqual(
            [item.id for item in returned.value.elts if isinstance(item, ast.Name)],
            ["registry", "dataset_info"],
        )


if __name__ == "__main__":
    unittest.main()
