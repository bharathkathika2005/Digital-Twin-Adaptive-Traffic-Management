"""Safe, isolated tests for dataset validation; no SUMO or simulation imports."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from dataset_compatibility_validator import DatasetCompatibilityValidator
from generic_dataset_manager import GenericDatasetManager
from traffic_group_calculator import TrafficGroupCalculator


class DatasetCompatibilityValidatorTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.dataset_path = self.root / "sample.xlsx"
        self.dataset_path.write_bytes(b"validator checks path and extension only")
        self.network_path = self.root / "network.net.xml"
        self.network_path.write_text(
            '<net><edge id="EDGE_A"/></net>', encoding="utf-8"
        )
        self.sumocfg_path = self.root / "network.sumocfg"
        self.sumocfg_path.write_text("<configuration/>", encoding="utf-8")

        calibrator_groups = []
        additional_files = []
        for index in range(7):
            filename = f"calibrator_{index}.xml"
            car_id = f"car_{index}"
            truck_id = f"truck_{index}"
            route_id = f"route_{index}"
            calibrator_path = self.root / filename
            calibrator_path.write_text(
                f'<additional><route id="{route_id}"/> '
                f'<calibrator id="{car_id}"/><calibrator id="{truck_id}"/>'
                "</additional>",
                encoding="utf-8",
            )
            additional_files.append(str(calibrator_path))
            calibrator_groups.append({
                "file": str(calibrator_path), "edge": "EDGE_A",
                "car_calibrator": car_id, "truck_calibrator": truck_id,
                "route_id": route_id, "route_edges": ["EDGE_A"],
            })

        self.network_config = {
            "network_file": str(self.network_path),
            "sumocfg": str(self.sumocfg_path),
            "additional_files": additional_files,
            "calibrator_input_mapping": {
                "E_NS": ["D1"], "S_NE": ["D2"], "N_ES": ["D3"]
            },
            "calibrator_groups": calibrator_groups,
        }
        self.traffic_group_config = {
            "traffic_groups": {f"q{i}": [f"D{i}"] for i in range(1, 7)},
            "speed_groups": {
                "v_E_ref": "q1", "v_E_ref_in": "q2",
                "v_N_ref": "q3", "v_N_ref_in": "q4",
                "v_S_ref": "q5", "v_S_ref_in": "q6",
            },
        }
        self.dataset_config = {
            "file_path": str(self.dataset_path),
            "timestamp_column": "timestamp",
            "column_mapping": {
                "carFlows": "carFlows", "carSpeeds": "carSpeeds",
                "truckFlows": "truckFlows", "truckSpeeds": "truckSpeeds",
            },
            "detector_mapping": {},
            "flow_unit": "vehicles/hour",
            "speed_unit": "km/h",
        }
        self.simulation_config = {
            "simulation_duration_hours": 1,
            "vsl": {"control_edge": "EDGE_A", "actions": [60, 80]},
            "state": {
                "vehicle_count_normalization": 10,
                "speed_normalization": 120,
            },
            "original_dqn": {},
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_valid_static_fixture_passes_mandatory_checks(self):
        prepared = {
            f"D{i}": [[10, 80, 2, 60]] for i in range(1, 7)
        }
        validator = DatasetCompatibilityValidator(
            self.dataset_config, self.network_config,
            self.traffic_group_config, self.simulation_config,
            project_dir=self.root,
        )
        report = validator.validate(prepared, ["00-00"])
        self.assertTrue(report["can_proceed"], report["errors"])
        self.assertEqual(report["overall_status"], "ACCEPTED")
        self.assertEqual(report["dataset_status"], "PASSED")
        self.assertEqual(report["network_status"], "PASSED")
        self.assertEqual(report["model_status"], "PASSED")
        self.assertTrue(any("live SUMO" in warning for warning in report["warnings"]))

    def test_invalid_dataset_collects_record_and_detector_errors(self):
        prepared = {f"D{i}": [[-1, "bad", 2, 60]] for i in range(1, 7)}
        validator = DatasetCompatibilityValidator(
            self.dataset_config, self.network_config,
            self.traffic_group_config, self.simulation_config,
            project_dir=self.root,
        )
        report = validator.validate(prepared, ["00-00"])
        self.assertFalse(report["can_proceed"])
        self.assertEqual(report["overall_status"], "REJECTED")
        joined_errors = "\n".join(report["errors"])
        self.assertIn("invalid negative value", joined_errors)
        self.assertIn("non-numeric", joined_errors)

    def test_manager_preserves_required_order_and_detector_mapping(self):
        source = self.root / "mapped.xlsx"
        pd.DataFrame([{
            "timestamp": "00:00", "carSpeed": 80, "truckSpeed": 60,
            "truckFlow": 2, "carFlow": 10,
        }]).to_excel(source, sheet_name="mapped", index=False)
        manager = GenericDatasetManager()
        data, timestamps, errors = manager.load_dataset(
            source,
            column_mapping={
                "truckSpeeds": "truckSpeed", "truckFlows": "truckFlow",
                "carSpeeds": "carSpeed", "carFlows": "carFlow",
            },
            timestamp_column="timestamp",
            detector_mapping={"mapped": "D1"},
            collect_errors=True,
        )
        self.assertEqual(errors, [])
        self.assertEqual(timestamps, ["00:00"])
        self.assertEqual(data["D1"][0], [10, 80, 2, 60])

    def _validate(
        self, network_config=None, dataset_config=None, prepared_data=None,
        timestamps=None, simulation_config=None,
    ):
        prepared = prepared_data or {
            f"D{i}": [[10, 80, 2, 60]] for i in range(1, 7)
        }
        validator = DatasetCompatibilityValidator(
            dataset_config or self.dataset_config,
            network_config or self.network_config,
            self.traffic_group_config,
            simulation_config or self.simulation_config,
            project_dir=self.root,
        )
        return validator.validate(
            prepared, ["00-00"] if timestamps is None else timestamps
        )

    def test_24_reporting_labels_are_independent_of_1441_detector_records(self):
        prepared = {
            f"D{i}": [[10, 80, 2, 60] for _ in range(1441)]
            for i in range(1, 7)
        }
        labels = [f"2022-03-24-{hour:02d}-00" for hour in range(24)]
        simulation = dict(self.simulation_config)
        simulation["simulation_duration_hours"] = 24

        report = self._validate(
            prepared_data=prepared, timestamps=labels,
            simulation_config=simulation,
        )

        self.assertTrue(report["can_proceed"], report["errors"])
        self.assertEqual(report["dataset_status"], "PASSED")

    def test_missing_reporting_labels_are_rejected(self):
        report = self._validate(timestamps=[])
        self.assertFalse(report["can_proceed"])
        self.assertTrue(any(
            "No hourly reporting labels" in error for error in report["errors"]
        ))

    def test_inconsistent_detector_record_lengths_are_rejected(self):
        prepared = {f"D{i}": [[10, 80, 2, 60]] for i in range(1, 7)}
        prepared["D6"].append([10, 80, 2, 60])
        report = self._validate(prepared_data=prepared)
        self.assertFalse(report["can_proceed"])
        self.assertTrue(any(
            "consistent record lengths" in error for error in report["errors"]
        ))

    def test_missing_required_detector_records_are_rejected(self):
        prepared = {f"D{i}": [[10, 80, 2, 60]] for i in range(1, 6)}
        report = self._validate(prepared_data=prepared)
        self.assertFalse(report["can_proceed"])
        self.assertTrue(any(
            "Detector D6" in error and "missing from prepared data" in error
            for error in report["errors"]
        ))

    def test_malformed_reporting_label_is_rejected(self):
        simulation = dict(self.simulation_config)
        simulation["simulation_duration_hours"] = 2
        report = self._validate(
            timestamps=["2022-03-24-00-00", "bad/label"],
            simulation_config=simulation,
        )
        self.assertFalse(report["can_proceed"])
        self.assertTrue(any(
            "not a safe report filename component" in error
            for error in report["errors"]
        ))

    def test_record_length_consistency_check_remains_active(self):
        prepared = {
            f"D{i}": [[10, 80, 2, 60] for _ in range(3)]
            for i in range(1, 7)
        }
        prepared["D2"] = prepared["D2"][:1]
        report = self._validate(prepared_data=prepared)
        self.assertFalse(report["can_proceed"])
        self.assertTrue(any(
            "Detector D1 has 3 records" in error
            and "consistent record lengths" in error
            for error in report["errors"]
        ))

    def test_invalid_calibrator_edge_names_index_field_and_edge(self):
        network = dict(self.network_config)
        network["calibrator_groups"] = [dict(item) for item in self.network_config["calibrator_groups"]]
        network["calibrator_groups"][0]["edge"] = "NOT_IN_NETWORK"
        report = self._validate(network_config=network)
        self.assertTrue(any(
            "calibrator_groups[0].edge" in error and "NOT_IN_NETWORK" in error
            for error in report["errors"]
        ))

    def test_invalid_route_edge_names_index_field_and_edge(self):
        network = dict(self.network_config)
        network["calibrator_groups"] = [dict(item) for item in self.network_config["calibrator_groups"]]
        network["calibrator_groups"][0]["route_edges"] = ["MISSING_ROUTE_EDGE"]
        report = self._validate(network_config=network)
        self.assertTrue(any(
            "calibrator_groups[0].route_edges[0]" in error
            and "MISSING_ROUTE_EDGE" in error
            for error in report["errors"]
        ))

    def test_missing_configured_additional_file_is_rejected(self):
        network = dict(self.network_config)
        network["additional_files"] = list(self.network_config["additional_files"])
        missing_path = self.root / "missing_additional.xml"
        network["additional_files"].append(str(missing_path))
        report = self._validate(network_config=network)
        self.assertTrue(any(
            "network_config.additional_files[7]" in error
            and missing_path.name in error
            for error in report["errors"]
        ))

    def test_missing_expected_traffic_group_output_fails(self):
        with patch.object(TrafficGroupCalculator, "calculate", return_value={"q1": 1}):
            report = self._validate()
        self.assertTrue(any(
            "omitted expected output(s)" in error and "q2" in error
            for error in report["errors"]
        ))

    def test_empty_traffic_calculator_output_fails(self):
        with patch.object(TrafficGroupCalculator, "calculate", return_value={}):
            report = self._validate()
        self.assertTrue(any("returned empty output" in error for error in report["errors"]))

    def test_unsupported_dataset_format_is_rejected(self):
        unsupported_path = self.root / "dataset.xlsm"
        unsupported_path.write_text("placeholder", encoding="utf-8")
        dataset = dict(self.dataset_config)
        dataset["file_path"] = str(unsupported_path)
        report = self._validate(dataset_config=dataset)
        self.assertTrue(any(
            "Unsupported file format .xlsm" in error for error in report["errors"]
        ))

    def test_timestamp_suggestion_keeps_reporting_labels_separate_from_records(self):
        suggestions = DatasetCompatibilityValidator._suggested_corrections([
            "DATASET REJECTED: timestamp_column must name a source field."
        ])
        self.assertTrue(any(
            "independent of detector-record count" in suggestion
            for suggestion in suggestions
        ))
        self.assertFalse(any(
            "row count matches every detector" in suggestion
            for suggestion in suggestions
        ))


if __name__ == "__main__":
    unittest.main()
