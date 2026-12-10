"""Isolated tests for the JSON prepared-data handoff; no simulation imports."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from prepared_dataset_io import (
    SCHEMA_VERSION,
    load_prepared_dataset,
    load_prepared_dataset_with_metadata,
    write_prepared_dataset,
)


class PreparedDatasetIOTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.dataset_config = {
            "file_path": "workday_traffic.xlsx",
            "column_mapping": {
                "carFlows": "flow_car", "carSpeeds": "speed_car",
                "truckFlows": "flow_truck", "truckSpeeds": "speed_truck",
            },
            "detector_mapping": {"source_sheet": "Detector_A"},
            "flow_unit": "vehicles/hour",
            "speed_unit": "km/h",
        }
        self.simulation_config = {"simulation_duration_hours": 24}
        self.records = {
            "Detector_A": [[10.0, 80.0, 2.0, 60.0]],
            "Detector_B": [[11.0, 81.0, 3.0, 61.0]],
        }
        self.labels = [f"2022-03-24-{hour:02d}-00" for hour in range(24)]

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write(self, records=None, labels=None, **kwargs):
        return write_prepared_dataset(
            self.records if records is None else records,
            self.labels if labels is None else labels,
            self.root,
            self.dataset_config,
            self.simulation_config,
            **kwargs,
        )

    def _valid_payload(self):
        return {
            "schema_version": SCHEMA_VERSION,
            "metadata": {
                "dataset_id": None,
                "dataset_config_sha256": "a" * 64,
                "simulation_config_sha256": "b" * 64,
            },
            "detector_records": self.records,
            "reporting_labels": self.labels,
        }

    def _load_object(self, payload):
        path = self.root / "fixture.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return load_prepared_dataset(path)

    def test_successful_serialization_round_trip(self):
        path = self._write(dataset_id="dataset-test")
        records, labels = load_prepared_dataset(path)
        self.assertEqual(records, self.records)
        self.assertEqual(labels, self.labels)

    def test_metadata_loader_preserves_validated_configuration_hashes(self):
        path = self._write(dataset_id="dataset-test")
        records, labels, metadata = load_prepared_dataset_with_metadata(path)
        self.assertEqual(records, self.records)
        self.assertEqual(labels, self.labels)
        self.assertEqual(metadata["dataset_id"], "dataset-test")
        self.assertEqual(len(metadata["dataset_config_sha256"]), 64)
        self.assertEqual(len(metadata["simulation_config_sha256"]), 64)

    def test_detector_ids_are_preserved(self):
        records, _ = load_prepared_dataset(self._write())
        self.assertEqual(set(records), {"Detector_A", "Detector_B"})

    def test_all_four_values_and_order_are_preserved(self):
        records, _ = load_prepared_dataset(self._write())
        self.assertEqual(records["Detector_A"][0], [10.0, 80.0, 2.0, 60.0])

    def test_24_reporting_labels_are_preserved_independently(self):
        records, labels = load_prepared_dataset(self._write())
        self.assertEqual(len(labels), 24)
        self.assertEqual(labels, self.labels)
        self.assertEqual(len(records["Detector_A"]), 1)

    def test_1441_detector_records_per_detector_round_trip(self):
        records = {
            detector: [[10, 80, 2, 60] for _ in range(1441)]
            for detector in self.records
        }
        loaded, labels = load_prepared_dataset(self._write(records=records))
        self.assertEqual(len(loaded["Detector_A"]), 1441)
        self.assertEqual(len(loaded["Detector_B"]), 1441)
        self.assertEqual(len(labels), 24)

    def test_missing_required_payload_keys_are_rejected(self):
        payload = self._valid_payload()
        del payload["reporting_labels"]
        with self.assertRaisesRegex(ValueError, "missing keys.*reporting_labels"):
            self._load_object(payload)

    def test_unsupported_schema_version_is_rejected(self):
        payload = self._valid_payload()
        payload["schema_version"] = 2
        with self.assertRaisesRegex(ValueError, "Unsupported.*schema_version"):
            self._load_object(payload)

    def test_malformed_json_is_rejected(self):
        path = self.root / "malformed.json"
        path.write_text('{"schema_version": 1,', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Malformed or incomplete"):
            load_prepared_dataset(path)

    def test_missing_detector_records_are_rejected(self):
        payload = self._valid_payload()
        payload["detector_records"] = {}
        with self.assertRaisesRegex(ValueError, "non-empty detector mapping"):
            self._load_object(payload)

    def test_invalid_four_value_record_is_rejected(self):
        payload = self._valid_payload()
        payload["detector_records"]["Detector_A"] = [[10, 80, 2]]
        with self.assertRaisesRegex(ValueError, "exactly four values"):
            self._load_object(payload)

    def test_nonnumeric_nonfinite_and_nan_values_are_rejected(self):
        for invalid_value in ("not-a-number", float("inf"), float("nan")):
            with self.subTest(value=invalid_value):
                payload = self._valid_payload()
                payload["detector_records"]["Detector_A"] = [
                    [invalid_value, 80, 2, 60]
                ]
                with self.assertRaises(ValueError):
                    self._load_object(payload)

    def test_invalid_reporting_labels_are_rejected(self):
        for labels in ([], [""], ["2022-03-24-00-00", "bad/label"]):
            with self.subTest(labels=labels):
                payload = self._valid_payload()
                payload["reporting_labels"] = labels
                with self.assertRaises(ValueError):
                    self._load_object(payload)

    def test_interrupted_publish_leaves_no_partial_payload_or_temp_file(self):
        with patch("prepared_dataset_io.os.link", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self._write(filename="interrupted.json")
        self.assertFalse((self.root / "interrupted.json").exists())
        self.assertEqual(list(self.root.glob("*.tmp")), [])
        self.assertEqual(list(self.root.glob(".*.tmp")), [])

    def test_existing_payload_collision_does_not_overwrite(self):
        path = self._write(filename="fixed-payload.json")
        original = path.read_bytes()
        with self.assertRaises(FileExistsError):
            self._write(filename="fixed-payload.json")
        self.assertEqual(path.read_bytes(), original)

    def test_default_payload_names_are_unique_per_run(self):
        first = self._write()
        second = self._write()
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file())
        self.assertTrue(second.is_file())


if __name__ == "__main__":
    unittest.main()
