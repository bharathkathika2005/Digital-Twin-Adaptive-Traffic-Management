"""Isolated tests for shared Geneva calculation and routing callbacks."""

from __future__ import annotations

from types import SimpleNamespace
import unittest

import numpy as np

from geneva_traffic_calculation_provider import (
    GenevaTrafficCalculationError,
    GenevaTrafficCalculationProvider,
    REFERENCE_FIELDS,
)
from geneva_ramp_flow_provider import (
    SIMPLEX_BASIS,
    SimplexRampSolution,
    base_solution,
)
from shared_sumo_evaluation_engine import RoutingBoundaryContext
from sumo_dynamic_routing_adapter import (
    GENEVA_ROUTE_PAIRS,
    is_dynamic_routing_vehicle_eligible,
)


DATASET_A = "a" * 64
DATASET_B = "b" * 64
FREE = (0.0, 10.0, 20.0, 30.0, 40.0, 50.0)
Q_VALUES = {f"q{i}": 100.0 for i in range(1, 7)}


class FakeTrafficGroupCalculator:
    def __init__(self, values=None):
        self.values = dict(Q_VALUES if values is None else values)
        self.calls = []

    def calculate(self, prepared_data, row):
        self.calls.append((prepared_data, row))
        return dict(self.values)


class FakeSimplexProvider:
    def __init__(self, free=FREE, *, fail=False):
        self.free = free
        self.fail = fail
        self.targets = []
        self.solve_calls = []

    @staticmethod
    def target_indices(hour):
        if not 0 <= hour < 24:
            raise ValueError("bad hour")
        if hour in (10, 11):
            return (9, 1, 1, 4, 1, 0)
        return (6, 0, 0, 6, 0, 1)

    def solve_result(self, traffic_values, row, global_time_seconds):
        q = tuple(float(traffic_values[f"q{i}"]) for i in range(1, 7))
        targets = self.target_indices(global_time_seconds // 3600)
        self.solve_calls.append((q, targets, row, global_time_seconds))
        if self.fail:
            raise RuntimeError("solver failed")
        free = (0.0,) * 6 if row > 0 and not any(q) else self.free
        complete = tuple(float(value) for value in (
            base_solution(q) + SIMPLEX_BASIS @ np.asarray(free, dtype=float)
        ))
        return SimplexRampSolution(
            *free,
            complete_flows=complete,
            target_indices=targets,
            target_values=tuple(float(item) for item in targets),
            selected_relative_error=0.25,
            first_stage_feasible_count=1,
            bounded_stage_feasible_count=1,
        )


def _network_config():
    return {
        "traffic_measurement_edges": {
            "eastbound": ["E_NS5", "E_NS6"],
            "northbound": ["N_ES148", "N_ES149"],
            "southbound": ["S_NE12", "S_NE13"],
            "on_ramp_x12_N": ["ES_N56_onramp1.90", "ES_N57_onramp1"],
            "on_ramp_x11_S": ["N_ES152_onramp1.89", "N_ES152_onramp1.762"],
            "on_ramp_x15_E": ["E11.196", "E7"],
            "on_ramp_x16_N": ["E10.25", "E10.138"],
        }
    }


def _expected_ids():
    return {
        "eastbound": "routedist_E_NS_0_100",
        "southbound": "routedist_ES_N_Router123toRouter3_60_40",
        "northbound": "routedist_N_S_Router3toRouter123_30_70",
        "northbound_south_east": "routedist_N_SE_100_0",
        "border": "routedist_equal_EN_S_border",
        "southbound_route": "routedist_S_NE_80_20",
    }


def _provider(*, dataset_id=DATASET_A, calculator=None, simplex=None, known_route_ids=None):
    return GenevaTrafficCalculationProvider(
        dataset_id=dataset_id,
        traffic_group_calculator=calculator or FakeTrafficGroupCalculator(),
        simplex_provider=simplex or FakeSimplexProvider(),
        network_config=_network_config(),
        simulation_config={"fallback_route_percentage": 50},
        known_route_ids=known_route_ids,
    )


class GenevaTrafficCalculationProviderTests(unittest.TestCase):
    def test_dynamic_routing_vehicle_eligibility_is_safe_and_case_sensitive(self):
        self.assertFalse(is_dynamic_routing_vehicle_eligible("caliCar1_E_NS5_0"))
        self.assertFalse(is_dynamic_routing_vehicle_eligible("caliTruck1_E_NS5_0"))
        self.assertFalse(is_dynamic_routing_vehicle_eligible("calibration_vehicle"))
        self.assertTrue(is_dynamic_routing_vehicle_eligible("CALI_vehicle"))
        self.assertTrue(is_dynamic_routing_vehicle_eligible("veh_ordinary"))
        for value in (None, "", "   ", 17, object()):
            self.assertFalse(is_dynamic_routing_vehicle_eligible(value))

    def test_full_simplex_mapping_and_twelve_report_references(self):
        provider = _provider()
        result = provider.result_for_values(Q_VALUES, 0, 0)

        self.assertEqual(result.free_variables, FREE)
        self.assertEqual(FakeSimplexProvider().target_indices(0), result.simplex_target_indices)
        self.assertEqual((result.x11, result.x12, result.x15, result.x16), (10, 20, 40, 50))
        self.assertEqual(result.complete_flows, (20, 40, 100, 0, 80, 0, 40, 130, 50, 80, 10, 20, 70, 30, 40, 50))
        self.assertEqual(tuple(result.reference_values), REFERENCE_FIELDS)
        self.assertEqual(dict(result.reference_values), {
            "f_E_in_ref": 100, "f_N_in_ref": 100, "f_S_in_ref": 100,
            "f_E_out_ref": 100, "f_N_out_ref": 100, "f_S_out_ref": 100,
            "f_on_ramp_x12_N_ref": 20, "f_on_ramp_x11_S_ref": 10,
            "f_on_ramp_x15_E_ref": 40, "f_on_ramp_x16_N_ref": 50,
            "f_off_ramp_x13_S_ref": 70, "f_off_ramp_x9_N_ref": 50,
        })
        self.assertEqual(dict(result.ramp_flows), {
            "N_ES_ramp": 10, "ES_N_ramp": 20,
            "x15_E_ramp": 40, "x16_N_ramp": 50,
        })
        self.assertEqual(dict(result.route_ratio_inputs), {
            "Px4": (0, 100), "Px10": (80, 130), "Px13": (70, 100),
            "Px2": (40, 40), "Px5": (80, 100),
        })
        self.assertAlmostEqual(result.route_ratios["Px10"], 80 / 130)
        with self.assertRaises(TypeError):
            result.ramp_flows["N_ES_ramp"] = 500

    def test_route_percentages_and_all_six_route_ids(self):
        provider = _provider(known_route_ids=list(_expected_ids().values()))
        result = provider.result_for_values(Q_VALUES, 0, 0)
        self.assertEqual(dict(result.route_percentages), {
            "Px4": 0, "Px3": 100,
            "Px10": 60, "Px9": 40,
            "Px13": 70, "Px14": 30,
            "Px2": 100, "Px6": 0,
            "Px5": 80, "Px1": 20,
        })
        self.assertEqual(dict(result.route_ids), _expected_ids())

    def test_fallback_is_only_used_when_original_denominator_is_zero(self):
        values = {f"q{i}": 0.0 for i in range(1, 7)}
        provider = _provider(calculator=FakeTrafficGroupCalculator(values), simplex=FakeSimplexProvider((0,) * 6))
        result = provider.result_for_values(values, 0, 0)
        self.assertEqual(dict(result.route_percentages), {
            "Px4": 50, "Px3": 50, "Px10": 50, "Px9": 50,
            "Px13": 50, "Px14": 50, "Px2": 50, "Px6": 50,
            "Px5": 50, "Px1": 50,
        })

    def test_row_result_is_calculated_once_across_ramp_report_and_routing_consumers(self):
        simplex = FakeSimplexProvider()
        calculator = FakeTrafficGroupCalculator()
        provider = _provider(simplex=simplex, calculator=calculator)
        ramp = provider(Q_VALUES, 0, 0)
        references = provider.reference_values_provider(
            {"synthetic": []}, SimpleNamespace(demand_row_index=0, global_start_time_seconds=0)
        )
        initial = provider.plan_provider(
            None, {"synthetic": []}, RoutingBoundaryContext(0, 0, 0, 0, 0)
        )
        self.assertEqual(ramp, provider.get_cached_result(0).ramp_flows)
        self.assertEqual(references, provider.get_cached_result(0).reference_values)
        self.assertEqual(len(simplex.solve_calls), 1)
        self.assertEqual(len(calculator.calls), 2)  # report and route callbacks verify cached q inputs
        self.assertEqual(set(initial.assignments), {item[0] for item in GENEVA_ROUTE_PAIRS})

    def test_cache_isolated_by_dataset_identity_and_run_lifecycle(self):
        first_solver, second_solver = FakeSimplexProvider(), FakeSimplexProvider()
        first = _provider(dataset_id=DATASET_A, simplex=first_solver)
        second = _provider(dataset_id=DATASET_B, simplex=second_solver)
        self.assertEqual(first.result_for_values(Q_VALUES, 4, 240).dataset_id, DATASET_A)
        self.assertEqual(second.result_for_values(Q_VALUES, 4, 240).dataset_id, DATASET_B)
        self.assertEqual(len(first_solver.solve_calls), 1)
        self.assertEqual(len(second_solver.solve_calls), 1)
        first.reset_run()
        first.result_for_values(Q_VALUES, 4, 240)
        self.assertEqual(len(first_solver.solve_calls), 2)
        first.close()
        with self.assertRaises(GenevaTrafficCalculationError):
            first.result_for_values(Q_VALUES, 4, 240)

    def test_global_row_selects_the_legacy_hour_targets_and_q_order(self):
        simplex = FakeSimplexProvider()
        provider = _provider(simplex=simplex)
        result = provider.result_for_values(Q_VALUES, 600, 36000)
        self.assertEqual(result.hour_index, 10)
        self.assertEqual(result.simplex_target_indices, (9, 1, 1, 4, 1, 0))
        self.assertEqual(simplex.solve_calls[0][0], tuple(Q_VALUES[f"q{i}"] for i in range(1, 7)))

    def test_changed_traffic_inputs_for_cached_row_are_rejected(self):
        provider = _provider()
        provider.result_for_values(Q_VALUES, 0, 0)
        changed = dict(Q_VALUES, q1=101)
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "changed"):
            provider.result_for_values(changed, 0, 0)

    def test_calculator_input_is_used_for_report_callback_and_same_cached_solution(self):
        calculator = FakeTrafficGroupCalculator()
        simplex = FakeSimplexProvider()
        provider = _provider(calculator=calculator, simplex=simplex)
        provider(Q_VALUES, 5, 300)
        refs = provider.reference_values_provider(
            {"data": object()}, SimpleNamespace(demand_row_index=5, global_start_time_seconds=300)
        )
        self.assertEqual(tuple(refs), REFERENCE_FIELDS)
        self.assertEqual(len(simplex.solve_calls), 1)
        self.assertEqual(calculator.calls[0][1], 5)

    def test_solver_failure_is_wrapped_and_not_cached(self):
        simplex = FakeSimplexProvider(fail=True)
        provider = _provider(simplex=simplex)
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "Simplex calculation failed"):
            provider.result_for_values(Q_VALUES, 0, 0)
        self.assertIsNone(provider.get_cached_result(0))

    def test_infeasible_and_nonfinite_simplex_results_are_rejected(self):
        impossible = FakeSimplexProvider((1000, 0, 0, 0, 0, 0))
        provider = _provider(simplex=impossible)
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "infeasible"):
            provider.result_for_values(Q_VALUES, 0, 0)
        nonfinite = FakeSimplexProvider((0, 0, 0, 0, float("inf"), 0))
        provider = _provider(simplex=nonfinite)
        with self.assertRaises(GenevaTrafficCalculationError):
            provider.result_for_values(Q_VALUES, 0, 0)

    def test_invalid_traffic_values_row_and_time_are_rejected(self):
        provider = _provider()
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "Missing"):
            provider({"q1": 1}, 0, 0)
        with self.assertRaises(GenevaTrafficCalculationError):
            provider(dict(Q_VALUES, q3=float("nan")), 0, 0)
        with self.assertRaises(GenevaTrafficCalculationError):
            provider(Q_VALUES, 1440, 86400)
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "global_time_seconds"):
            provider(Q_VALUES, 1, 0)

    def test_invalid_route_percentage_or_unconfigured_route_is_rejected(self):
        with self.assertRaises(GenevaTrafficCalculationError):
            _provider(known_route_ids=["only-one-route"]).result_for_values(Q_VALUES, 0, 0)
        with self.assertRaises(GenevaTrafficCalculationError):
            GenevaTrafficCalculationProvider(
                dataset_id=DATASET_A,
                traffic_group_calculator=FakeTrafficGroupCalculator(),
                simplex_provider=FakeSimplexProvider(),
                network_config=_network_config(),
                simulation_config={"fallback_route_percentage": 55},
            )

    def test_route_provider_separates_initial_setup_and_dynamic_updates(self):
        provider = _provider()
        initial = provider.initial_plan_provider(
            None, {"data": []}, RoutingBoundaryContext(0, 0, 0, 0, 0)
        )
        self.assertTrue(all(not assignment.vehicle_ids for assignment in initial.assignments.values()))
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "separate"):
            provider.initial_plan_provider(
                None, {"data": []}, RoutingBoundaryContext(0, 1, 1, 60, 60)
            )
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "prior row"):
            provider.routing_plan_provider(
                None, {"data": []}, RoutingBoundaryContext(0, 1, 1, 60, 60)
            )

    def test_vehicle_discovery_matches_seven_ingress_edges_and_dynamic_plan(self):
        provider = _provider()
        provider.initial_plan_provider(None, {"data": []}, RoutingBoundaryContext(0, 0, 0, 0, 0))
        pairs = _network_config()["traffic_measurement_edges"]
        current = {pair[0]: [f"veh_{index}"] for index, pair in enumerate(pairs.values())}
        next_ids = {pair[1]: [] for pair in pairs.values()}

        class EdgeAPI:
            def getLastStepVehicleIDs(self, edge_id):
                return current.get(edge_id, next_ids.get(edge_id, []))

        class VehicleAPI:
            def __init__(self):
                self.speed_calls = []

            def getSpeed(self, vehicle_id):
                self.speed_calls.append(vehicle_id)
                return 10.0

        connection = SimpleNamespace(edge=EdgeAPI(), vehicle=VehicleAPI())
        session = SimpleNamespace(connection=connection)
        provider.step_vehicle_discovery(session, 0, 0, 0, 0, 0.25)
        provider.step_vehicle_discovery(session, 0, 0, 0, 1, 0.5)  # not a one-second sample
        plan = provider.routing_plan_provider(
            session, {"data": []}, RoutingBoundaryContext(0, 1, 1, 60, 60)
        )
        expected_sample = tuple(f"veh_{index}" for index in range(7))
        expected = expected_sample + expected_sample  # legacy seed plus boundary append
        eastbound_cohort = plan.assignments["eastbound"].discovered_cohorts[0]
        self.assertEqual(eastbound_cohort.vehicle_ids, expected)
        self.assertEqual(eastbound_cohort.route_id, provider.get_cached_result(0).route_ids["eastbound"])
        self.assertTrue(all(assignment.vehicle_ids == () for assignment in plan.assignments.values()))
        self.assertEqual(connection.vehicle.speed_calls, list(expected_sample))

    def test_calibrator_ids_never_enter_discovered_routing_cohorts(self):
        provider = _provider()
        provider.initial_plan_provider(
            None, {"data": []}, RoutingBoundaryContext(0, 0, 0, 0, 0)
        )
        pairs = _network_config()["traffic_measurement_edges"]
        current = {
            pair[0]: (
                [
                    "caliCar1_E_NS5_0",
                    "caliTruck1_E_NS5_0",
                    "calibration_generated",
                    "veh_ordinary",
                    "CALI_ordinary",
                ] if key == "eastbound" else []
            )
            for key, pair in pairs.items()
        }

        class EdgeAPI:
            @staticmethod
            def getLastStepVehicleIDs(edge_id):
                return current.get(edge_id, [])

        class VehicleAPI:
            @staticmethod
            def getSpeed(_vehicle_id):
                return 10.0

        session = SimpleNamespace(connection=SimpleNamespace(
            edge=EdgeAPI(), vehicle=VehicleAPI()
        ))
        provider.step_vehicle_discovery(session, 0, 0, 0, 0, 0.25)
        plan = provider.routing_plan_provider(
            session, {"data": []}, RoutingBoundaryContext(0, 1, 1, 60, 60)
        )
        cohort_ids = plan.assignments["eastbound"].discovered_cohorts[0].vehicle_ids
        self.assertEqual(
            cohort_ids,
            ("veh_ordinary", "CALI_ordinary", "veh_ordinary", "CALI_ordinary"),
        )
        self.assertFalse(any(value.startswith("cali") for value in cohort_ids))

    def test_reused_ordinary_id_is_discovered_again_in_new_hourly_session(self):
        provider = _provider()
        provider.initial_plan_provider(
            None, {"data": []}, RoutingBoundaryContext(0, 0, 0, 0, 0)
        )
        pairs = _network_config()["traffic_measurement_edges"]
        current = {
            pair[0]: (["veh_reused"] if key == "eastbound" else [])
            for key, pair in pairs.items()
        }

        class EdgeAPI:
            @staticmethod
            def getLastStepVehicleIDs(edge_id):
                return current.get(edge_id, [])

        class VehicleAPI:
            @staticmethod
            def getSpeed(_vehicle_id):
                return 10.0

        session = SimpleNamespace(connection=SimpleNamespace(
            edge=EdgeAPI(), vehicle=VehicleAPI()
        ))
        provider.result_for_values(Q_VALUES, 59, 3540)
        provider.step_vehicle_discovery(session, 0, 59, 59, 0, 3540.25)
        hour_one = provider.initial_plan_provider(
            None, {"data": []}, RoutingBoundaryContext(1, 0, 60, 3600, 0)
        )
        self.assertTrue(all(not item.discovered_cohorts for item in hour_one.assignments.values()))

        provider.step_vehicle_discovery(session, 1, 0, 60, 0, 3600.25)
        next_plan = provider.routing_plan_provider(
            session, {"data": []}, RoutingBoundaryContext(1, 1, 61, 3660, 60)
        )
        self.assertEqual(
            next_plan.assignments["eastbound"].discovered_cohorts[0].vehicle_ids,
            ("veh_reused", "veh_reused"),
        )

    def test_hourly_initial_setup_is_separate_and_starts_a_fresh_session_cohort(self):
        provider = _provider()
        provider.initial_plan_provider(
            None, {"data": []}, RoutingBoundaryContext(0, 0, 0, 0, 0)
        )
        class EmptyEdgeAPI:
            @staticmethod
            def getLastStepVehicleIDs(edge_id):
                return []

        class EmptyVehicleAPI:
            @staticmethod
            def getSpeed(vehicle_id):
                return 0.0

        session = SimpleNamespace(connection=SimpleNamespace(
            edge=EmptyEdgeAPI(), vehicle=EmptyVehicleAPI()
        ))
        # A legitimate prior-hour sample creates a pending row-59 cohort.
        provider.result_for_values(Q_VALUES, 59, 3540)
        provider.step_vehicle_discovery(session, 0, 59, 59, 0, 3540.25)
        self.assertEqual(provider._interval_row, 59)
        # The new SUMO session has a distinct initial callback at global row 60.
        boundary = provider.initial_plan_provider(
            None, {"data": []}, RoutingBoundaryContext(1, 0, 60, 3600, 0)
        )
        self.assertTrue(all(not item.vehicle_ids for item in boundary.assignments.values()))
        provider.step_vehicle_discovery(session, 1, 0, 60, 0, 3600.25)
        next_plan = provider.routing_plan_provider(
            None, {"data": []}, RoutingBoundaryContext(1, 1, 61, 3660, 60)
        )
        self.assertTrue(all(not item.vehicle_ids for item in next_plan.assignments.values()))

    def test_discovery_requires_a_session_owned_connection_and_consistent_time(self):
        provider = _provider()
        provider.initial_plan_provider(None, {"data": []}, RoutingBoundaryContext(0, 0, 0, 0, 0))
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "session-owned"):
            provider.step_vehicle_discovery(None, 0, 0, 0, 0, 0.25)
        session = SimpleNamespace(connection=SimpleNamespace(edge=object(), vehicle=object()))
        with self.assertRaisesRegex(GenevaTrafficCalculationError, "sample_time_seconds"):
            provider.step_vehicle_discovery(session, 0, 0, 0, 0, 1.0)

    def test_discovered_cohort_keeps_its_original_route_after_plan_changes(self):
        class RowChangingCalculator(FakeTrafficGroupCalculator):
            def calculate(self, prepared_data, row):
                self.calls.append((prepared_data, row))
                return dict(Q_VALUES) if row == 0 else {f"q{i}": 0.0 for i in range(1, 7)}

        provider = _provider(calculator=RowChangingCalculator())
        initial = provider.initial_plan_provider(
            None, {"data": []}, RoutingBoundaryContext(0, 0, 0, 0, 0)
        )
        old_route_id = initial.assignments["eastbound"].route_id
        pairs = _network_config()["traffic_measurement_edges"]
        current = {pair[0]: ["veh_first"] if key == "eastbound" else []
                   for key, pair in pairs.items()}

        class EdgeAPI:
            def getLastStepVehicleIDs(self, edge_id):
                return current.get(edge_id, [])

        class VehicleAPI:
            @staticmethod
            def getSpeed(_vehicle_id):
                return 10.0

        session = SimpleNamespace(connection=SimpleNamespace(edge=EdgeAPI(), vehicle=VehicleAPI()))
        provider.step_vehicle_discovery(session, 0, 0, 0, 0, 0.25)
        changed = provider.routing_plan_provider(
            session, {"data": []}, RoutingBoundaryContext(0, 1, 1, 60, 60)
        )
        assignment = changed.assignments["eastbound"]
        self.assertNotEqual(assignment.route_id, old_route_id)
        self.assertEqual(len(assignment.discovered_cohorts), 1)
        self.assertEqual(assignment.discovered_cohorts[0].route_id, old_route_id)
        self.assertEqual(assignment.discovered_cohorts[0].vehicle_ids, ("veh_first", "veh_first"))

    def test_no_global_traci_dependency(self):
        import geneva_traffic_calculation_provider as module
        self.assertFalse(hasattr(module, "traci"))


if __name__ == "__main__":
    unittest.main()
