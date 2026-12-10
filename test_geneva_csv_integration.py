"""Safe CSV integration tests using the configured Geneva detector IDs.

This module imports only data-preparation, validation, registry, and payload
helpers. It does not import the pipeline or any simulation script.
"""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from dataset_compatibility_validator import DatasetCompatibilityValidator
from dataset_registry import DatasetRegistry
from generic_dataset_manager import GenericDatasetManager
from pipeline_dataset_handoff import complete_validated_dataset
from prepared_dataset_io import (
    SCHEMA_VERSION,
    _canonical_config_hash,
    load_prepared_dataset_with_metadata,
)
from sumo_data_adapter import SUMODataAdapter


PROJECT_DIR = Path(__file__).resolve().parent


def _read_json(name):
    with (PROJECT_DIR / name).open("r", encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{name} must contain a JSON object.")
    return value


def _configured_required_detector_ids(network_config, traffic_group_config):
    """Mirror main()'s configured traffic-group/calibrator set derivation."""
    required = set()
    groups = traffic_group_config.get("traffic_groups", {})
    if isinstance(groups, dict):
        for detectors in groups.values():
            if isinstance(detectors, (list, tuple)):
                required.update(
                    detector for detector in detectors
                    if isinstance(detector, str) and detector.strip()
                )
    calibrator_inputs = network_config.get("calibrator_input_mapping", {})
    if isinstance(calibrator_inputs, dict):
        for detectors in calibrator_inputs.values():
            if isinstance(detectors, (list, tuple)):
                required.update(
                    detector for detector in detectors
                    if isinstance(detector, str) and detector.strip()
                )
    return required


class GenevaCsvIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_root = Path(self.temp_dir.name)

        self.network_config = _read_json("network_config.json")
        self.traffic_group_config = _read_json("traffic_group_config.json")
        self.simulation_config = _read_json("simulation_config.json")
        self.dataset_config = _read_json("dataset_config.json")
        self.required_detectors = _configured_required_detector_ids(
            self.network_config, self.traffic_group_config
        )

        self.traffic_path = self.temp_root / "traffic_data.csv"
        self.labels_path = self.temp_root / "reporting_labels.csv"
        self.labels = [
            f"2022-03-25-{hour:02d}-00" for hour in range(24)
        ]
        self.record_timestamps = [
            "2022-03-25 00:00", "2022-03-25 00:01"
        ]
        self.rows = self._make_rows()
        self._write_traffic(self.rows)
        self._write_labels(self.labels)

        # Keep the project's mappings and units, replacing only temporary input paths.
        self.csv_dataset_config = dict(self.dataset_config)
        self.csv_dataset_config["file_path"] = str(self.traffic_path)
        self.csv_dataset_config["reporting_labels_file_path"] = str(
            self.labels_path
        )
        self.csv_dataset_config["timestamp_column"] = "timestamp"
        self.csv_dataset_config["detector_id_column"] = "detector_id"
        self.csv_dataset_config["reporting_label_column"] = "reporting_label"
        self.csv_dataset_config["column_mapping"] = dict(
            self.dataset_config.get("column_mapping", {})
        )
        self.csv_dataset_config["detector_mapping"] = dict(
            self.dataset_config.get("detector_mapping", {})
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def _make_rows(self):
        rows = []
        for time_index, timestamp in enumerate(self.record_timestamps):
            for detector_index, detector in enumerate(sorted(self.required_detectors)):
                rows.append({
                    "timestamp": timestamp,
                    "detector_id": detector,
                    "carFlows": 100 + 100 * time_index + detector_index,
                    "carSpeeds": 80 + time_index + detector_index / 100,
                    "truckFlows": 10 + time_index + detector_index,
                    "truckSpeeds": 70 + time_index + detector_index / 100,
                })
        return rows

    def _write_traffic(self, rows):
        fieldnames = [
            "timestamp", "detector_id", "carFlows", "carSpeeds",
            "truckFlows", "truckSpeeds",
        ]
        with self.traffic_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    def _write_labels(self, labels):
        with self.labels_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["reporting_label"])
            writer.writerows([[label] for label in labels])

    def _load_and_prepare(self):
        manager = GenericDatasetManager()
        traffic_data, reporting_labels, errors = manager.load_dataset(
            file_path=self.csv_dataset_config["file_path"],
            column_mapping=self.csv_dataset_config["column_mapping"],
            timestamp_column=self.csv_dataset_config["timestamp_column"],
            detector_mapping=self.csv_dataset_config["detector_mapping"],
            collect_errors=True,
            detector_id_column=self.csv_dataset_config["detector_id_column"],
            reporting_labels_file_path=(
                self.csv_dataset_config["reporting_labels_file_path"]
            ),
            reporting_label_column=(
                self.csv_dataset_config["reporting_label_column"]
            ),
            required_detector_ids=self.required_detectors,
        )
        self.assertEqual(errors, [], "CSV manager errors: " + "\n".join(errors))
        return SUMODataAdapter().prepare(traffic_data), reporting_labels

    def test_actual_geneva_detector_set_and_calibrator_coverage(self):
        self.assertEqual(len(self.required_detectors), 14)
        calibrator_ids = {
            detector
            for detector_list in self.network_config[
                "calibrator_input_mapping"
            ].values()
            for detector in detector_list
        }
        self.assertEqual(len(calibrator_ids), 7)
        self.assertTrue(calibrator_ids.issubset(self.required_detectors))
        self.assertEqual(set(self.required_detectors), {
            detector
            for detector_list in self.traffic_group_config[
                "traffic_groups"
            ].values()
            for detector in detector_list
        })

    def test_long_csv_loads_all_actual_detectors_and_separate_24_labels(self):
        prepared_data, reporting_labels = self._load_and_prepare()

        self.assertEqual(set(prepared_data), self.required_detectors)
        self.assertEqual(len(prepared_data), 14)
        self.assertEqual(
            {len(records) for records in prepared_data.values()}, {2}
        )
        self.assertEqual(sum(map(len, prepared_data.values())), 28)
        self.assertEqual(reporting_labels, self.labels)
        self.assertEqual(len(reporting_labels), 24)
        self.assertNotEqual(reporting_labels, self.record_timestamps)

        expected_flows = {
            detector: [
                100 + detector_index,
                200 + detector_index,
            ]
            for detector_index, detector in enumerate(
                sorted(self.required_detectors)
            )
        }
        for detector, records in prepared_data.items():
            self.assertEqual(
                [record[0] for record in records], expected_flows[detector],
                f"Source record order changed for {detector}.",
            )
            self.assertTrue(all(len(record) == 4 for record in records))

    def test_actual_compatibility_validator_accepts_14_detectors_and_24_labels(self):
        prepared_data, reporting_labels = self._load_and_prepare()
        validator = DatasetCompatibilityValidator(
            dataset_config=self.csv_dataset_config,
            network_config=self.network_config,
            traffic_group_config=self.traffic_group_config,
            simulation_config=self.simulation_config,
            project_dir=PROJECT_DIR,
        )

        report = validator.validate(prepared_data, reporting_labels)

        self.assertTrue(report["can_proceed"], "\n".join(report["errors"]))
        self.assertEqual(report["overall_status"], "ACCEPTED")
        self.assertEqual(report["dataset_status"], "PASSED")
        self.assertEqual(report["network_status"], "PASSED")
        self.assertEqual(report["model_status"], "PASSED")
        self.assertEqual(len(reporting_labels), 24)

    def test_registry_identity_includes_both_csv_contents(self):
        registry = DatasetRegistry(self.temp_root / "temporary_registry.json")
        initial = registry.identify_dataset(self.csv_dataset_config)

        self._write_labels([*self.labels[:-1], "2022-03-25-23-30"])
        changed_labels = registry.identify_dataset(self.csv_dataset_config)
        self.assertNotEqual(initial["dataset_id"], changed_labels["dataset_id"])
        self.assertEqual(initial["file_hash"], changed_labels["file_hash"])

        self._write_labels(self.labels)
        changed_rows = [dict(row) for row in self.rows]
        changed_rows[0]["carFlows"] += 1
        self._write_traffic(changed_rows)
        changed_traffic = registry.identify_dataset(self.csv_dataset_config)
        self.assertNotEqual(initial["dataset_id"], changed_traffic["dataset_id"])
        self.assertNotEqual(initial["file_hash"], changed_traffic["file_hash"])

    def test_payload_round_trip_preserves_records_labels_and_provenance(self):
        prepared_data, reporting_labels = self._load_and_prepare()
        validator = DatasetCompatibilityValidator(
            dataset_config=self.csv_dataset_config,
            network_config=self.network_config,
            traffic_group_config=self.traffic_group_config,
            simulation_config=self.simulation_config,
            project_dir=PROJECT_DIR,
        )
        validation_report = validator.validate(prepared_data, reporting_labels)
        self.assertTrue(
            validation_report["can_proceed"],
            "\n".join(validation_report["errors"]),
        )

        registry = DatasetRegistry(self.temp_root / "payload_registry.json")
        dataset_info = registry.identify_dataset(self.csv_dataset_config)
        handoff = complete_validated_dataset(
            registry=registry,
            dataset_info=dataset_info,
            validation_report=validation_report,
            prepared_data=prepared_data,
            reporting_labels=reporting_labels,
            dataset_config=self.csv_dataset_config,
            simulation_config=self.simulation_config,
            export_enabled=True,
            export_root=self.temp_root / "handoff_runs",
        )
        self.assertEqual(handoff["status"], "REGISTERED")
        self.assertEqual(handoff["dataset_id"], dataset_info["dataset_id"])
        payload_path = Path(handoff["payload_path"])
        loaded_data, loaded_labels, metadata = (
            load_prepared_dataset_with_metadata(payload_path)
        )
        raw_payload = json.loads(payload_path.read_text(encoding="utf-8"))

        self.assertEqual(raw_payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(SCHEMA_VERSION, 1)
        self.assertEqual(set(raw_payload), {
            "schema_version", "metadata", "detector_records", "reporting_labels"
        })
        self.assertEqual(loaded_data, prepared_data)
        self.assertEqual(loaded_labels, self.labels)
        self.assertEqual(metadata["dataset_id"], dataset_info["dataset_id"])
        self.assertEqual(
            metadata["dataset_config_sha256"],
            _canonical_config_hash(self.csv_dataset_config, "dataset_config"),
        )
        self.assertEqual(
            metadata["simulation_config_sha256"],
            _canonical_config_hash(self.simulation_config, "simulation_config"),
        )
        self.assertEqual(len(raw_payload["detector_records"]), 14)
        self.assertEqual(len(raw_payload["reporting_labels"]), 24)


if __name__ == "__main__":
    unittest.main()
