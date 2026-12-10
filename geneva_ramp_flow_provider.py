"""Geneva Scenario-II Simplex ramp-flow provider.

This module reproduces the legacy two-stage bounded linear-program search in
``functions_DT_GE_live24h`` without importing that side-effectful module.
The solver and random source are injectable so tests can remain isolated.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from typing import Any, Mapping

import numpy as np


class RampFlowError(ValueError):
    """Raised for invalid traffic groups or an unusable Simplex result."""


# Exact A_ub matrix used in both legacy calls to scipy.optimize.linprog.
SIMPLEX_A_UB = np.asarray([
    [-1, 1, 0, 1, 1, 0], [1, -1, 0, -1, 0, 0],
    [1, 0, 0, 0, 0, 0], [-1, 0, 0, 0, 0, 0],
    [1, -1, 0, -1, -1, 0], [0, -1, 0, -1, 0, 0],
    [0, -1, 0, -1, -1, -1], [0, -1, -1, -1, -1, -1],
    [0, 0, 1, 0, 0, 0], [0, 0, 0, 1, 0, 0],
], dtype=float)

SIMPLEX_BASIS = np.asarray([
    [1, -1, 0, -1, -1, 0],
    [-1, 1, 0, 1, 0, 0],
    [-1, 0, 0, 0, 0, 0],
    [1, 0, 0, 0, 0, 0],
    [-1, 1, 0, 1, 1, 0],
    [1, 0, 0, 0, 0, 0],
    [0, 1, 0, 1, 0, 0],
    [0, 1, 0, 1, 1, 1],
    [0, 1, 1, 1, 1, 1],
    [0, 0, -1, 0, 0, 0],
    [0, 1, 0, 0, 0, 0],
    [0, 0, 1, 0, 0, 0],
    [0, 0, 0, -1, 0, 0],
    [0, 0, 0, 1, 0, 0],
    [0, 0, 0, 0, 1, 0],
    [0, 0, 0, 0, 0, 1],
], dtype=float)

_TARGETS_BY_HOUR = {
    **{hour: (9, 0, 1, 6, 2, 0) for hour in (6, 7)},
    **{hour: (9, 0, 1, 3, 2, 0) for hour in (8, 9)},
    **{hour: (9, 1, 1, 4, 1, 0) for hour in (10, 11)},
    **{hour: (5, 0, 0, 9, 0, 0) for hour in (12, 13, 14, 15)},
    **{hour: (5, 0, 2, 7, 0, 2) for hour in (16, 17)},
    **{hour: (6, 1, 1, 7, 0, 1) for hour in (18, 19)},
    **{hour: (6, 1, 1, 6, 0, 1) for hour in (20, 21)},
}
_DEFAULT_TARGETS = (6, 0, 0, 6, 0, 1)


def simplex_rhs(q1: float, q2: float, q3: float, q4: float,
                q5: float, q6: float) -> np.ndarray:
    """Return the legacy b_ub ordering for q1 through q6."""
    return np.asarray([
        q1, 0, q5, q2 - q5, q6 - q1, 0,
        q2 - q1 - q5 + q6, q2 - q1 - q3 - q5 + q6, q3, q4,
    ], dtype=float)


def base_solution(q: tuple[float, ...]) -> np.ndarray:
    """Return the public 16-flow particular solution for ordered ``q1..q6``."""
    q1, q2, q3, q4, q5, q6 = q
    return np.asarray([
        q1, 0, q5, q2 - q5, q6 - q1, 0, 0,
        q2 - q1 - q5 + q6, q2 - q1 - q3 - q5 + q6,
        q3, 0, 0, q4, 0, 0, 0,
    ], dtype=float)


# Backward compatibility for existing project tests and internal callers.
_base_solution = base_solution


def _solver_default(c, *, A_ub, b_ub, bounds=None):
    # Lazy import keeps module import independent of SciPy and enables mocks.
    from scipy.optimize import linprog
    kwargs = {"A_ub": A_ub, "b_ub": b_ub}
    if bounds is not None:
        kwargs["bounds"] = bounds
    return linprog(c, **kwargs)


def _numeric_groups(traffic_values: Mapping[str, Any]) -> tuple[float, ...]:
    if not isinstance(traffic_values, Mapping):
        raise RampFlowError("traffic_values must be a mapping containing q1 through q6.")
    result = []
    for key in (f"q{i}" for i in range(1, 7)):
        value = traffic_values.get(key)
        if isinstance(value, bool) or not isinstance(value, Real):
            raise RampFlowError(f"Traffic group {key} must be numeric; found {value!r}.")
        number = float(value)
        if not math.isfinite(number) or number < 0:
            raise RampFlowError(f"Traffic group {key} must be finite and nonnegative.")
        result.append(number)
    return tuple(result)


@dataclass(frozen=True)
class SimplexRampSolution:
    """Public selected Simplex result, including the full flow solution.

    The first six fields preserve the historical constructor and identify the
    selected free variables. ``complete_flows`` is the selected Xcomplete
    vector in legacy index order; target and solver summary fields expose the
    values needed for downstream validation without a second optimization.
    """

    x6: float
    x11: float
    x12: float
    x14: float
    x15: float
    x16: float
    complete_flows: tuple[float, ...] | None = None
    target_indices: tuple[int, ...] | None = None
    target_values: tuple[float, ...] | None = None
    selected_relative_error: float | None = None
    first_stage_feasible_count: int | None = None
    bounded_stage_feasible_count: int | None = None

    @property
    def free_variables(self) -> tuple[float, float, float, float, float, float]:
        """Selected free variables in the exact legacy order."""
        return (self.x6, self.x11, self.x12, self.x14, self.x15, self.x16)

    def ramp_flows(self) -> dict[str, float]:
        # These are the exact variables passed to the four ramp calibrators.
        return {
            "N_ES_ramp": self.x11,
            "ES_N_ramp": self.x12,
            "x15_E_ramp": self.x15,
            "x16_N_ramp": self.x16,
        }


class GenevaRampFlowProvider:
    """Callable ``SumoCalibratorAdapter`` provider for one demand row.

    The legacy hour/run value selects target bins.  Demand row and global time
    are checked for consistent 60-second, global-row timing before solving.
    ``num_simplex_runs`` is the legacy simulation_config setting (300).
    """

    def __init__(self, num_simplex_runs: int = 300, *, solver=None, random_source=None):
        if isinstance(num_simplex_runs, bool) or not isinstance(num_simplex_runs, int) or num_simplex_runs < 1:
            raise RampFlowError("num_simplex_runs must be a positive integer.")
        self.num_simplex_runs = num_simplex_runs
        self.solver = solver or _solver_default
        self.random = random_source or np.random

    @staticmethod
    def target_indices(hour_index: int) -> tuple[int, ...]:
        if isinstance(hour_index, bool) or not isinstance(hour_index, int) or not 0 <= hour_index < 24:
            raise RampFlowError("hour_index must be an integer from 0 through 23.")
        return _TARGETS_BY_HOUR.get(hour_index, _DEFAULT_TARGETS)

    def __call__(self, traffic_values: Mapping[str, Any], demand_row_index: int,
                 global_time_seconds: int) -> dict[str, float]:
        """Backward-compatible ramp-only callable interface."""
        return self.solve_result(
            traffic_values, demand_row_index, global_time_seconds
        ).ramp_flows()

    def solve_result(self, traffic_values: Mapping[str, Any], demand_row_index: int,
                     global_time_seconds: int) -> SimplexRampSolution:
        """Return the full public result for one global dataset demand row.

        This uses the same randomized search and hour-specific targets as the
        legacy callable. It does not seed or otherwise alter the random source.
        """
        if isinstance(demand_row_index, bool) or not isinstance(demand_row_index, int) or demand_row_index < 0:
            raise RampFlowError("demand_row_index must be a nonnegative integer.")
        if isinstance(global_time_seconds, bool) or not isinstance(global_time_seconds, int) or global_time_seconds < 0:
            raise RampFlowError("global_time_seconds must be a nonnegative integer.")
        if global_time_seconds % 60 or demand_row_index != global_time_seconds // 60:
            raise RampFlowError(
                "demand_row_index must equal global_time_seconds // 60 at a minute boundary."
            )
        q = _numeric_groups(traffic_values)
        targets = self.target_indices(global_time_seconds // 3600)
        return self._solve(q, targets)

    def _solve(self, q: tuple[float, ...], target_indices: tuple[int, ...]) -> SimplexRampSolution:
        rhs = simplex_rhs(*q)
        if not np.all(np.isfinite(rhs)):
            raise RampFlowError("Simplex constraint right-hand side contains non-finite values.")
        first = np.zeros((6, 1), dtype=float)
        last_result = None
        first_stage_has_solution = False
        first_stage_feasible_count = 0
        for iteration in range(self.num_simplex_runs):
            objective = self._objective()
            last_result = self.solver(objective, A_ub=SIMPLEX_A_UB, b_ub=rhs)
            if getattr(last_result, "success", False):
                vector = self._validated_solver_vector(last_result, "first-stage")
                if np.all(_base_solution(q) + SIMPLEX_BASIS @ vector >= 0):
                    if iteration == 0:
                        first[:, 0] = vector
                    else:
                        first = np.column_stack((first, vector))
                    first_stage_has_solution = True
                    first_stage_feasible_count += 1
        if not first_stage_has_solution:
            raise RampFlowError("Legacy first-stage Simplex search produced no feasible successful solve.")
        low = np.min(first, axis=1)
        high = np.max(first, axis=1)
        widths = (high - low) / 9.0
        bins = np.floor(np.asarray([low + k * widths for k in range(10)]).T)
        targets = np.asarray([bins[index, target_indices[index]] for index in range(6)], dtype=float)

        bounded = np.zeros((6, 1), dtype=float)
        last_bounded_result = None
        bounded_solution_count = 0
        randint_func = getattr(self.random, "integers", None) or getattr(self.random, "randint", None)
        if not callable(randint_func):
            raise RampFlowError("Random source must provide an integers() or randint() method.")
        for iteration in range(self.num_simplex_runs):
            sampled_bins = [int(randint_func(0, 10)) for _ in range(6)]
            if any(index < 0 or index >= 10 for index in sampled_bins):
                raise RampFlowError("Random source returned a bin index outside [0, 9].")
            bounds = [
                (math.floor(low[i] + sampled_bins[i] * widths[i]),
                 math.floor(low[i] + sampled_bins[i] * widths[i] + widths[i]))
                for i in range(6)
            ]
            objective = self._objective()
            last_bounded_result = self.solver(
                objective, A_ub=SIMPLEX_A_UB, b_ub=rhs, bounds=bounds
            )
            if getattr(last_bounded_result, "success", False):
                vector = self._validated_solver_vector(last_bounded_result, "bounded-stage")
                if np.all(_base_solution(q) + SIMPLEX_BASIS @ vector >= 0):
                    if bounded_solution_count == 0:
                        bounded[:, 0] = vector
                    else:
                        bounded = np.column_stack((bounded, vector))
                    bounded_solution_count += 1
        if bounded_solution_count == 0:
            raise RampFlowError("Legacy bounded-stage Simplex search produced no feasible successful solve.")
        feasible = bounded
        norm_target = float(np.linalg.norm(targets))
        if not math.isfinite(norm_target):
            raise RampFlowError("Legacy target vector has non-finite norm.")
        if norm_target == 0.0:
            distances = np.linalg.norm(feasible - targets[:, None], axis=0)
            if not np.all(np.isfinite(distances)):
                raise RampFlowError("Feasible-solution distances to zero target are non-finite.")
            selected_index = int(np.argmin(distances))
            chosen = feasible[:, selected_index]
            selected_relative_error = 0.0
        else:
            errors = np.linalg.norm(feasible - targets[:, None], axis=0) / norm_target
            if not np.all(np.isfinite(errors)):
                raise RampFlowError("Legacy feasible-solution relative errors are non-finite.")
            selected_index = int(np.argmin(errors))
            chosen = feasible[:, selected_index]
            selected_relative_error = float(errors[selected_index])
        complete = _base_solution(q) + SIMPLEX_BASIS @ chosen
        if not np.all(np.isfinite(complete)) or np.any(complete < 0):
            raise RampFlowError("Selected Simplex solution is infeasible or non-finite.")
        values = [float(value) for value in chosen]
        if any(not math.isfinite(value) or value < 0 for value in values):
            raise RampFlowError("Selected free variables must be finite and nonnegative.")
        complete_values = tuple(float(value) for value in complete)
        if (not math.isfinite(selected_relative_error)
                or selected_relative_error < 0
                or len(complete_values) != 16):
            raise RampFlowError("Selected Simplex result metadata is invalid.")
        return SimplexRampSolution(
            *values,
            complete_flows=complete_values,
            target_indices=tuple(target_indices),
            target_values=tuple(float(value) for value in targets),
            selected_relative_error=selected_relative_error,
            first_stage_feasible_count=first_stage_feasible_count,
            bounded_stage_feasible_count=bounded_solution_count,
        )

    def _objective(self) -> np.ndarray:
        try:
            objective = np.asarray(
                [self.random.uniform(-1, 1) for _ in range(6)], dtype=float
            )
        except (TypeError, ValueError, OverflowError) as exc:
            raise RampFlowError("Random source returned an invalid Simplex objective.") from exc
        if (objective.shape != (6,) or not np.all(np.isfinite(objective))
                or np.any(objective < -1) or np.any(objective > 1)):
            raise RampFlowError("Simplex objective coefficients must be six finite values in [-1, 1].")
        return objective

    @staticmethod
    def _validated_solver_vector(result: Any, stage: str) -> np.ndarray:
        try:
            vector = np.asarray(result.x, dtype=float)
        except (AttributeError, TypeError, ValueError) as exc:
            raise RampFlowError(f"Simplex {stage} solver returned no numeric vector.") from exc
        if vector.shape != (6,) or not np.all(np.isfinite(vector)) or np.any(vector < 0):
            raise RampFlowError(f"Simplex {stage} solver returned an invalid six-variable vector.")
        return np.round(vector)

