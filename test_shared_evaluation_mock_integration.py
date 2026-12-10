"""Mock-only integration tests for the shared Geneva evaluation architecture."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dqn_evaluation_controllers import (
    AdaptiveCongestionDQNAdapter,
    ImprovedDQNAdapter,
    OriginalDQNAdapter,
    StabilityAwareDQNAdapter,
)
from geneva_hourly_report_adapter import REPORT_COLUMNS
from shared_evaluation_mock_integration import (
    PROJECT_ROOT,
    build_synthetic_prepared_data,
    load_mock_project_configuration,
    run_mock_evaluation,
    validate_synthetic_input,
)
from shared_sumo_evaluation_engine import CalibratorInterval, EvaluationSchedule


def _labels():
    return [f"2026-11-21-hour-{hour:02d}" for hour in range(24)]


class SharedEvaluationMockIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, network, groups, _ = load_mock_project_configuration()
        cls.data = build_synthetic_prepared_data(network, groups)
        cls.labels = _labels()

    def _run(self, family, **kwargs):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        output = Path(temporary.name) / "isolated" / "run-001"
        output.parent.mkdir()
        return run_mock_evaluation(
            family, self.data, self.labels, output, **kwargs
        )

    def test_synthetic_dataset_and_reporting_labels_pass_real_validator(self):
        report = validate_synthetic_input(self.data, self.labels)
        self.assertTrue(report["can_proceed"])
        self.assertEqual(report["overall_status"], "ACCEPTED")
        self.assertEqual(len(self.data), 14)
        self.assertEqual({len(rows) for rows in self.data.values()}, {1441})
        self.assertEqual(len(self.labels), 24)

    def test_original_dqn_full_hour_composes_production_adapters(self):
        run = self._run("original")
        self.assertEqual(run.result.hourly_sessions, 1)
        self.assertEqual(run.result.demand_intervals, 60)
        self.assertEqual(run.result.simulation_steps, 14400)
        self.assertEqual(run.result.final_global_time_seconds, 3600)
        self.assertEqual(run.sessions[0].close_calls, 1)
        self.assertEqual(len(run.boundaries), 60)
        self.assertEqual(len(run.intervals), 60)
        self.assertEqual(len(run.report_writes), 1)
        self.assertEqual(run.report_writes[0][0], REPORT_COLUMNS)
        self.assertEqual(len(run.report_writes[0][0]), 25)
        self.assertEqual(len(run.report_writes[0][1]), 60)
        self.assertTrue((run.output_directory / "hour_00" / f"cF{self.labels[0]}.xlsx").is_file())

        # Initial VSL action precedes stepping. XML supplies [0, 60); the first
        # Python calibrator update occurs only after that interval completes.
        first_step = run.events.index(("simulation_step", 0, 1))
        self.assertLess(run.events.index(("session_start", 0)), first_step)
        self.assertLess(next(i for i, event in enumerate(run.events)
                             if event[0] == "initial_route_setup"), first_step)
        self.assertLess(next(i for i, event in enumerate(run.events) if event[0] == "vsl"), first_step)
        self.assertGreater(next(i for i, event in enumerate(run.events)
                                if event[0] == "vehicle_discovery"), first_step)
        first_calibration = next(i for i, event in enumerate(run.events)
                                 if event[0] == "calibrator")
        self.assertGreater(first_calibration, first_step)
        self.assertEqual(run.calibrator_flows[0][:3],
                         (0, 60, CalibratorInterval(60, 120)))

        # Rows remain available to the other production adapters. Calibrator
        # updates begin at minute one and consume the preceding row.
        self.assertEqual(set(run.memoized_calculator.calls), set(range(60)))
        self.assertTrue(all(count == 1 for count in run.memoized_calculator.calls.values()))
        for row, global_time, interval, flows in run.calibrator_flows:
            self.assertEqual(global_time, (row + 1) * 60)
            self.assertEqual((interval.begin_seconds, interval.end_seconds),
                             (((row + 1) % 60) * 60.0,
                              ((row + 1) % 60 + 1) * 60.0))
            self.assertEqual(len(flows), 14)
            self.assertEqual({flow.group_key for flow in flows}, {
                "E_NS", "S_NE", "N_ES", "N_ES_ramp", "ES_N_ramp",
                "x15_E_ramp", "x16_N_ramp",
            })
        self.assertEqual(len(run.calibrator_flows), 59)
        self.assertEqual(len(run.sessions[0].connection.flow_calls), 59 * 14)
        _, network, _, _ = load_mock_project_configuration()
        expected_ids = {
            group[field]
            for group in network["calibrator_groups"]
            for field in ("car_calibrator", "truck_calibrator")
        }
        self.assertEqual(
            {flow.calibrator_id for _row, _time, _interval, flows in run.calibrator_flows
             for flow in flows}, expected_ids,
        )
        for calibrator_id in expected_ids:
            boundaries_for_id = [
                (flow.begin_seconds, flow.end_seconds)
                for _row, _time, _interval, flows in run.calibrator_flows
                for flow in flows if flow.calibrator_id == calibrator_id
            ]
            self.assertEqual(
                boundaries_for_id,
                [(minute * 60.0, (minute + 1) * 60.0) for minute in range(1, 60)],
            )

        result0 = run.traffic_provider.get_cached_result(0)
        result1 = run.traffic_provider.get_cached_result(1)
        self.assertEqual(len(result0.complete_flows), 16)
        self.assertEqual(set(result0.ramp_flows), {
            "N_ES_ramp", "ES_N_ramp", "x15_E_ramp", "x16_N_ramp"
        })
        self.assertNotEqual(result0.route_ids["eastbound"], result1.route_ids["eastbound"])
        self.assertEqual(len(result0.route_ids), 6)
        row0_ramp_flows = run.calibrator_flows[0][3]
        for ramp_key, expected_flow in result0.ramp_flows.items():
            car_flow = next(flow for flow in row0_ramp_flows
                            if flow.group_key == ramp_key
                            and flow.vehicle_type == "vtype_car1")
            truck_flow = next(flow for flow in row0_ramp_flows
                              if flow.group_key == ramp_key
                              and flow.vehicle_type == "vtype_truck1")
            self.assertEqual(car_flow.flow_per_hour, expected_flow)
            self.assertEqual(truck_flow.flow_per_hour, 0.0)
        self.assertTrue(run.sessions[0].connection.route_calls)
        self.assertTrue(all(route == result0.route_ids["eastbound"]
                            for _vehicle, route in run.sessions[0].connection.route_calls))
        route_assignment_index = next(
            i for i, event in enumerate(run.events) if event[0] == "route"
        )
        next_interval_step_index = run.events.index(("simulation_step", 0, 241))
        self.assertLess(route_assignment_index, next_interval_step_index)

        first_report_row = run.report_writes[0][1][0]
        for reference_key, value in result0.reference_values.items():
            self.assertEqual(first_report_row[reference_key], value)
        self.assertEqual(first_report_row["f_E_in"], 60.0)
        self.assertNotEqual(first_report_row["f_E_in"], first_report_row["f_E_in_ref"])
        self.assertEqual(run.boundaries[1].reward_transition.previous_action_index,
                         run.boundaries[0].action_index)
        self.assertEqual(run.boundaries[1].reward_transition.previous_applied_vsl_kmh,
                         run.boundaries[0].applied_vsl_kmh)
        self.assertEqual(len(run.policy.training_api_calls), 0)
        self.assertEqual(run.controller_close_calls, ["close"])

    def test_all_four_dqn_families_use_their_actual_state_contracts(self):
        families = (
            ("original", OriginalDQNAdapter, 2, (0.5, 0.6)),
            ("improved", ImprovedDQNAdapter, 4, (0.5, 0.6, 0.0725, 0.4)),
            ("stability_aware", StabilityAwareDQNAdapter, 4,
             (0.5, 0.6, 0.0725, 0.4)),
            ("adaptive_congestion", AdaptiveCongestionDQNAdapter, 4,
             (5 / 23, 0.6, 1.0, 0.4)),
        )
        for family, adapter_type, state_size, expected_initial in families:
            with self.subTest(family=family):
                run = self._run(family)
                self.assertIsInstance(run.controller, adapter_type)
                self.assertEqual(len(run.policy.states), 60)
                self.assertEqual(len(run.policy.states[0]), state_size)
                self.assertEqual(run.policy.states[0], expected_initial)
                expected_interval = {
                    "original": (0.5, 0.6),
                    "improved": (0.5, 0.6, 0.0725, 0.3),
                    "stability_aware": (0.5, 0.6, 0.0725, 0.3),
                    "adaptive_congestion": (5 / 23, 0.6, 1.0, 0.4),
                }[family]
                self.assertEqual(run.policy.states[1], expected_interval)
                self.assertEqual(run.policy.action_index, 1)
                self.assertTrue(all(event.applied_vsl_kmh == 80 for event in run.boundaries))
                self.assertEqual(run.policy.training_api_calls, [])
                self.assertEqual(run.policy.eval_calls, 1)
                self.assertEqual(run.controller_close_calls, ["close"])

    def test_all_four_fixed_baselines_use_shared_clock_without_policy(self):
        for speed in (60, 80, 100, 120):
            with self.subTest(speed=speed):
                run = self._run("fixed", fixed_speed_kmh=speed)
                self.assertIsNone(run.policy)
                self.assertEqual(run.result.demand_intervals, 60)
                self.assertEqual(len(run.boundaries), 60)
                self.assertTrue(all(event.applied_vsl_kmh == speed for event in run.boundaries))
                self.assertEqual(len(run.sessions[0].connection.speed_calls), 1)
                self.assertAlmostEqual(run.sessions[0].connection.speed_calls[0][1], speed / 3.6)
                self.assertEqual(run.controller_close_calls, ["close"])

    def test_explicit_bounded_fixed_vsl_run_completes_three_intervals_only(self):
        run = self._run(
            "fixed", fixed_speed_kmh=100,
            schedule=EvaluationSchedule.three_interval_integration_test(),
        )
        self.assertEqual(run.result.hourly_sessions, 1)
        self.assertEqual(run.result.demand_intervals, 3)
        self.assertEqual(run.result.simulation_steps, 720)
        self.assertEqual(run.result.final_global_time_seconds, 180)
        self.assertEqual([event.demand_row_index for event in run.boundaries], [0, 1, 2])
        self.assertEqual([event.demand_row_index for event in run.intervals], [0, 1, 2])
        self.assertEqual([event.global_time_seconds for event in run.boundaries], [0, 60, 120])
        self.assertEqual([event.applied_vsl_kmh for event in run.boundaries], [100] * 3)
        self.assertEqual(len(run.sessions), 1)
        self.assertEqual(run.sessions[0].steps, 720)
        self.assertEqual(run.sessions[0].close_calls, 1)
        self.assertEqual(len(run.calibrator_flows), 2)
        self.assertEqual(len(run.sessions[0].connection.flow_calls), 2 * 14)
        self.assertEqual(set(run.memoized_calculator.calls), {0, 1, 2})
        self.assertEqual(run.report_writes, [])
        self.assertEqual(run.hours, [])
        self.assertEqual(run.controller_close_calls, ["close"])
        self.assertTrue((run.output_directory / "hour_00").is_dir())
        self.assertFalse((run.output_directory / "hour_00" / f"cF{self.labels[0]}.xlsx").exists())

    def test_bounded_startup_failure_closes_once_and_runs_no_intervals_or_sessions(self):
        with TemporaryDirectory() as temporary:
            trace = {}
            with self.assertRaisesRegex(RuntimeError, "startup failure"):
                run_mock_evaluation(
                    "fixed", self.data, self.labels, Path(temporary) / "run",
                    fixed_speed_kmh=100,
                    schedule=EvaluationSchedule.three_interval_integration_test(),
                    fail_at="session_start", trace=trace,
                )
            self.assertEqual(len(trace["sessions"]), 1)
            self.assertEqual(trace["sessions"][0].close_calls, 1)
            self.assertEqual(trace["sessions"][0].steps, 0)
            self.assertFalse(any(event[0] == "simulation_step" for event in trace["events"]))

    def test_two_hour_run_resets_reports_and_carries_permanent_route_cohorts(self):
        run = self._run("fixed", fixed_speed_kmh=80, hours=2,
                        persist_vehicle_across_hour=True)
        self.assertEqual(run.result.hourly_sessions, 2)
        self.assertEqual(run.result.demand_intervals, 120)
        self.assertEqual(run.result.simulation_steps, 28800)
        self.assertEqual([session.close_calls for session in run.sessions], [1, 1])
        self.assertEqual(len(run.calibrator_flows), 119)
        for row, global_time, interval, flows in run.calibrator_flows:
            self.assertEqual(global_time, (row + 1) * 60)
            minute = (row + 1) % 60
            self.assertEqual((interval.begin_seconds, interval.end_seconds),
                             (minute * 60.0, (minute + 1) * 60.0))
            self.assertEqual(len(flows), 14)
        self.assertEqual(run.controller_close_calls, ["close"])
        self.assertEqual(len(run.report_writes), 2)
        self.assertEqual([len(rows) for _columns, rows in run.report_writes], [60, 60])
        self.assertEqual(set(run.memoized_calculator.calls), set(range(120)))
        self.assertTrue(run.route_state_at_hour_start)
        self.assertIsNone(run.route_state_at_hour_start[0].temporary)
        permanent = run.route_state_at_hour_start[0].permanent["eastbound"]
        self.assertTrue(permanent)
        self.assertEqual(permanent[0][0], ["veh-discovered-row-zero"] * 2)
        self.assertTrue(any(event[0] == "route" and event[1] == 1
                            and event[3] == run.traffic_provider.get_cached_result(0).route_ids["eastbound"]
                            for event in run.events))
        self.assertTrue((run.output_directory / "hour_00").is_dir())
        self.assertTrue((run.output_directory / "hour_01").is_dir())

    def test_output_collision_and_invalid_input_fail_before_output_creation(self):
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "not-created"
            with self.assertRaisesRegex(ValueError, "rejected before engine"):
                invalid = dict(self.data)
                invalid.pop("X_0224_01")
                run_mock_evaluation("original", invalid, self.labels, output)
            self.assertFalse(output.exists())
            with self.assertRaisesRegex(ValueError, "rejected before engine"):
                run_mock_evaluation("original", self.data, [], output)
            self.assertFalse(output.exists())

            output.mkdir()
            with self.assertRaises(FileExistsError):
                run_mock_evaluation("original", self.data, self.labels, output)

    def test_failure_injection_closes_owned_session_and_controller(self):
        early_failures = (
            "solver", "invalid_solver_result", "invalid_traffic", "calibrator",
            "calibrator_api", "observation", "vsl", "routing", "report",
        )
        for failure in early_failures:
            with self.subTest(failure=failure), TemporaryDirectory() as temporary:
                output = Path(temporary) / "run"
                trace = {}
                with self.assertRaises(Exception):
                    run_mock_evaluation(
                        "original", self.data, self.labels, output,
                        fail_at=failure, trace=trace,
                    )
                self.assertEqual(trace["controller_close_calls"], ["close"])
                if trace["sessions"]:
                    self.assertEqual(trace["sessions"][0].close_calls, 1)
                    self.assertTrue(trace["sessions"][0].closed)
                self.assertLessEqual(len(trace["events"]), 400)
                calibration_calls = [event for event in trace["events"]
                                     if event[0] == "calibrator"]
                self.assertLessEqual(len(calibration_calls), 28)

    def test_startup_shutdown_report_writer_and_controller_cleanup_failures_surface(self):
        cases = ("session_start", "session_close", "report_write", "controller_cleanup")
        for failure in cases:
            with self.subTest(failure=failure), TemporaryDirectory() as temporary:
                trace = {}
                with self.assertRaises(Exception):
                    run_mock_evaluation(
                        "fixed", self.data, self.labels, Path(temporary) / "run",
                        fixed_speed_kmh=80,
                        hours=2 if failure == "session_start" else 1,
                        fail_at=failure, trace=trace,
                    )
                self.assertEqual(trace["controller_close_calls"], ["close"])
                self.assertTrue(trace["sessions"])
                if failure == "session_start":
                    self.assertTrue(any(event[0] == "startup_cleanup" for event in trace["events"]))
                    # The backend may already have completed cleanup during
                    # start(); the engine still calls close() so retained
                    # resources can receive a retry. This mock close is safe
                    # after startup cleanup and therefore remains idempotent.
                    self.assertEqual(len(trace["sessions"]), 1)
                    self.assertEqual(trace["sessions"][0].close_calls, 1)
                    self.assertEqual(trace["sessions"][0].steps, 0)
                else:
                    self.assertEqual(trace["sessions"][0].close_calls, 1)
                if failure != "session_close":
                    self.assertTrue(trace["sessions"][0].closed)
                if failure == "report_write":
                    self.assertFalse(
                        (Path(temporary) / "run" / "hour_00"
                         / f"cF{self.labels[0]}.xlsx").exists()
                    )


if __name__ == "__main__":
    unittest.main()
