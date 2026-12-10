"""Isolated tests for long-format CSV input; no simulation imports."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from generic_dataset_manager import GenericDatasetManager
from dataset_registry import DatasetRegistry
from prepared_dataset_io import load_prepared_dataset_with_metadata, write_prepared_dataset


class GenericDatasetManagerCsvTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.traffic_path = self.root / "traffic.csv"
        self.labels_path = self.root / "reporting_labels.csv"
        self.expected = {"D1", "D2"}
        self.rows = [
            {"timestamp": "2022-03-25 00:00", "detector_id": "D1",
             "carFlows": 10, "carSpeeds": 80, "truckFlows": 2, "truckSpeeds": 60},
            {"timestamp": "2022-03-25 00:00", "detector_id": "D2",
             "carFlows": 11, "carSpeeds": 81, "truckFlows": 3, "truckSpeeds": 61},
            {"timestamp": "2022-03-25 00:01", "detector_id": "D1",
             "carFlows": 12, "carSpeeds": 82, "truckFlows": 4, "truckSpeeds": 62},
            {"timestamp": "2022-03-25 00:01", "detector_id": "D2",
             "carFlows": 13, "carSpeeds": 83, "truckFlows": 5, "truckSpeeds": 63},
        ]
        self.labels = ["2022-03-25-00-00", "2022-03-25-01-00"]
        self._write_traffic(self.rows)
        self._write_labels(self.labels)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_traffic(self, rows, columns=None, path=None):
        target = path or self.traffic_path
        pd.DataFrame(rows, columns=columns).to_csv(target, index=False)
        return target

    def _write_labels(self, labels, column="reporting_label", path=None):
        target = path or self.labels_path
        pd.DataFrame({column: labels}).to_csv(target, index=False)
        return target

    def _load(self, **overrides):
        options = {
            "file_path": self.traffic_path,
            "column_mapping": {
                "carFlows": "carFlows", "carSpeeds": "carSpeeds",
                "truckFlows": "truckFlows", "truckSpeeds": "truckSpeeds",
            },
            "timestamp_column": "timestamp",
            "detector_mapping": {},
            "collect_errors": True,
            "detector_id_column": "detector_id",
            "reporting_labels_file_path": self.labels_path,
            "reporting_label_column": "reporting_label",
            "required_detector_ids": self.expected,
        }
        options.update(overrides)
        return GenericDatasetManager().load_dataset(**options)

    def test_valid_long_csv_multiple_detectors_and_separate_labels(self):
        data, labels, errors = self._load()
        self.assertEqual(errors, [])
        self.assertEqual(labels, self.labels)
        self.assertEqual(data["D1"], [[10.0, 80.0, 2.0, 60.0], [12.0, 82.0, 4.0, 62.0]])
        self.assertEqual(data["D2"][0], [11.0, 81.0, 3.0, 61.0])

    def test_configurable_source_columns_and_detector_mapping(self):
        rows = [
            {"minute": "t0", "sensor": "source_a", "cf": 10, "cs": 80, "tf": 2, "ts": 60},
            {"minute": "t0", "sensor": "source_b", "cf": 11, "cs": 81, "tf": 3, "ts": 61},
        ]
        self._write_traffic(rows)
        data, labels, errors = self._load(
            timestamp_column="minute",
            detector_id_column="sensor",
            column_mapping={
                "carFlows": "cf", "carSpeeds": "cs",
                "truckFlows": "tf", "truckSpeeds": "ts",
            },
            detector_mapping={"source_a": "D1", "source_b": "D2"},
        )
        self.assertEqual(errors, [])
        self.assertEqual(set(data), self.expected)
        self.assertEqual(data["D1"][0], [10.0, 80.0, 2.0, 60.0])
        self.assertEqual(labels, self.labels)

    def test_two_sources_mapped_to_one_detector_are_reported(self):
        rows = [
            {"timestamp": "t0", "detector_id": "source_a", "carFlows": 1,
             "carSpeeds": 2, "truckFlows": 3, "truckSpeeds": 4},
            {"timestamp": "t0", "detector_id": "source_b", "carFlows": 1,
             "carSpeeds": 2, "truckFlows": 3, "truckSpeeds": 4},
            {"timestamp": "t0", "detector_id": "D2", "carFlows": 1,
             "carSpeeds": 2, "truckFlows": 3, "truckSpeeds": 4},
        ]
        self._write_traffic(rows)
        _, _, errors = self._load(
            detector_mapping={"source_a": "D1", "source_b": "D1"}
        )
        self.assertTrue(any("Detector mapping contains duplicate target" in error for error in errors))

    def test_missing_required_detector_is_reported(self):
        rows = [row for row in self.rows if row["detector_id"] != "D2"]
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("missing required detector records" in error for error in errors))

    def test_missing_traffic_file_is_reported(self):
        missing = self.root / "missing.csv"
        data, labels, errors = self._load(file_path=missing)
        self.assertEqual(data, {})
        self.assertTrue(any("does not exist" in error for error in errors))

    def test_missing_reporting_labels_file_is_reported(self):
        data, _, errors = self._load(reporting_labels_file_path=self.root / "absent.csv")
        self.assertTrue(data)
        self.assertTrue(any("Reporting-label CSV does not exist" in error for error in errors))

    def test_missing_reporting_labels_configuration_is_rejected(self):
        _, labels, errors = self._load(reporting_labels_file_path=None)
        self.assertEqual(labels, [])
        self.assertTrue(any("explicit reporting_labels_file_path" in error for error in errors))

    def test_missing_required_traffic_column_is_reported(self):
        rows = [{key: value for key, value in row.items() if key != "truckSpeeds"} for row in self.rows]
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("truckSpeeds" in error for error in errors))

    def test_missing_reporting_label_column_is_reported(self):
        self._write_labels(self.labels, column="wrong_name")
        _, _, errors = self._load()
        self.assertTrue(any("missing required column 'reporting_label'" in error for error in errors))

    def test_unknown_detector_is_reported(self):
        rows = self.rows + [{**self.rows[0], "detector_id": "UNKNOWN"}]
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("unknown detector ID 'UNKNOWN'" in error for error in errors))

    def test_empty_detector_id_is_reported(self):
        rows = self.rows + [{**self.rows[0], "detector_id": ""}]
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("detector ID is empty" in error for error in errors))

    def test_missing_timestamp_is_reported(self):
        rows = [dict(row) for row in self.rows]
        rows[0]["timestamp"] = ""
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("timestamp is empty" in error for error in errors))

    def test_nonnumeric_measurement_is_reported(self):
        rows = [dict(row) for row in self.rows]
        rows[0]["carFlows"] = "not-a-number"
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("nonnumeric measurement for carFlows" in error for error in errors))

    def test_missing_measurement_is_reported(self):
        rows = [dict(row) for row in self.rows]
        rows[0]["carSpeeds"] = ""
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("missing measurement for carSpeeds" in error for error in errors))

    def test_nan_and_infinity_are_reported(self):
        for field, value, expected_fragment in (
            ("carFlows", "NaN", "non-finite measurement"),
            ("truckFlows", "inf", "non-finite measurement"),
            ("truckSpeeds", "-inf", "non-finite measurement"),
        ):
            with self.subTest(field=field, value=value):
                rows = [dict(row) for row in self.rows]
                rows[0][field] = value
                self._write_traffic(rows)
                _, _, errors = self._load()
                self.assertTrue(any(expected_fragment in error for error in errors))

    def test_negative_flow_is_reported(self):
        rows = [dict(row) for row in self.rows]
        rows[0]["truckFlows"] = -1
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("negative measurement for truckFlows" in error for error in errors))

    def test_negative_speed_is_reported(self):
        rows = [dict(row) for row in self.rows]
        rows[0]["carSpeeds"] = -1
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("negative measurement for carSpeeds" in error for error in errors))

    def test_duplicate_detector_timestamp_is_reported(self):
        rows = self.rows + [{**self.rows[0], "carFlows": 99}]
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("Duplicate detector/timestamp" in error for error in errors))

    def test_missing_detector_at_timestamp_is_reported(self):
        rows = [row for row in self.rows if not (row["detector_id"] == "D2" and row["timestamp"].endswith("00:01"))]
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("timestamp '2022-03-25 00:01' is missing detector" in error for error in errors))

    def test_unequal_detector_record_counts_are_reported(self):
        rows = [row for row in self.rows if row["detector_id"] != "D2" or not row["timestamp"].endswith("00:01")]
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("Detector record counts are unequal" in error for error in errors))

    def test_inconsistent_timestamp_order_is_reported_without_sorting_rows(self):
        rows = [
            {"timestamp": "t0", "detector_id": "D1", "carFlows": 1,
             "carSpeeds": 2, "truckFlows": 3, "truckSpeeds": 4},
            {"timestamp": "t1", "detector_id": "D1", "carFlows": 1,
             "carSpeeds": 2, "truckFlows": 3, "truckSpeeds": 4},
            {"timestamp": "t1", "detector_id": "D2", "carFlows": 1,
             "carSpeeds": 2, "truckFlows": 3, "truckSpeeds": 4},
            {"timestamp": "t0", "detector_id": "D2", "carFlows": 1,
             "carSpeeds": 2, "truckFlows": 3, "truckSpeeds": 4},
        ]
        self._write_traffic(rows)
        _, _, errors = self._load()
        self.assertTrue(any("different source timestamp order" in error for error in errors))

    def test_empty_traffic_csv_is_reported(self):
        self.traffic_path.write_text("", encoding="utf-8")
        _, _, errors = self._load()
        self.assertTrue(any("Traffic CSV is empty" in error or "Could not read CSV" in error for error in errors))

    def test_duplicate_reporting_label_is_reported(self):
        self._write_labels([self.labels[0], self.labels[0]])
        _, _, errors = self._load()
        self.assertTrue(any("duplicate reporting labels" in error for error in errors))

    def test_empty_reporting_labels_csv_is_reported(self):
        self.labels_path.write_text("", encoding="utf-8")
        _, _, errors = self._load()
        self.assertTrue(any("Reporting-label CSV is empty" in error for error in errors))

    def test_empty_reporting_label_value_is_reported(self):
        self._write_labels([self.labels[0], ""])
        _, _, errors = self._load()
        self.assertTrue(any("Reporting label at row 1 is empty" in error for error in errors))

    def test_excel_regression_preserves_separate_hourly_sheet(self):
        workbook = self.root / "legacy.xlsx"
        with pd.ExcelWriter(workbook) as writer:
            pd.DataFrame({"timestamp": self.labels}).to_excel(
                writer, sheet_name="timestamp", index=False
            )
            for detector in ("D1", "D2"):
                pd.DataFrame({
                    "carFlows": [10, 11], "carSpeeds": [80, 81],
                    "truckFlows": [2, 3], "truckSpeeds": [60, 61],
                }).to_excel(writer, sheet_name=detector, index=False)
        data, labels, errors = GenericDatasetManager().load_dataset(
            workbook, collect_errors=True,
        )
        self.assertEqual(errors, [])
        self.assertEqual(labels, self.labels)
        self.assertEqual(len(data), 2)
        self.assertEqual(data["D1"][0], [10, 80, 2, 60])

    def test_excel_input_does_not_require_reporting_labels_csv(self):
        workbook = self.root / "excel_without_sidecar.xlsx"
        with pd.ExcelWriter(workbook) as writer:
            pd.DataFrame({"timestamp": self.labels}).to_excel(
                writer, sheet_name="timestamp", index=False
            )
            for detector in ("D1", "D2"):
                pd.DataFrame({
                    "carFlows": [10], "carSpeeds": [80],
                    "truckFlows": [2], "truckSpeeds": [60],
                }).to_excel(writer, sheet_name=detector, index=False)
        data, labels, errors = GenericDatasetManager().load_dataset(
            workbook, reporting_labels_file_path=None,
            required_detector_ids=None, collect_errors=True,
        )
        self.assertEqual(errors, [])
        self.assertEqual(labels, self.labels)
        self.assertEqual(set(data), {"D1", "D2"})

    def test_prepared_payload_keeps_records_and_labels_separate(self):
        data, labels, errors = self._load()
        self.assertEqual(errors, [])
        payload_path = write_prepared_dataset(
            data, labels, self.root / "payloads",
            {"file_path": str(self.traffic_path)},
            {"simulation_duration_hours": 2},
            dataset_id="test-dataset",
        )
        records, loaded_labels, metadata = load_prepared_dataset_with_metadata(
            payload_path
        )
        self.assertEqual(records, data)
        self.assertEqual(loaded_labels, self.labels)
        self.assertEqual(metadata["dataset_id"], "test-dataset")

    def test_registry_hash_includes_reporting_csv_content_for_csv_inputs(self):
        registry = DatasetRegistry(self.root / "registry.json")
        config = {
            "file_path": str(self.traffic_path),
            "timestamp_column": "timestamp",
            "detector_id_column": "detector_id",
            "reporting_label_column": "reporting_label",
            "reporting_labels_file_path": str(self.labels_path),
            "column_mapping": {},
            "detector_mapping": {},
        }
        first_hash = registry.calculate_config_hash(config)
        self._write_labels(["another-label"])
        self.assertNotEqual(first_hash, registry.calculate_config_hash(config))

    def test_registry_hash_for_existing_excel_config_is_unchanged_by_csv_options(self):
        registry = DatasetRegistry(self.root / "registry.json")
        legacy = {
            "file_path": str(self.root / "legacy.xlsx"),
            "timestamp_column": "timestamp",
            "column_mapping": {},
            "detector_mapping": {},
            "flow_unit": "vehicles/hour",
            "speed_unit": "km/h",
        }
        with_csv_options = {
            **legacy,
            "detector_id_column": "sensor",
            "reporting_label_column": "label",
            "reporting_labels_file_path": str(self.labels_path),
        }
        self.assertEqual(
            registry.calculate_config_hash(legacy),
            registry.calculate_config_hash(with_csv_options),
        )


if __name__ == "__main__":
    unittest.main()
