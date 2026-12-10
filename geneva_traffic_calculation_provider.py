"""Reusable, run-scoped Geneva traffic/Simplex and route-plan calculations.

This module extracts the deterministic mappings around the legacy randomized
Simplex search.  It does not import SUMO or TraCI.  SUMO vehicle discovery is
performed only through an explicitly supplied session connection by
``step_vehicle_discovery``.

One provider instance belongs to one dataset/run.  The ramp-flow callback,
report-reference callback, and routing callbacks share the same immutable
per-row ``GenevaTrafficCalculationResult`` and therefore cannot perform
separate randomized optimizations for the same row.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from pathlib import Path
import re
from threading import RLock
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from geneva_ramp_flow_provider import (
    SIMPLEX_A_UB,
    SIMPLEX_BASIS,
    SimplexRampSolution,
    base_solution,
)
from shared_sumo_evaluation_engine import RoutingBoundaryContext
from sumo_dynamic_routing_adapter import (
    GENEVA_ROUTE_PAIRS,
    GenevaRoutingPlan,
    RoutingCohort,
    RoutingAssignment,
    is_dynamic_routing_vehicle_eligible,
)


class GenevaTrafficCalculationError(ValueError):
    """Raised when a row, Simplex result, route plan, or discovery is invalid."""


Q_KEYS = tuple(f"q{i}" for i in range(1, 7))
REFERENCE_FIELDS = (
    "f_E_in_ref", "f_N_in_ref", "f_S_in_ref",
    "f_E_out_ref", "f_N_out_ref", "f_S_out_ref",
    "f_on_ramp_x12_N_ref", "f_on_ramp_x11_S_ref",
    "f_on_ramp_x15_E_ref", "f_on_ramp_x16_N_ref",
    "f_off_ramp_x13_S_ref", "f_off_ramp_x9_N_ref",
)
ROUTE_KEYS = tuple(item[0] for item in GENEVA_ROUTE_PAIRS)
DISCOVERY_EDGE_KEYS = (
    "eastbound", "northbound", "southbound", "on_ramp_x12_N",
    "on_ramp_x11_S", "on_ramp_x15_E", "on_ramp_x16_N",
)
_DATASET_ID_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_NUMERIC_TOLERANCE = 1e-8


def _finite_nonnegative(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise GenevaTrafficCalculationError(f"{label} must be numeric; found {value!r}.")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise GenevaTrafficCalculationError(f"{label} must be finite and nonnegative; found {value!r}.")
    return number


def _row_index(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < 1440:
        raise GenevaTrafficCalculationError(
            "demand_row_index must be an integer demand row from 0 through 1439."
        )
    return value


def _q_tuple(values: Mapping[str, Any]) -> tuple[float, ...]:
    if not isinstance(values, Mapping):
        raise GenevaTrafficCalculationError("Traffic values must be a mapping containing q1 through q6.")
    missing = [key for key in Q_KEYS if key not in values]
    if missing:
        raise GenevaTrafficCalculationError(f"Missing required traffic groups: {missing}.")
    return tuple(_finite_nonnegative(values[key], key) for key in Q_KEYS)


@dataclass(frozen=True)
class GenevaTrafficCalculationResult:
    """Immutable result and intermediates for one dataset demand row.

    ``complete_flows`` preserves Xcomplete indices 0..15.  Mapping fields are
    immutable proxies; sequence values are tuples.  The twelve report
    references follow ``geneva_hourly_report_adapter.REFERENCE_FIELDS`` order.
    """

    dataset_id: str
    demand_row_index: int
    global_time_seconds: int
    hour_index: int
    traffic_groups: tuple[float, float, float, float, float, float]
    simplex_target_indices: tuple[int, int, int, int, int, int]
    simplex_target_values: tuple[float, float, float, float, float, float]
    free_variables: tuple[float, float, float, float, float, float]
    complete_flows: tuple[float, ...]
    ramp_flows: Mapping[str, float]
    reference_values: Mapping[str, float]
    route_ratio_inputs: Mapping[str, tuple[float, float]]
    route_ratios: Mapping[str, float | None]
    route_percentages: Mapping[str, float]
    route_ids: Mapping[str, str]

    @property
    def x11(self) -> float:
        return self.free_variables[1]

    @property
    def x12(self) -> float:
        return self.free_variables[2]

    @property
    def x15(self) -> float:
        return self.free_variables[4]

    @property
    def x16(self) -> float:
        return self.free_variables[5]


class GenevaTrafficCalculationProvider:
    """Provide shared row results and callbacks for Geneva consumers.

    ``simplex_provider`` is the existing ``GenevaRampFlowProvider`` and must
    expose its public ``solve_result`` interface. The provider validates that
    interface's complete vector against the public basis and q inputs.
    ``traffic_group_calculator`` must implement ``calculate(prepared_data,
    row_index)``.  Instantiate a new provider per evaluation run; ``close``
    clears all row and vehicle-discovery state.
    """

    def __init__(
        self,
        *,
        dataset_id: str,
        traffic_group_calculator: Any,
        simplex_provider: Any,
        network_config: Mapping[str, Any],
        simulation_config: Mapping[str, Any],
        step_length_seconds: float = 0.25,
        measurement_interval_seconds: int = 1,
        known_route_ids: Sequence[str] | None = None,
    ) -> None:
        if not isinstance(dataset_id, str) or not _DATASET_ID_PATTERN.fullmatch(dataset_id):
            raise GenevaTrafficCalculationError("dataset_id must be a lowercase 64-character SHA-256 ID.")
        if not callable(getattr(traffic_group_calculator, "calculate", None)):
            raise GenevaTrafficCalculationError("traffic_group_calculator must provide calculate(prepared_data, row).")
        if not callable(getattr(simplex_provider, "solve_result", None)):
            raise GenevaTrafficCalculationError(
                "simplex_provider must provide the public solve_result(traffic_values, row, global_time) method."
            )
        if not isinstance(network_config, Mapping) or not isinstance(simulation_config, Mapping):
            raise GenevaTrafficCalculationError("network_config and simulation_config must be mappings.")
        if isinstance(step_length_seconds, bool) or not isinstance(step_length_seconds, Real):
            raise GenevaTrafficCalculationError("step_length_seconds must be positive and numeric.")
        self.step_length_seconds = float(step_length_seconds)
        if not math.isfinite(self.step_length_seconds) or self.step_length_seconds <= 0:
            raise GenevaTrafficCalculationError("step_length_seconds must be finite and positive.")
        if (isinstance(measurement_interval_seconds, bool)
                or not isinstance(measurement_interval_seconds, int)
                or measurement_interval_seconds <= 0):
            raise GenevaTrafficCalculationError("measurement_interval_seconds must be a positive integer.")
        steps_per_measurement = measurement_interval_seconds / self.step_length_seconds
        if not steps_per_measurement.is_integer():
            raise GenevaTrafficCalculationError("Measurement interval must be an integer number of SUMO steps.")
        self.steps_per_measurement = int(steps_per_measurement)
        self.dataset_id = dataset_id
        self.traffic_group_calculator = traffic_group_calculator
        self.simplex_provider = simplex_provider
        self.network_config = network_config
        self.simulation_config = simulation_config
        self._fallback_percentage = self._validate_percentage(
            simulation_config.get("fallback_route_percentage"),
            "simulation_config.fallback_route_percentage",
        )
        self._discovery_pairs = self._validate_discovery_pairs(
            network_config.get("traffic_measurement_edges")
        )
        supplied_routes = None if known_route_ids is None else frozenset(known_route_ids)
        if supplied_routes is not None and any(not isinstance(item, str) or not item for item in supplied_routes):
            raise GenevaTrafficCalculationError("known_route_ids must contain non-empty strings.")
        self.known_route_ids = supplied_routes
        self._cache: dict[tuple[str, int], GenevaTrafficCalculationResult] = {}
        self._lock = RLock()
        self._old_vehicle_ids = {key: [] for key in DISCOVERY_EDGE_KEYS}
        self._interval_route_cohorts: dict[str, list[str]] = {
            key: [] for key in ROUTE_KEYS
        }
        self._interval_route_ids: dict[str, str] | None = None
        self._interval_row: int | None = None
        self._active_hour: int | None = None
        self._closed = False

    @staticmethod
    def _validate_percentage(value: Any, label: str) -> float:
        number = _finite_nonnegative(value, label)
        if number > 100 or number % 10 != 0:
            raise GenevaTrafficCalculationError(f"{label} must be one of 0, 10, ..., 100.")
        return number

    @staticmethod
    def _validate_discovery_pairs(raw: Any) -> Mapping[str, tuple[str, str]]:
        if not isinstance(raw, Mapping):
            raise GenevaTrafficCalculationError("network_config.traffic_measurement_edges must be a mapping.")
        result = {}
        for key in DISCOVERY_EDGE_KEYS:
            pair = raw.get(key)
            if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                    or any(not isinstance(edge, str) or not edge.strip() for edge in pair)):
                raise GenevaTrafficCalculationError(
                    f"traffic_measurement_edges[{key!r}] must contain an entry edge and a next edge."
                )
            result[key] = (pair[0], pair[1])
        return MappingProxyType(result)

    def _ensure_open(self) -> None:
        if self._closed:
            raise GenevaTrafficCalculationError("This run-scoped Geneva provider is closed.")

    @staticmethod
    def _validate_coordinates(row: int, global_time: Any) -> tuple[int, int]:
        row = _row_index(row)
        if isinstance(global_time, bool) or not isinstance(global_time, int) or global_time != row * 60:
            raise GenevaTrafficCalculationError(
                "global_time_seconds must equal demand_row_index * 60 at a decision boundary."
            )
        return row, global_time

    def _new_result(self, q: tuple[float, ...], row: int) -> GenevaTrafficCalculationResult:
        hour = row // 60
        try:
            traffic_values = {key: value for key, value in zip(Q_KEYS, q)}
            solution = self.simplex_provider.solve_result(
                traffic_values, row, row * 60
            )
        except GenevaTrafficCalculationError:
            raise
        except Exception as exc:
            raise GenevaTrafficCalculationError(
                f"Simplex calculation failed for dataset row {row}: {exc}"
            ) from exc
        if not isinstance(solution, SimplexRampSolution):
            raise GenevaTrafficCalculationError(
                "Public solve_result() must return SimplexRampSolution."
            )

        free = tuple(_finite_nonnegative(value, f"free variable {index}")
                     for index, value in enumerate(solution.free_variables))
        if len(free) != 6:
            raise GenevaTrafficCalculationError("Public Simplex result must contain six selected free variables.")
        targets = solution.target_indices
        target_values = solution.target_values
        if (not isinstance(targets, tuple) or len(targets) != 6 or any(
                isinstance(item, bool) or not isinstance(item, int) or not 0 <= item < 10
                for item in targets)):
            raise GenevaTrafficCalculationError("Public Simplex result has invalid target-bin metadata.")
        if (not isinstance(target_values, tuple) or len(target_values) != 6
                or any(not isinstance(value, Real) or not math.isfinite(float(value)) for value in target_values)):
            raise GenevaTrafficCalculationError("Public Simplex result has invalid target-value metadata.")
        target_values = tuple(float(value) for value in target_values)
        selected_error = solution.selected_relative_error
        if (isinstance(selected_error, bool) or not isinstance(selected_error, Real)
                or not math.isfinite(float(selected_error)) or float(selected_error) < 0):
            raise GenevaTrafficCalculationError("Public Simplex result has invalid selected relative error.")
        for name, count in (("first stage", solution.first_stage_feasible_count),
                            ("bounded stage", solution.bounded_stage_feasible_count)):
            if isinstance(count, bool) or not isinstance(count, int) or count < 1:
                raise GenevaTrafficCalculationError(
                    f"Public Simplex result has invalid {name} feasible-solution count."
                )

        import numpy as np
        free_array = np.asarray(free, dtype=float)
        rhs = np.asarray([q[0], 0, q[4], q[1] - q[4], q[5] - q[0], 0,
                          q[1] - q[0] - q[4] + q[5],
                          q[1] - q[0] - q[2] - q[4] + q[5], q[2], q[3]], dtype=float)
        if not np.all(np.isfinite(rhs)) or np.any(SIMPLEX_A_UB @ free_array - rhs > _NUMERIC_TOLERANCE):
            raise GenevaTrafficCalculationError(
                f"Simplex free-variable result is infeasible for dataset row {row}."
            )
        reconstructed = np.asarray(base_solution(q), dtype=float) + SIMPLEX_BASIS @ free_array
        supplied_complete = solution.complete_flows
        if (not isinstance(supplied_complete, tuple) or len(supplied_complete) != 16
                or any(isinstance(value, bool) or not isinstance(value, Real)
                       or not math.isfinite(float(value)) for value in supplied_complete)):
            raise GenevaTrafficCalculationError(f"Xcomplete is malformed or non-finite for dataset row {row}.")
        complete_array = np.asarray(supplied_complete, dtype=float)
        if (not np.allclose(reconstructed, complete_array, rtol=0.0, atol=1e-9)
                or np.any(complete_array < 0)):
            raise GenevaTrafficCalculationError(f"Xcomplete is infeasible for dataset row {row}.")
        complete = tuple(float(value) for value in complete_array)

        percentages: dict[str, float] = {}
        ratio_inputs: dict[str, tuple[float, float]] = {}
        ratios: dict[str, float | None] = {}
        def split(name: str, numerator: float, denominator: float, first: str, second: str) -> None:
            ratio_inputs[name] = (numerator, denominator)
            if denominator == 0:
                first_value = self._fallback_percentage
                ratios[name] = None
            else:
                ratio = numerator / denominator
                if not math.isfinite(ratio) or ratio < -_NUMERIC_TOLERANCE or ratio > 1 + _NUMERIC_TOLERANCE:
                    raise GenevaTrafficCalculationError(
                        f"Route ratio {name}={ratio!r} is inconsistent with its feasible flow inputs."
                    )
                ratios[name] = ratio
                # Match legacy np.round(10 * ratio) * 10 (NumPy ties-to-even).
                first_value = float(np.round(10 * ratio) * 10)
            percentages[first] = self._validate_percentage(first_value, first)
            percentages[second] = self._validate_percentage(100 - first_value, second)

        split("Px4", complete[3], q[1], "Px4", "Px3")
        split("Px10", complete[9], complete[7], "Px10", "Px9")
        split("Px13", complete[12], q[3], "Px13", "Px14")
        split("Px2", complete[1], complete[6], "Px2", "Px6")
        split("Px5", complete[4], q[5], "Px5", "Px1")

        def route(prefix: str, first: str, second: str) -> str:
            return f"{prefix}_{int(percentages[first])}_{int(percentages[second])}"

        route_ids = {
            "eastbound": route("routedist_E_NS", "Px4", "Px3"),
            "southbound": route("routedist_ES_N_Router123toRouter3", "Px10", "Px9"),
            "northbound": route("routedist_N_S_Router3toRouter123", "Px14", "Px13"),
            "northbound_south_east": route("routedist_N_SE", "Px2", "Px6"),
            "border": "routedist_equal_EN_S_border",
            "southbound_route": route("routedist_S_NE", "Px5", "Px1"),
        }
        if set(route_ids) != set(ROUTE_KEYS) or any(not value for value in route_ids.values()):
            raise GenevaTrafficCalculationError("Route calculation did not produce all six route IDs.")
        if self.known_route_ids is not None:
            unknown = {key: value for key, value in route_ids.items() if value not in self.known_route_ids}
            if unknown:
                raise GenevaTrafficCalculationError(f"Calculated route IDs are absent from configured routes: {unknown}.")

        # Preserve the report's original fields and units (traffic-group flow
        # units for q, Simplex flow units for x and Xcomplete references).
        references = {
            "f_E_in_ref": q[1], "f_N_in_ref": q[3], "f_S_in_ref": q[5],
            "f_E_out_ref": q[0], "f_N_out_ref": q[2], "f_S_out_ref": q[4],
            "f_on_ramp_x12_N_ref": free[2], "f_on_ramp_x11_S_ref": free[1],
            "f_on_ramp_x15_E_ref": free[4], "f_on_ramp_x16_N_ref": free[5],
            "f_off_ramp_x13_S_ref": complete[12], "f_off_ramp_x9_N_ref": complete[8],
        }
        ramp_flows = {
            "N_ES_ramp": free[1], "ES_N_ramp": free[2],
            "x15_E_ramp": free[4], "x16_N_ramp": free[5],
        }
        return GenevaTrafficCalculationResult(
            dataset_id=self.dataset_id,
            demand_row_index=row,
            global_time_seconds=row * 60,
            hour_index=hour,
            traffic_groups=q,
            simplex_target_indices=targets,
            simplex_target_values=target_values,
            free_variables=free,
            complete_flows=complete,
            ramp_flows=MappingProxyType(ramp_flows),
            reference_values=MappingProxyType(references),
            route_ratio_inputs=MappingProxyType(ratio_inputs),
            route_ratios=MappingProxyType(ratios),
            route_percentages=MappingProxyType(percentages),
            route_ids=MappingProxyType(route_ids),
        )

    def result_for_values(self, traffic_values: Mapping[str, Any], row: int,
                          global_time_seconds: int) -> GenevaTrafficCalculationResult:
        """Get/cache one result from already-calculated q1..q6 values."""
        self._ensure_open()
        row, _ = self._validate_coordinates(row, global_time_seconds)
        q = _q_tuple(traffic_values)
        key = (self.dataset_id, row)
        with self._lock:
            existing = self._cache.get(key)
            if existing is not None:
                if existing.traffic_groups != q:
                    raise GenevaTrafficCalculationError(
                        f"Traffic groups changed for cached dataset row {row}; refusing stale result reuse."
                    )
                return existing
            result = self._new_result(q, row)
            self._cache[key] = result
            return result

    def result_for_data(self, prepared_data: Mapping[str, Any], row: int,
                        global_time_seconds: int | None = None) -> GenevaTrafficCalculationResult:
        """Get/cache one result after calculating q groups from prepared data."""
        self._ensure_open()
        row = _row_index(row)
        global_time_seconds = row * 60 if global_time_seconds is None else global_time_seconds
        try:
            values = self.traffic_group_calculator.calculate(prepared_data, row)
        except Exception as exc:
            raise GenevaTrafficCalculationError(
                f"Could not calculate traffic groups for dataset row {row}: {exc}"
            ) from exc
        return self.result_for_values(values, row, global_time_seconds)

    def __call__(self, traffic_values: Mapping[str, Any], demand_row_index: int,
                 global_time_seconds: int) -> Mapping[str, float]:
        """Ramp-flow callback matching ``GenevaCalibratorAdapter``."""
        return self.result_for_values(
            traffic_values, demand_row_index, global_time_seconds
        ).ramp_flows

    def reference_values_provider(self, prepared_data: Mapping[str, Any], event: Any) -> Mapping[str, float]:
        """Callback matching ``GenevaHourlyReportAdapter``'s provider contract."""
        row = getattr(event, "demand_row_index", None)
        global_time = getattr(event, "global_start_time_seconds", None)
        if isinstance(row, bool) or not isinstance(row, int):
            raise GenevaTrafficCalculationError("Report event must expose an integer demand_row_index.")
        result = self.result_for_data(prepared_data, row, global_time)
        if tuple(result.reference_values) != REFERENCE_FIELDS:
            raise GenevaTrafficCalculationError("Cached result does not contain the twelve ordered report references.")
        return result.reference_values

    def step_vehicle_discovery(self, session: Any, hour_index: int, minute_index: int,
                               demand_row_index: int, step_index: int,
                               sample_time_seconds: float) -> None:
        """Collect legacy new-vehicle IDs on the seven ingress detector pairs.

        Call this alongside the shared engine's per-step observation callback.
        It samples at the legacy one-second cadence (indices 0, 4, ... for a
        0.25-second step), keeps IDs in edge order without de-duplication, and
        applies the same old-ID departure filter as ``edgeVehParameters``.
        Every discovered ID is recorded under the route plan cached for its
        demand row. The first measurement sample in each interval is retained
        twice, matching the legacy cohort initialization plus append behavior.
        The separate dynamic route-plan callback delivers the closed cohort at
        the next boundary without replacing its discovery-time route IDs.
        """
        self._ensure_open()
        row = _row_index(demand_row_index)
        if (isinstance(hour_index, bool) or not isinstance(hour_index, int)
                or isinstance(minute_index, bool) or not isinstance(minute_index, int)
                or not 0 <= hour_index < 24 or not 0 <= minute_index < 60
                or row != hour_index * 60 + minute_index):
            raise GenevaTrafficCalculationError("Vehicle-discovery hour, minute, and demand row disagree.")
        if isinstance(step_index, bool) or not isinstance(step_index, int) or step_index < 0:
            raise GenevaTrafficCalculationError("step_index must be a nonnegative integer.")
        if step_index % self.steps_per_measurement:
            return
        expected_time = row * 60 + (step_index + 1) * self.step_length_seconds
        if (isinstance(sample_time_seconds, bool) or not isinstance(sample_time_seconds, Real)
                or not math.isclose(float(sample_time_seconds), expected_time, rel_tol=0, abs_tol=1e-9)):
            raise GenevaTrafficCalculationError("sample_time_seconds does not match the configured simulation step.")
        connection = getattr(session, "connection", None)
        edge_api = getattr(connection, "edge", None)
        vehicle_api = getattr(connection, "vehicle", None)
        get_ids = getattr(edge_api, "getLastStepVehicleIDs", None)
        get_speed = getattr(vehicle_api, "getSpeed", None)
        if connection is None or not callable(get_ids) or not callable(get_speed):
            raise GenevaTrafficCalculationError(
                "Vehicle discovery requires a session-owned connection with edge and vehicle APIs."
            )
        active_result = self.get_cached_result(row)
        if active_result is None:
            raise GenevaTrafficCalculationError(
                f"No calculation result is cached for active discovery row {row}."
            )
        if self._interval_row is None:
            self._interval_row = row
            self._interval_route_ids = dict(active_result.route_ids)
        elif self._interval_route_ids != dict(active_result.route_ids):
            raise GenevaTrafficCalculationError(
                f"The active route plan changed during demand row {row}."
            )
        if self._interval_row != row:
            raise GenevaTrafficCalculationError(
                f"Unconsumed vehicle cohort for row {self._interval_row}; cannot switch to row {row}."
            )
        sample_ids: list[str] = []
        for key in DISCOVERY_EDGE_KEYS:
            entry_edge, next_edge = self._discovery_pairs[key]
            old_ids = self._old_vehicle_ids[key]
            try:
                next_ids = self._validate_vehicle_ids(get_ids(next_edge), f"vehicle IDs on {next_edge}")
                intersection = set(old_ids).intersection(next_ids)
                for vehicle_id in list(intersection):
                    old_ids.remove(vehicle_id)
                current_ids = self._validate_vehicle_ids(get_ids(entry_edge), f"vehicle IDs on {entry_edge}")
                new_ids = [vehicle_id for vehicle_id in current_ids if vehicle_id not in old_ids]
                for vehicle_id in new_ids:
                    if not is_dynamic_routing_vehicle_eligible(vehicle_id):
                        # Keep the legacy old-ID filter, but never admit
                        # calibrator-generated vehicles to a route cohort.
                        old_ids.append(vehicle_id)
                        continue
                    speed = _finite_nonnegative(get_speed(vehicle_id), f"speed for vehicle {vehicle_id!r}")
                    del speed  # legacy discovery calls getSpeed but routes only consume IDs
                    old_ids.append(vehicle_id)
                    sample_ids.append(vehicle_id)
            except GenevaTrafficCalculationError:
                raise
            except Exception as exc:
                raise GenevaTrafficCalculationError(
                    f"Could not discover vehicles on {entry_edge!r}/{next_edge!r}: {exc}"
                ) from exc
        if step_index == 0:
            # The legacy loop seeds each temporary cohort with this sample and
            # then appends the sample again in the common per-sample block.
            sample_ids.extend(sample_ids)
        for key in ROUTE_KEYS:
            self._interval_route_cohorts[key].extend(sample_ids)

    def begin_hourly_session(self, hour_index: int) -> None:
        """Reset process-local discovery state without touching route state.

        The engine starts a new SUMO process each hour, so old vehicle IDs and
        pending discovery cohorts cannot describe live vehicles in the next
        session. Permanent routing metadata belongs to the engine and is not
        held or modified by this provider.
        """
        if (
            isinstance(hour_index, bool)
            or not isinstance(hour_index, int)
            or not 0 <= hour_index < 24
        ):
            raise GenevaTrafficCalculationError(
                "hour_index must be an integer from 0 through 23."
            )
        self._old_vehicle_ids = {key: [] for key in DISCOVERY_EDGE_KEYS}
        self._interval_route_cohorts = {key: [] for key in ROUTE_KEYS}
        self._interval_route_ids = None
        self._interval_row = None
        self._active_hour = hour_index

    @staticmethod
    def _validate_vehicle_ids(values: Any, label: str) -> tuple[str, ...]:
        if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
            raise GenevaTrafficCalculationError(f"{label} must be a sequence of vehicle IDs.")
        result = []
        for value in values:
            if not isinstance(value, str) or not value.strip():
                raise GenevaTrafficCalculationError(f"{label} contains invalid vehicle ID {value!r}.")
            result.append(value)
        return tuple(result)

    def _plan(self, prepared_data: Mapping[str, Any], context: RoutingBoundaryContext,
              *, initial: bool) -> GenevaRoutingPlan:
        if not isinstance(context, RoutingBoundaryContext):
            raise GenevaTrafficCalculationError("context must be RoutingBoundaryContext.")
        row = _row_index(context.demand_row_index)
        if (context.hour_index != row // 60 or context.minute_index != row % 60
                or context.global_time_seconds != row * 60):
            raise GenevaTrafficCalculationError("Route context row, hour, minute, and global time disagree.")
        if initial != (context.minute_index == 0):
            raise GenevaTrafficCalculationError(
                "Initial route setup must be separate from nonzero-minute dynamic routing."
            )
        if initial and self._active_hour != context.hour_index:
            # SUMO vehicle objects and old-ID filters are session-local. The
            # engine separately carries only permanent routing metadata.
            self.begin_hourly_session(context.hour_index)
        result = self.result_for_data(prepared_data, row, context.global_time_seconds)
        if initial:
            # The engine invokes this before stepping. The active route ID is
            # recorded now; the first discovered vehicles are collected by
            # step_vehicle_discovery and delivered at a later boundary.
            assignments = {
                key: RoutingAssignment(result.route_ids[key], ())
                for key in ROUTE_KEYS
            }
        else:
            previous_row = row - 1
            if self._interval_row != previous_row:
                raise GenevaTrafficCalculationError(
                    f"Expected discovered vehicle cohort for prior row {previous_row}; "
                    f"found {self._interval_row}."
                )
            if self._interval_route_ids is None:
                raise GenevaTrafficCalculationError(
                    f"No discovery-time route IDs are available for row {previous_row}."
                )
            assignments = {}
            for key in ROUTE_KEYS:
                vehicle_ids = tuple(self._interval_route_cohorts[key])
                cohorts = () if not vehicle_ids else (RoutingCohort(
                    route_id=self._interval_route_ids[key],
                    vehicle_ids=vehicle_ids,
                    discovered_at_global_time_seconds=previous_row * 60,
                ),)
                assignments[key] = RoutingAssignment(
                    result.route_ids[key], (), cohorts
                )
            self._interval_route_cohorts = {key: [] for key in ROUTE_KEYS}
            self._interval_route_ids = None
            self._interval_row = None
        return GenevaRoutingPlan(assignments=MappingProxyType(assignments))

    def initial_plan_provider(self, session: Any, prepared_data: Mapping[str, Any],
                              context: RoutingBoundaryContext) -> GenevaRoutingPlan:
        """Initial route plan callback; independent of subsequent updates."""
        del session  # no global or session connection is needed to calculate a route ID
        return self._plan(prepared_data, context, initial=True)

    def routing_plan_provider(self, session: Any, prepared_data: Mapping[str, Any],
                              context: RoutingBoundaryContext) -> GenevaRoutingPlan:
        """Dynamic route-plan callback matching ``SumoDynamicRoutingAdapter``."""
        del session
        return self._plan(prepared_data, context, initial=False)

    def plan_provider(self, session: Any, prepared_data: Mapping[str, Any],
                      context: RoutingBoundaryContext) -> GenevaRoutingPlan:
        """Single callback accepted by the routing adapter's initial/dynamic methods."""
        if context.minute_index == 0:
            return self.initial_plan_provider(session, prepared_data, context)
        return self.routing_plan_provider(session, prepared_data, context)

    def get_cached_result(self, row: int) -> GenevaTrafficCalculationResult | None:
        """Return the cached immutable row result, if it has been calculated."""
        self._ensure_open()
        row = _row_index(row)
        return self._cache.get((self.dataset_id, row))

    def reset_run(self) -> None:
        """Clear row and discovery state before reusing this provider for the same dataset."""
        self._cache.clear()
        self._old_vehicle_ids = {key: [] for key in DISCOVERY_EDGE_KEYS}
        self._interval_route_cohorts = {key: [] for key in ROUTE_KEYS}
        self._interval_route_ids = None
        self._interval_row = None
        self._active_hour = None

    def close(self) -> None:
        """End this run and prevent accidental reuse of its cache."""
        if not self._closed:
            self.reset_run()
            self._closed = True


__all__ = [
    "GenevaTrafficCalculationError",
    "GenevaTrafficCalculationProvider",
    "GenevaTrafficCalculationResult",
    "REFERENCE_FIELDS",
    "ROUTE_KEYS",
]
