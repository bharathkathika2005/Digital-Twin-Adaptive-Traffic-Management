import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np

from geneva_ramp_flow_provider import (
    GenevaRampFlowProvider,
    RampFlowError,
    SIMPLEX_A_UB,
    SimplexRampSolution,
    simplex_rhs,
)
from sumo_calibrator_adapter import (
    CalibratorAdapterError,
    GenevaCalibratorAdapter,
)
from shared_sumo_evaluation_engine import CalibratorInterval


class FixedRandom:
    def uniform(self, low, high):
        self.assert_range = (low, high)
        return 0.25

    def randint(self, low, high):
        return 0


class GenevaRampFlowProviderTests(unittest.TestCase):
    def setUp(self):
        self.q = {"q1": 100.0, "q2": 200.0, "q3": 100.0,
                  "q4": 100.0, "q5": 50.0, "q6": 150.0}
        self.vector = np.ones(6)
        self.calls = []

        def solver(objective, **kwargs):
            self.calls.append((objective.copy(), kwargs))
            return SimpleNamespace(success=True, x=self.vector.copy())

        self.provider = GenevaRampFlowProvider(
            1, solver=solver, random_source=FixedRandom()
        )

    def test_variable_to_ramp_mapping(self):
        solution = SimplexRampSolution(6, 11, 12, 14, 15, 16)
        self.assertEqual(solution.ramp_flows(), {
            "N_ES_ramp": 11,
            "ES_N_ramp": 12,
            "x15_E_ramp": 15,
            "x16_N_ramp": 16,
        })

    def test_legacy_objective_constraints_and_feasible_result(self):
        flows = self.provider(self.q, 60, 3600)
        self.assertEqual(flows, {
            "N_ES_ramp": 1.0,
            "ES_N_ramp": 1.0,
            "x15_E_ramp": 1.0,
            "x16_N_ramp": 1.0,
        })
        self.assertEqual(len(self.calls), 2)
        objective, first_kwargs = self.calls[0]
        np.testing.assert_array_equal(objective, np.full(6, 0.25))
        self.assertTrue(np.all(objective >= -1) and np.all(objective <= 1))
        np.testing.assert_array_equal(first_kwargs["A_ub"], SIMPLEX_A_UB)
        np.testing.assert_array_equal(
            first_kwargs["b_ub"],
            simplex_rhs(100, 200, 100, 100, 50, 150),
        )
        self.assertNotIn("bounds", first_kwargs)  # scipy legacy default bounds are nonnegative
        self.assertEqual(len(self.calls[1][1]["bounds"]), 6)

    def test_public_solve_result_exposes_selected_full_vector_and_metadata(self):
        from geneva_ramp_flow_provider import SIMPLEX_BASIS, base_solution

        result = self.provider.solve_result(self.q, 60, 3600)
        self.assertIsInstance(result, SimplexRampSolution)
        self.assertEqual(result.free_variables, (1.0,) * 6)
        self.assertEqual(result.target_indices, GenevaRampFlowProvider.target_indices(1))
        self.assertEqual(len(result.target_values), 6)
        self.assertTrue(np.isfinite(result.selected_relative_error))
        self.assertGreaterEqual(result.first_stage_feasible_count, 1)
        self.assertGreaterEqual(result.bounded_stage_feasible_count, 1)
        expected = base_solution(tuple(self.q[f"q{i}"] for i in range(1, 7))) + SIMPLEX_BASIS @ np.ones(6)
        np.testing.assert_array_equal(result.complete_flows, tuple(expected))
        self.assertEqual(result.ramp_flows(), {
            "N_ES_ramp": 1.0, "ES_N_ramp": 1.0,
            "x15_E_ramp": 1.0, "x16_N_ramp": 1.0,
        })

    def test_legacy_constraint_coefficients_and_null_space_basis(self):
        expected_a = [
            [-1, 1, 0, 1, 1, 0], [1, -1, 0, -1, 0, 0],
            [1, 0, 0, 0, 0, 0], [-1, 0, 0, 0, 0, 0],
            [1, -1, 0, -1, -1, 0], [0, -1, 0, -1, 0, 0],
            [0, -1, 0, -1, -1, -1], [0, -1, -1, -1, -1, -1],
            [0, 0, 1, 0, 0, 0], [0, 0, 0, 1, 0, 0],
        ]
        np.testing.assert_array_equal(SIMPLEX_A_UB, np.asarray(expected_a))
        from geneva_ramp_flow_provider import SIMPLEX_BASIS, _base_solution
        expected_columns = [
            [1, -1, -1, 1, -1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            [-1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0, 0, 0, 0, 1, -1, 0, 1, 0, 0, 0, 0],
            [-1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 0, 0, -1, 1, 0, 0],
            [-1, 0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0, 1, 0],
            [0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0, 0, 0, 1],
        ]
        np.testing.assert_array_equal(SIMPLEX_BASIS, np.asarray(expected_columns).T)
        expected_complete = np.asarray([
            [100], [0], [50], [150], [50], [0], [0], [200],
            [100], [100], [0], [0], [100], [0], [0], [0],
        ], dtype=float) + SIMPLEX_BASIS @ np.ones(6)
        np.testing.assert_array_equal(
            _base_solution((100, 200, 100, 100, 50, 150))[:, None] + SIMPLEX_BASIS @ np.ones(6),
            expected_complete,
        )

    def test_hour_target_indices_match_legacy_run_mapping(self):
        self.assertEqual(GenevaRampFlowProvider.target_indices(6), (9, 0, 1, 6, 2, 0))
        self.assertEqual(GenevaRampFlowProvider.target_indices(12), (5, 0, 0, 9, 0, 0))
        self.assertEqual(GenevaRampFlowProvider.target_indices(23), (6, 0, 0, 6, 0, 1))
        with self.assertRaises(RampFlowError):
            GenevaRampFlowProvider.target_indices(24)

    def test_missing_non_numeric_and_non_finite_groups_are_rejected(self):
        for bad in (
            {key: value for key, value in self.q.items() if key != "q3"},
            {**self.q, "q3": "100"},
            {**self.q, "q3": float("nan")},
            {**self.q, "q3": float("inf")},
            {**self.q, "q3": -1},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(RampFlowError):
                    self.provider(bad, 0, 0)

    def test_row_and_time_must_match_minute_clock(self):
        with self.assertRaises(RampFlowError):
            self.provider(self.q, 1, 0)
        with self.assertRaises(RampFlowError):
            self.provider(self.q, 1, 61)

    def test_solver_failure_and_infeasible_solution_do_not_fabricate_flows(self):
        failing = GenevaRampFlowProvider(
            1,
            solver=lambda *_args, **_kwargs: SimpleNamespace(success=False, x=None),
            random_source=FixedRandom(),
        )
        with self.assertRaisesRegex(RampFlowError, "first-stage"):
            failing(self.q, 0, 0)

        infeasible_vector = np.asarray([1000, 0, 0, 0, 0, 0], dtype=float)
        infeasible = GenevaRampFlowProvider(
            1,
            solver=lambda *_args, **_kwargs: SimpleNamespace(success=True, x=infeasible_vector),
            random_source=FixedRandom(),
        )
        with self.assertRaisesRegex(RampFlowError, "no feasible"):
            infeasible(self.q, 0, 0)

    def test_invalid_solver_shape_and_nonfinite_result_are_rejected(self):
        for vector in ([1, 2], [1, 1, 1, 1, 1, float("inf")]):
            provider = GenevaRampFlowProvider(
                1,
                solver=lambda *_args, _vector=vector, **_kwargs: SimpleNamespace(
                    success=True, x=_vector
                ),
                random_source=FixedRandom(),
            )
            with self.assertRaises(RampFlowError):
                provider(self.q, 0, 0)

    def test_zero_target_norm_selects_zero_vector_candidate(self):
        zero_q = {f"q{i}": 0.0 for i in range(1, 7)}
        zero_solver = GenevaRampFlowProvider(
            1,
            solver=lambda *_args, **_kwargs: SimpleNamespace(success=True, x=np.zeros(6)),
            random_source=FixedRandom(),
        )
        solution = zero_solver.solve_result(zero_q, 0, 0)
        self.assertEqual(solution.free_variables, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        self.assertEqual(solution.selected_relative_error, 0.0)

    def test_zero_target_norm_with_multiple_candidates_selects_minimum_absolute_distance(self):
        call_count = [0]

        def multi_solver(c, *args, **kwargs):
            call_count[0] += 1
            if "bounds" in kwargs:  # bounded stage
                # return nonzero vector first (index 0), then zero vector (index 1)
                if call_count[0] % 2 == 0:
                    return SimpleNamespace(success=True, x=np.array([5.0, 0.0, 0.0, 0.0, 0.0, 0.0]))
                else:
                    return SimpleNamespace(success=True, x=np.zeros(6))
            else:  # first stage
                return SimpleNamespace(success=True, x=np.zeros(6))

        q_large = {"q1": 1000.0, "q2": 2000.0, "q3": 1000.0, "q4": 1000.0, "q5": 1000.0, "q6": 1000.0}
        provider = GenevaRampFlowProvider(
            2,
            solver=multi_solver,
            random_source=FixedRandom(),
        )
        sol = provider.solve_result(q_large, 0, 0)
        self.assertEqual(sol.free_variables, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        self.assertEqual(sol.selected_relative_error, 0.0)

    def test_nonzero_target_norm_preserves_relative_error(self):
        # When candidate is different from target, relative error is nonzero and calculated by norm(diff)/norm_target
        # c = [2, 2, 2, 2, 2, 2], target = [1, 1, 1, 1, 1, 1]
        # diff = [1, 1, 1, 1, 1, 1], norm_diff = sqrt(6), norm_target = sqrt(6) -> rel_err = 1.0
        call_count = [0]

        def solver(objective, **kwargs):
            call_count[0] += 1
            if "bounds" in kwargs:
                return SimpleNamespace(success=True, x=np.full(6, 2.0))
            return SimpleNamespace(success=True, x=np.ones(6))

        provider = GenevaRampFlowProvider(1, solver=solver, random_source=FixedRandom())
        solution = provider.solve_result(self.q, 0, 0)
        self.assertAlmostEqual(solution.selected_relative_error, 1.0)
        self.assertEqual(solution.target_values, (1.0, 1.0, 1.0, 1.0, 1.0, 1.0))

    def test_nonfinite_target_norm_raises_ramp_flow_error(self):
        provider = GenevaRampFlowProvider(1, random_source=FixedRandom())
        # If solver produces non-finite values in bounded stage:
        provider.solver = lambda *_args, **_kwargs: SimpleNamespace(
            success=True, x=np.array([float("nan"), 0.0, 0.0, 0.0, 0.0, 0.0])
        )
        with self.assertRaises(RampFlowError):
            provider(self.q, 0, 0)

    def test_output_is_accepted_by_calibrator_adapter_ramp_contract(self):
        root = Path(__file__).resolve().parent
        with (root / "network_config.json").open(encoding="utf-8") as handle:
            network = json.load(handle)
        with (root / "simulation_config.json").open(encoding="utf-8") as handle:
            simulation = json.load(handle)

        class Calculator:
            def calculate(self, _prepared, _row):
                return {f"q{i}": 1.0 for i in range(1, 7)} | {
                    key: 1.0 for key in (
                        "v_E_ref", "v_E_ref_in", "v_N_ref", "v_N_ref_in",
                        "v_S_ref", "v_S_ref_in",
                    )
                }

        adapter = GenevaCalibratorAdapter(
            network_config=network,
            simulation_config=simulation,
            traffic_group_calculator=Calculator(),
            ramp_flow_provider=self.provider,
            project_root=root,
        )
        ramp_flows = self.provider(self.q, 0, 0)
        prepared = {detector: [[0.0, 0.0, 0.0, 0.0]] for group in (
            network["calibrator_input_mapping"].values()
        ) for detector in group}
        flows = adapter._build_flows(prepared, 0, 0.0, 60.0, ramp_flows)
        self.assertEqual(len(flows), 14)
        by_id = {flow.calibrator_id: flow for flow in flows}
        self.assertEqual(by_id["caliCar1_N_ES_onRamp1"].flow_per_hour, ramp_flows["N_ES_ramp"])
        self.assertEqual(by_id["caliCar1_ES_N_onRamp1"].flow_per_hour, ramp_flows["ES_N_ramp"])
        self.assertEqual(by_id["caliCar1_x15_E_onRamp"].flow_per_hour, ramp_flows["x15_E_ramp"])
        self.assertEqual(by_id["caliCar1_x16_N_onRamp"].flow_per_hour, ramp_flows["x16_N_ramp"])

    def test_simplex_failure_prevents_all_calibrator_updates_for_interval(self):
        root = Path(__file__).resolve().parent
        with (root / "network_config.json").open(encoding="utf-8") as handle:
            network = json.load(handle)
        with (root / "simulation_config.json").open(encoding="utf-8") as handle:
            simulation = json.load(handle)

        class Calculator:
            def calculate(self, _prepared, _row):
                return {f"q{i}": 1.0 for i in range(1, 7)} | {
                    key: 1.0 for key in (
                        "v_E_ref", "v_E_ref_in", "v_N_ref", "v_N_ref_in",
                        "v_S_ref", "v_S_ref_in",
                    )
                }

        set_flow_calls = []
        connection = SimpleNamespace(
            calibrator=SimpleNamespace(
                setFlow=lambda *args, **kwargs: set_flow_calls.append((args, kwargs))
            )
        )
        def failed_provider(*_args):
            raise RampFlowError("synthetic infeasible solve")

        adapter = GenevaCalibratorAdapter(
            network_config=network,
            simulation_config=simulation,
            traffic_group_calculator=Calculator(),
            ramp_flow_provider=failed_provider,
            project_root=root,
        )
        prepared = {detector: [[0.0, 0.0, 0.0, 0.0]] for group in (
            network["calibrator_input_mapping"].values()
        ) for detector in group}
        with self.assertRaisesRegex(CalibratorAdapterError, "Ramp flow calculation failed"):
            adapter.update(
                SimpleNamespace(connection=connection), prepared, 0, 60,
                CalibratorInterval.for_minute(1),
            )
        self.assertEqual(set_flow_calls, [])

    def test_default_rng_integers_generator_compatibility(self):
        gen = np.random.default_rng(42)
        provider = GenevaRampFlowProvider(num_simplex_runs=1, solver=self.provider.solver, random_source=gen)
        result = provider.solve_result(self.q, 0, 0)
        self.assertIsInstance(result, SimplexRampSolution)
        self.assertEqual(len(result.ramp_flows()), 4)

    def test_randomstate_randint_compatibility(self):
        rs = np.random.RandomState(42)
        provider = GenevaRampFlowProvider(num_simplex_runs=1, solver=self.provider.solver, random_source=rs)
        result = provider.solve_result(self.q, 0, 0)
        self.assertIsInstance(result, SimplexRampSolution)
        self.assertEqual(len(result.ramp_flows()), 4)

    def test_missing_integer_sampling_method_raises_ramp_flow_error(self):
        class InvalidRandom:
            def uniform(self, low, high):
                return 0.25

        provider = GenevaRampFlowProvider(num_simplex_runs=1, solver=self.provider.solver, random_source=InvalidRandom())
        with self.assertRaisesRegex(RampFlowError, "must provide an integers\\(\\) or randint\\(\\) method"):
            provider.solve_result(self.q, 0, 0)


if __name__ == "__main__":
    unittest.main()
