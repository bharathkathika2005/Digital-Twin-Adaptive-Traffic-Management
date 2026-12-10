"""Mock-only tests for Geneva's prepared-data calibrator adapter."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from evaluation_dataset_clock import EvaluationDatasetClock
from shared_sumo_evaluation_engine import CalibratorInterval
from sumo_calibrator_adapter import (
    EXPECTED_CALIBRATOR_MAPPING,
    EXPECTED_TRAFFIC_OUTPUTS,
    RAMP_FLOW_KEYS,
    CalibratorAdapterError,
    GenevaCalibratorAdapter,
    PartialCalibratorUpdateError,
    calculate_vehicle_class_inputs,
)


class FakeTrafficGroupCalculator:
    def __init__(self):
        self.calls = []
        self.result = {key: index + 1 for index, key in enumerate(sorted(EXPECTED_TRAFFIC_OUTPUTS))}

    def calculate(self, prepared_data, row_index):
        self.calls.append((prepared_data, row_index))
        return dict(self.result)


class FakeCalibratorAPI:
    def __init__(self):
        self.calls = []
        self.fail_at_call = None

    def setFlow(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.fail_at_call == len(self.calls):
            raise RuntimeError("mock TraCI setFlow failure")


class FakeConnection:
    def __init__(self):
        self.calibrator = FakeCalibratorAPI()


class FakeSession:
    def __init__(self, connection):
        self.connection = connection


class GenevaCalibratorAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.project_root = Path(cls.temp.name)
        cls.network_config = {
            "vehicle_types": ["vtype_car1", "vtype_truck1"],
            "calibrator_input_mapping": {
                "E_NS": ["X_0224_01", "X_0224_02"],
                "S_NE": ["X_0200_01", "X_0200_02", "X_0200_03"],
                "N_ES": ["X_0272_03", "X_0272_04"],
            },
            "calibrator_groups": [],
        }
        for index, (key, edge, car_id, truck_id, route_id) in enumerate(
            EXPECTED_CALIBRATOR_MAPPING
        ):
            filename = f"calibrator_{index}.add.xml"
            root = ET.Element("additional")
            for calibrator_id, vehicle_type in (
                (car_id, "vtype_car1"), (truck_id, "vtype_truck1")
            ):
                calibrator = ET.SubElement(
                    root, "calibrator", {"id": calibrator_id, "edge": edge}
                )
                flow_attrs = {
                    "begin": "0", "end": "60", "route": route_id,
                    "type": vehicle_type,
                }
                if vehicle_type in ("vtype_truck1", "vtype_car1"):
                    flow_attrs["speed"] = "27.78"
                ET.SubElement(
                    calibrator,
                    "flow",
                    flow_attrs,
                )
            ET.ElementTree(root).write(cls.project_root / filename, encoding="utf-8")
            cls.network_config["calibrator_groups"].append({
                "file": filename,
                "edge": edge,
                "car_calibrator": car_id,
                "truck_calibrator": truck_id,
                "route_id": route_id,
            })
        cls.simulation_config = {
            "decision_interval_seconds": 60,
            "calibrator_default_speed_mps": 22.22,
        }

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.calculator = FakeTrafficGroupCalculator()
        self.ramp_values = {
            "N_ES_ramp": 11,
            "ES_N_ramp": 12,
            "x15_E_ramp": 15,
            "x16_N_ramp": 16,
        }
        self.ramp_calls = []

        def ramp_provider(traffic_values, row, global_time):
            self.ramp_calls.append((dict(traffic_values), row, global_time))
            return dict(self.ramp_values)

        self.adapter = GenevaCalibratorAdapter(
            network_config=self.network_config,
            simulation_config=self.simulation_config,
            traffic_group_calculator=self.calculator,
            ramp_flow_provider=ramp_provider,
            dataset_clock=EvaluationDatasetClock(),
            project_root=self.project_root,
        )
        self.connection = FakeConnection()
        self.session = FakeSession(self.connection)
        self.prepared_data = {
            detector: [[10, 36, 2, 18] for _ in range(1441)]
            for detector in (
                "X_0224_01", "X_0224_02",
                "X_0200_01", "X_0200_02", "X_0200_03",
                "X_0272_03", "X_0272_04",
            )
        }

    def update_at(self, row, global_time, minute):
        return self.adapter.update(
            self.session,
            self.prepared_data,
            row,
            global_time,
            CalibratorInterval.for_minute(minute),
        )

    def test_all_seven_mappings_and_fourteen_configured_ids(self):
        self.assertEqual(len(self.adapter.definitions), 7)
        self.assertEqual(
            tuple(
                (d.key, d.edge, d.car_id, d.truck_id, d.route_id)
                for d in self.adapter.definitions
            ),
            EXPECTED_CALIBRATOR_MAPPING,
        )
        self.assertEqual(len({d.car_id for d in self.adapter.definitions} | {d.truck_id for d in self.adapter.definitions}), 14)

    def test_actual_geneva_configuration_and_xml_ids_match_task_mapping(self):
        config_path = Path(__file__).resolve().parent / "network_config.json"
        with config_path.open("r", encoding="utf-8") as handle:
            actual_config = json.load(handle)
        actual_adapter = GenevaCalibratorAdapter(
            network_config=actual_config,
            simulation_config=self.simulation_config,
            traffic_group_calculator=FakeTrafficGroupCalculator(),
            ramp_flow_provider=lambda values, row, time: dict(self.ramp_values),
            project_root=config_path.parent,
        )
        self.assertEqual(
            tuple(
                (d.key, d.edge, d.car_id, d.truck_id, d.route_id)
                for d in actual_adapter.definitions
            ),
            EXPECTED_CALIBRATOR_MAPPING,
        )

    def test_prepared_field_order_speed_conversion_and_epsilon_formula(self):
        result = calculate_vehicle_class_inputs(
            self.prepared_data, ["X_0224_01", "X_0224_02"], 0
        )
        self.assertEqual(result[0], 20)
        self.assertEqual(result[2], 4)
        self.assertAlmostEqual(result[1], (10 + 10) / (2 + 0.001))
        self.assertAlmostEqual(result[3], (5 + 5) / (2 + 0.001))

    def test_zero_speeds_preserve_original_small_denominator_behavior(self):
        data = {"det": [[0, 0, 0, 0]]}
        car_flow, car_speed, truck_flow, truck_speed = calculate_vehicle_class_inputs(
            data, ["det"], 0
        )
        self.assertEqual((car_flow, truck_flow, car_speed, truck_speed), (0, 0, 0, 0))

    def test_ramp_car_flow_truck_zero_and_default_speed_behavior(self):
        flows = self.update_at(0, 60, 1)
        by_id = {flow.calibrator_id: flow for flow in flows}
        for definition, expected_car_flow in zip(
            self.adapter.definitions[3:], (11, 12, 15, 16)
        ):
            car = by_id[definition.car_id]
            truck = by_id[definition.truck_id]
            self.assertEqual(car.flow_per_hour, expected_car_flow)
            self.assertEqual(truck.flow_per_hour, 0)
            self.assertEqual(car.speed_mps, 22.22)
            self.assertEqual(truck.speed_mps, 22.22)

    def test_traffic_groups_feed_the_required_ramp_flow_callback(self):
        self.update_at(0, 60, 1)
        self.assertEqual(self.calculator.calls, [(self.prepared_data, 0)])
        values, row, global_time = self.ramp_calls[0]
        self.assertEqual(set(values), EXPECTED_TRAFFIC_OUTPUTS)
        self.assertEqual((row, global_time), (0, 0))

    def test_all_updates_use_configured_routes_types_and_departure_arguments(self):
        flows = self.update_at(0, 60, 1)
        self.assertEqual(len(flows), 14)
        calls = self.connection.calibrator.calls
        self.assertEqual(len(calls), 14)
        for flow, (args, kwargs) in zip(flows, calls):
            self.assertEqual(args, (
                flow.calibrator_id,
                60.0,
                120.0,
                flow.flow_per_hour,
                flow.speed_mps,
                flow.vehicle_type,
                flow.route_id,
            ))
            self.assertEqual(kwargs, {"departLane": "free", "departSpeed": "max"})

    def test_delayed_first_update_uses_preceding_detector_row(self):
        flows = self.update_at(0, 60, 1)
        self.assertEqual(len(flows), 14)
        self.assertEqual(
            self.connection.calibrator.calls[0][0][:3],
            ("caliCar1_E_NS5_0", 60.0, 120.0),
        )
        self.assertEqual(self.calculator.calls, [(self.prepared_data, 0)])

        flows = self.update_at(1, 120, 2)
        self.assertEqual(len(flows), 14)
        self.assertEqual(
            self.connection.calibrator.calls[14][0][:3],
            ("caliCar1_E_NS5_0", 120.0, 180.0),
        )
        self.assertEqual(self.calculator.calls, [
            (self.prepared_data, 0), (self.prepared_data, 1)
        ])

    def test_first_middle_and_final_session_local_intervals(self):
        first = self.update_at(0, 60, 1)
        self.assertTrue(all((f.begin_seconds, f.end_seconds) == (60, 120) for f in first))
        for minute in range(2, 30):
            self.update_at(minute - 1, minute * 60, minute)
        middle = self.update_at(29, 30 * 60, 30)
        self.assertTrue(all((f.begin_seconds, f.end_seconds) == (1800, 1860) for f in middle))
        for minute in range(31, 60):
            final_row = minute - 1
            self.update_at(final_row, minute * 60, minute)
        final = self.connection.calibrator.calls[-14:]
        self.assertTrue(all(call[0][1:3] == (3540.0, 3600.0) for call in final))

    def test_global_row_clock_does_not_reset_at_hour_boundary(self):
        for minute in range(1, 60):
            self.update_at(minute - 1, minute * 60, minute)
        next_hour_connection = FakeConnection()
        self.session = FakeSession(next_hour_connection)
        first_of_hour = self.update_at(59, 3600, 0)
        self.assertTrue(all(
            (flow.begin_seconds, flow.end_seconds) == (0, 60)
            for flow in first_of_hour
        ))
        self.assertEqual(self.calculator.calls[-1][1], 59)
        result = self.update_at(60, 3660, 1)
        self.assertTrue(all((f.begin_seconds, f.end_seconds) == (60, 120) for f in result))
        self.assertEqual(self.calculator.calls[-1][1], 60)

    def test_last_active_calibrator_row_and_terminal_row_rejection(self):
        self.update_at(1379, 23 * 3600, 0)
        for minute in range(1, 60):
            row = 1379 + minute
            self.update_at(row, 23 * 3600 + minute * 60, minute)
        self.assertEqual(self.calculator.calls[-1][1], 1438)
        self.assertTrue(all(
            call[0][1:3] == (3540.0, 3600.0)
            for call in self.connection.calibrator.calls[-14:]
        ))
        with self.assertRaisesRegex(CalibratorAdapterError, "terminal observation"):
            self.update_at(1440, 86400, 0)

    def test_duplicate_overlapping_mismatched_and_out_of_range_intervals_rejected(self):
        self.update_at(0, 60, 1)
        with self.assertRaisesRegex(CalibratorAdapterError, "Expected the next"):
            self.update_at(0, 60, 1)
        with self.assertRaisesRegex(CalibratorAdapterError, "Dataset clock maps"):
            self.adapter.update(
                self.session, self.prepared_data, 1, 60,
                CalibratorInterval.for_minute(1),
            )
        with self.assertRaises((ValueError, CalibratorAdapterError)):
            self.adapter.update(
                self.session, self.prepared_data, 60, 3600,
                CalibratorInterval(3540, 3600),
            )
        with self.assertRaises(ValueError):
            CalibratorInterval(3540, 3660)
        with self.assertRaisesRegex(ValueError, "cannot exceed"):
            self.update_at(0, 86460, 0)

    def test_missing_malformed_negative_nonfinite_and_short_records_rejected_pre_call(self):
        bad_cases = [
            (None, "missing from prepared data"),
            ({"X_0224_01": [[1, 2, 3]]}, "must contain"),
            ({"X_0224_01": [[-1, 2, 3, 4]]}, "finite and nonnegative"),
            ({"X_0224_01": [[1, float("nan"), 3, 4]]}, "finite and nonnegative"),
            ({"X_0224_01": []}, "unavailable"),
        ]
        for replacement, message in bad_cases:
            with self.subTest(message=message):
                data = {} if replacement is None else dict(self.prepared_data)
                if replacement is not None:
                    data.update(replacement)
                with self.assertRaisesRegex(CalibratorAdapterError, message):
                    self.adapter.update(
                        self.session, data, 0, 60, CalibratorInterval.for_minute(1)
                    )
                self.assertEqual(self.connection.calibrator.calls, [])

    def test_invalid_ramp_flow_and_traffic_calculator_outputs_rejected_pre_call(self):
        self.ramp_values["x15_E_ramp"] = float("inf")
        with self.assertRaisesRegex(CalibratorAdapterError, "finite and nonnegative"):
            self.update_at(0, 60, 1)
        self.assertEqual(self.connection.calibrator.calls, [])

        self.ramp_values["x15_E_ramp"] = 15
        self.calculator.result.pop("q2")
        new_connection = FakeConnection()
        self.session = FakeSession(new_connection)
        with self.assertRaisesRegex(CalibratorAdapterError, "missing outputs"):
            self.update_at(0, 60, 1)
        self.assertEqual(new_connection.calibrator.calls, [])

    def test_traci_failure_is_propagated_and_blocks_later_partial_interval(self):
        self.connection.calibrator.fail_at_call = 5
        with self.assertRaisesRegex(PartialCalibratorUpdateError, "may already have been applied"):
            self.update_at(0, 60, 1)
        self.assertEqual(len(self.connection.calibrator.calls), 5)
        with self.assertRaisesRegex(PartialCalibratorUpdateError, "previously failed"):
            self.update_at(0, 60, 1)
        self.assertEqual(len(self.connection.calibrator.calls), 5)

    def test_uses_only_the_supplied_session_connection(self):
        self.update_at(0, 60, 1)
        self.assertEqual(len(self.connection.calibrator.calls), 14)
        self.assertFalse(hasattr(self.adapter, "traci"))

    def test_no_ramp_provider_is_not_allowed(self):
        with self.assertRaisesRegex(CalibratorAdapterError, "ramp_flow_provider is required"):
            GenevaCalibratorAdapter(
                network_config=self.network_config,
                simulation_config=self.simulation_config,
                traffic_group_calculator=self.calculator,
                ramp_flow_provider=None,
                project_root=self.project_root,
            )

    def test_car_and_truck_zero_flow_speed_fallback_behavior(self):
        # 1. Zero car flow and zero car speed -> uses nominal XML speed (27.78).
        # Set S_NE detector data to 0 flow and 0 speed for both cars and trucks.
        zero_data = dict(self.prepared_data)
        for det in ("X_0200_01", "X_0200_02", "X_0200_03"):
            zero_data[det] = [[0, 0, 0, 0] for _ in range(1441)]

        flows = self.adapter.update(
            self.session, zero_data, 0, 60, CalibratorInterval.for_minute(1)
        )
        sne_car = next(f for f in flows if f.calibrator_id == "caliCar1_S_NE11_0")
        sne_truck = next(f for f in flows if f.calibrator_id == "caliTruck1_S_NE11_0")

        self.assertEqual(sne_car.flow_per_hour, 0.0)
        self.assertEqual(sne_car.speed_mps, 27.78)
        self.assertEqual(sne_truck.flow_per_hour, 0.0)
        self.assertEqual(sne_truck.speed_mps, 27.78)

        # 2. Nonzero car flow and zero car speed -> preserves existing behavior (0.0 m/s).
        # Car detector record: count=10 -> flow=600, speed=0.0
        nonzero_flow_zero_speed = dict(self.prepared_data)
        for det in ("X_0200_01", "X_0200_02", "X_0200_03"):
            nonzero_flow_zero_speed[det] = [[10, 0, 0, 0] for _ in range(1441)]

        new_conn1 = FakeConnection()
        new_session1 = FakeSession(new_conn1)
        flows_nz_flow = self.adapter.update(
            new_session1, nonzero_flow_zero_speed, 0, 60, CalibratorInterval.for_minute(1)
        )
        sne_car_nz_flow = next(f for f in flows_nz_flow if f.calibrator_id == "caliCar1_S_NE11_0")
        self.assertGreater(sne_car_nz_flow.flow_per_hour, 0.0)
        self.assertEqual(sne_car_nz_flow.speed_mps, 0.0)

        # 3. Nonzero car speed is preserved.
        # Car detector record: count=10, speed in km/h = 72.0 km/h -> 20.0 m/s
        # With 3 detectors, expected speed is (20 + 20 + 20) / (3 + 0.001)
        nonzero_speed_data = dict(self.prepared_data)
        for det in ("X_0200_01", "X_0200_02", "X_0200_03"):
            nonzero_speed_data[det] = [[10, 72.0, 0, 0] for _ in range(1441)]

        new_conn2 = FakeConnection()
        new_session2 = FakeSession(new_conn2)
        flows_nz_speed = self.adapter.update(
            new_session2, nonzero_speed_data, 0, 60, CalibratorInterval.for_minute(1)
        )
        sne_car_nz_speed = next(f for f in flows_nz_speed if f.calibrator_id == "caliCar1_S_NE11_0")
        expected_car_speed = (20.0 * 3) / (3.0 + 0.001)
        self.assertAlmostEqual(sne_car_nz_speed.speed_mps, expected_car_speed)

        # 4. Existing truck fallback behavior remains unchanged:
        # Nonzero truck flow with zero speed preserves 0.0 m/s;
        # Nonzero truck speed preserves measured speed (54.0 km/h -> 15.0 m/s).
        truck_nz_data = dict(self.prepared_data)
        for det in ("X_0200_01", "X_0200_02", "X_0200_03"):
            truck_nz_data[det] = [[0, 0, 5, 54.0] for _ in range(1441)]

        new_conn3 = FakeConnection()
        new_session3 = FakeSession(new_conn3)
        flows_truck_nz = self.adapter.update(
            new_session3, truck_nz_data, 0, 60, CalibratorInterval.for_minute(1)
        )
        sne_truck_nz = next(f for f in flows_truck_nz if f.calibrator_id == "caliTruck1_S_NE11_0")
        expected_truck_speed = (15.0 * 3) / (3.0 + 0.001)
        self.assertGreater(sne_truck_nz.flow_per_hour, 0.0)
        self.assertAlmostEqual(sne_truck_nz.speed_mps, expected_truck_speed)


if __name__ == "__main__":
    unittest.main()
