"""Isolated source-provenance tests; no project execution or registry writes."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from dataset_registry import DatasetRegistry, verify_prepared_dataset_source
from dqn_prepared_evaluation_support import load_validated_evaluation_payload
import run_dqn_prepared_evaluation as evaluation_entrypoint
from run_prepared_dataset import validate_payload_provenance
from pipeline_simulation_integration import run_simulation_from_payload
from prepared_dataset_io import (
    SCHEMA_VERSION,
    load_prepared_dataset_with_metadata,
    write_prepared_dataset,
)
from simulation_runner import SimulationRunner


def evaluation_config():
    return {
        "state": {
            "vehicle_count_normalization": 10.0,
            "speed_normalization": 120.0,
        },
        "reward": {
            "target_speed": 90.0,
            "congestion_normalization": 10.0,
            "congestion_weight": 0.7,
        },
        "vsl": {"actions": [60, 80, 100, 120]},
        "original_dqn": {"hidden_layer_sizes": [32, 32]},
    }


class PreparedPayloadProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.dataset_config = {"file_path": str(self.root / "traffic.xlsx")}
        self.sim_config = {"simulation_duration_hours": 1}
        self.records = {"Detector_A": [[10, 80, 2, 60]]}
        self.labels = ["hour-00"]
        self.traffic_path = Path(self.dataset_config["file_path"])
        self.traffic_path.write_bytes(b"excel-content-v1")
        self.payload_path = self.write_payload(self.dataset_config, self.sim_config)

    def tearDown(self):
        self.temp.cleanup()

    def write_payload(self, dataset_config, sim_config, filename="prepared.json", dataset_id=None):
        if dataset_id is None:
            dataset_id = DatasetRegistry.identify_dataset(dataset_config)["dataset_id"]
        return write_prepared_dataset(
            self.records,
            self.labels,
            self.root / "payloads",
            dataset_config,
            sim_config,
            dataset_id=dataset_id,
            filename=filename,
        )

    def test_unchanged_excel_source_is_accepted(self):
        identity = verify_prepared_dataset_source(
            self.dataset_config,
            DatasetRegistry.identify_dataset(self.dataset_config)["dataset_id"],
        )
        self.assertEqual(identity["file_hash"], DatasetRegistry.calculate_file_hash(self.traffic_path))

    def test_changed_excel_bytes_at_same_path_are_rejected(self):
        self.traffic_path.write_bytes(b"excel-content-v2")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            verify_prepared_dataset_source(
                self.dataset_config,
                load_prepared_dataset_with_metadata(self.payload_path)[2]["dataset_id"],
            )

    def _csv_inputs(self):
        traffic = self.root / "traffic.csv"
        labels = self.root / "labels.csv"
        traffic.write_text("timestamp,detector_id,flow\nt0,D1,10\n", encoding="utf-8")
        labels.write_text("reporting_label\nhour-00\n", encoding="utf-8")
        config = {
            "file_path": str(traffic),
            "timestamp_column": "timestamp",
            "detector_id_column": "detector_id",
            "reporting_label_column": "reporting_label",
            "reporting_labels_file_path": str(labels),
            "column_mapping": {"carFlows": "flow"},
            "detector_mapping": {"D1": "Detector_A"},
        }
        return config, traffic, labels

    def test_unchanged_csv_traffic_and_labels_are_accepted(self):
        config, _, _ = self._csv_inputs()
        identity = DatasetRegistry.identify_dataset(config)
        self.assertEqual(
            verify_prepared_dataset_source(config, identity["dataset_id"])["dataset_id"],
            identity["dataset_id"],
        )

    def test_changed_traffic_csv_bytes_are_rejected(self):
        config, traffic, _ = self._csv_inputs()
        payload = self.write_payload(config, self.sim_config, "csv-traffic.json")
        traffic.write_text("timestamp,detector_id,flow\nt0,D1,11\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            verify_prepared_dataset_source(
                config, load_prepared_dataset_with_metadata(payload)[2]["dataset_id"]
            )

    def test_changed_reporting_label_csv_bytes_are_rejected(self):
        config, _, labels = self._csv_inputs()
        payload = self.write_payload(config, self.sim_config, "csv-labels.json")
        labels.write_text("reporting_label\nhour-01\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            verify_prepared_dataset_source(
                config, load_prepared_dataset_with_metadata(payload)[2]["dataset_id"]
            )

    def test_missing_traffic_source_is_rejected(self):
        self.traffic_path.unlink()
        with self.assertRaisesRegex(ValueError, "source provenance could not be verified"):
            verify_prepared_dataset_source(
                self.dataset_config,
                load_prepared_dataset_with_metadata(self.payload_path)[2]["dataset_id"],
            )

    def test_dedicated_prepared_run_rejects_changed_source(self):
        self.traffic_path.write_bytes(b"changed before prepared run")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            validate_payload_provenance(
                self.payload_path, self.dataset_config, self.sim_config
            )

    def test_missing_configured_reporting_label_source_is_rejected(self):
        config, _, labels = self._csv_inputs()
        labels.unlink()
        with self.assertRaisesRegex(ValueError, "source provenance could not be verified"):
            verify_prepared_dataset_source(config, "a" * 64)

    def test_missing_dataset_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "dataset_id is missing"):
            verify_prepared_dataset_source(self.dataset_config, None)

    def test_malformed_dataset_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "dataset_id is missing"):
            verify_prepared_dataset_source(self.dataset_config, "not-a-digest")

    def test_incorrect_well_formed_dataset_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            verify_prepared_dataset_source(self.dataset_config, "0" * 64)

    def test_changed_effective_dataset_configuration_changes_identity(self):
        changed = dict(self.dataset_config, flow_unit="vehicles/hour")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            verify_prepared_dataset_source(
                changed,
                load_prepared_dataset_with_metadata(self.payload_path)[2]["dataset_id"],
            )

    def test_excel_identity_behavior_and_schema_v1_are_preserved(self):
        expected = DatasetRegistry.identify_dataset(self.dataset_config)["dataset_id"]
        self.assertEqual(
            verify_prepared_dataset_source(self.dataset_config, expected)["dataset_id"],
            expected,
        )
        payload = json.loads(self.payload_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(SCHEMA_VERSION, 1)
        load_prepared_dataset_with_metadata(self.payload_path)

    def test_verification_does_not_write_registry_or_payload(self):
        registry_path = self.root / "registry.json"
        registry_path.write_text('{"datasets": {}}', encoding="utf-8")
        before_registry = registry_path.read_bytes()
        before_payload = self.payload_path.read_bytes()
        dataset_id = load_prepared_dataset_with_metadata(self.payload_path)[2]["dataset_id"]
        verify_prepared_dataset_source(self.dataset_config, dataset_id)
        self.assertEqual(registry_path.read_bytes(), before_registry)
        self.assertEqual(self.payload_path.read_bytes(), before_payload)

    def test_pipeline_rejects_changed_source_before_runner_factory(self):
        output = self.root / "simulation_outputs"
        output.mkdir()
        self.traffic_path.write_bytes(b"changed after export")
        factory = Mock()
        result = run_simulation_from_payload(
            self.payload_path,
            self.dataset_config,
            self.sim_config,
            True,
            factory,
            self.root / "dummy.py",
            output,
        )
        self.assertEqual(result["status"], "DATASET_PROVENANCE_FAILED")
        factory.assert_not_called()

    def test_runner_rejects_prepared_payload_without_source_config(self):
        script = self.root / "dummy.py"
        script.write_text("# inert\n", encoding="utf-8")
        runner = SimulationRunner(script)
        with self.assertRaisesRegex(ValueError, "requires the effective dataset_config"):
            runner.build_command(
                self.payload_path, self.root, dataset_config=None,
                simulation_config=self.sim_config,
            )

    def test_runner_rejects_changed_source_before_subprocess(self):
        script = self.root / "dummy.py"
        script.write_text("# inert\n", encoding="utf-8")
        output = self.root / "output"
        output.mkdir()
        runner = SimulationRunner(script)
        self.traffic_path.write_bytes(b"changed after export")
        with patch("simulation_runner.subprocess.run") as launch:
            with self.assertRaisesRegex(ValueError, "provenance mismatch"):
                runner.run(
                    allow_execution=True,
                    prepared_dataset_path=self.payload_path,
                    output_dir=output,
                    dataset_config=self.dataset_config,
                    simulation_config=self.sim_config,
                )
        launch.assert_not_called()

    def test_evaluation_payload_loader_rejects_changed_source_before_policy_load(self):
        dataset_config = {"file_path": "traffic.xlsx"}
        traffic = self.root / "traffic.xlsx"
        traffic.write_bytes(b"eval-v1")
        sim_config = evaluation_config()
        dataset_config_path = self.root / "dataset_config.json"
        sim_config_path = self.root / "simulation_config.json"
        dataset_config_path.write_text(json.dumps(dataset_config), encoding="utf-8")
        sim_config_path.write_text(json.dumps(sim_config), encoding="utf-8")
        effective = {"file_path": str(traffic.resolve())}
        payload = self.write_payload(effective, sim_config, "evaluation.json")
        traffic.write_bytes(b"eval-v2")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            load_validated_evaluation_payload(
                payload, dataset_config_path, sim_config_path, self.root
            )

    def test_configuration_hash_mismatch_checks_remain_in_place(self):
        sim_path = self.root / "simulation_config.json"
        changed_sim = dict(self.sim_config, simulation_duration_hours=2)
        sim_path.write_text(json.dumps(changed_sim), encoding="utf-8")
        dataset_path = self.root / "dataset_config.json"
        dataset_path.write_text(json.dumps(self.dataset_config), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "simulation_config_sha256 mismatch"):
            load_validated_evaluation_payload(
                self.payload_path, dataset_path, sim_path, self.root
            )

    def test_dataset_configuration_hash_mismatch_remains_in_place(self):
        dataset_path = self.root / "dataset_config.json"
        changed_dataset = dict(self.dataset_config, flow_unit="vehicles/hour")
        dataset_path.write_text(json.dumps(changed_dataset), encoding="utf-8")
        sim_path = self.root / "simulation_config.json"
        sim_path.write_text(json.dumps(self.sim_config), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "dataset_config_sha256 mismatch"):
            load_validated_evaluation_payload(
                self.payload_path, dataset_path, sim_path, self.root
            )

    def test_evaluation_entrypoint_does_not_load_policy_after_provenance_failure(self):
        traffic = self.root / "traffic.xlsx"
        traffic.write_bytes(b"evaluation-source-v1")
        dataset_config_path = self.root / "dataset_config.json"
        dataset_config_path.write_text(
            json.dumps({"file_path": "traffic.xlsx"}), encoding="utf-8"
        )
        sim_config = evaluation_config()
        sim_config_path = self.root / "simulation_config.json"
        sim_config_path.write_text(json.dumps(sim_config), encoding="utf-8")
        effective_config = {"file_path": str(traffic.resolve())}
        payload = self.write_payload(
            effective_config, sim_config, "evaluation-entrypoint.json"
        )
        traffic.write_bytes(b"evaluation-source-v2")

        with (
            patch.object(evaluation_entrypoint, "BASE_DIR", self.root),
            patch.object(evaluation_entrypoint, "load_inference_policy") as policy_load,
        ):
            with self.assertRaisesRegex(ValueError, "provenance mismatch"):
                evaluation_entrypoint.main([
                    "--prepared-dataset", str(payload),
                    "--model", str(self.root / "model.pth"),
                    "--output-root", str(self.root / "outputs"),
                ])
        policy_load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
