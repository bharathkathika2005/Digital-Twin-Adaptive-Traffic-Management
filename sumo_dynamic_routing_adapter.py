"""Session-scoped adapter for the legacy Geneva dynamic-routing behavior.

The route-distribution choices and newly detected vehicle IDs are supplied by
an injected ``plan_provider``. This adapter does not invent route percentages
or duplicate the surrounding traffic-flow calculations.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
import xml.etree.ElementTree as ET

from shared_sumo_evaluation_engine import RoutingBoundaryContext, RoutingState


class DynamicRoutingError(ValueError):
    """Raised when routing configuration, plan, or stored state is invalid."""


GENEVA_ROUTE_PAIRS = (
    ("eastbound", "E_NS5", "E_NS6", "E_NS"),
    ("southbound", "ES_N6", "ES_N7", "ES_N_Router"),
    ("northbound", "N_ES148", "N_ES149", "N_S_Router"),
    ("northbound_south_east", "N_ES158", "N_ES159", "N_SE"),
    ("border", "EN_S1", "EN_S1.136", "EN_S"),
    ("southbound_route", "S_NE12", "S_NE13", "S_NE"),
)


@dataclass(frozen=True)
class RoutingCohort:
    """Vehicles discovered under one route plan and its discovery time."""

    route_id: str
    vehicle_ids: tuple[str, ...]
    discovered_at_global_time_seconds: int


@dataclass(frozen=True)
class RoutingAssignment:
    """Current route plan and cohorts captured under earlier route plans.

    ``route_id``/``vehicle_ids`` preserve the original adapter contract.
    ``discovered_cohorts`` carries vehicles whose discovery-time route IDs
    must survive until a later minute-boundary update.
    """

    route_id: str
    vehicle_ids: tuple[str, ...]
    discovered_cohorts: tuple[RoutingCohort, ...] = ()


@dataclass(frozen=True)
class GenevaRoutingPlan:
    """One assignment for each of the six configured Geneva route pairs."""

    assignments: Mapping[str, RoutingAssignment]


RoutePlanProvider = Callable[
    [Any, Mapping[str, Sequence[Sequence[float]]], RoutingBoundaryContext],
    GenevaRoutingPlan,
]


def _nonempty_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DynamicRoutingError(f"{label} must be a non-empty string.")
    return value


def is_dynamic_routing_vehicle_eligible(vehicle_id: Any) -> bool:
    """Return whether a vehicle ID may enter Geneva dynamic routing.

    Calibrator-generated IDs use the exact lowercase ``cali`` prefix. The
    predicate is intentionally case-sensitive and treats missing or malformed
    IDs as ineligible without changing valid IDs.
    """
    return (
        isinstance(vehicle_id, str)
        and bool(vehicle_id.strip())
        and not vehicle_id.startswith("cali")
    )


def _ids(values: Any, label: str) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise DynamicRoutingError(f"{label} must be a sequence of vehicle IDs.")
    result = tuple(_nonempty_id(value, label) for value in values)
    # Keep duplicate entries: the legacy caller concatenates detector cohorts
    # without deduplication, and routingDinamically processes each occurrence.
    return result


class GenevaDynamicRoutingAdapter:
    """Provide the shared engine's separate initial and interval route callbacks.

    State deliberately mirrors the legacy ``[vehicle_ids, [route_id], [time]]``
    cohort semantics. Temporary cohorts are replaced each minute; non-empty
    prior cohorts are promoted to permanent cohorts. The shared engine should
    use ``RoutingStateLifecycle.PERSIST_PERMANENT`` to retain permanent cohorts
    across hourly sessions while resetting temporary cohorts.
    """

    def __init__(self, network_config: Mapping[str, Any], *,
                 plan_provider: RoutePlanProvider,
                 routing_cleanup_interval_seconds: int = 2400,
                 project_root: str | Path | None = None,
                 known_route_ids: Sequence[str] | None = None):
        if not isinstance(network_config, Mapping):
            raise DynamicRoutingError("network_config must be a mapping.")
        if not callable(plan_provider):
            raise DynamicRoutingError("plan_provider must be callable.")
        if (isinstance(routing_cleanup_interval_seconds, bool)
                or not isinstance(routing_cleanup_interval_seconds, int)
                or routing_cleanup_interval_seconds <= 0):
            raise DynamicRoutingError("routing_cleanup_interval_seconds must be a positive integer.")
        self.cleanup_interval = routing_cleanup_interval_seconds
        self.plan_provider = plan_provider
        self.pairs = self._validate_pairs(network_config)
        self.known_route_ids = frozenset(
            _nonempty_id(item, "known route ID") for item in (
                known_route_ids if known_route_ids is not None
                else self._load_route_ids(network_config, project_root)
            )
        )
        if not self.known_route_ids:
            raise DynamicRoutingError("No route or routeDistribution IDs were found in the configured routes file.")

    @staticmethod
    def _validate_pairs(network_config: Mapping[str, Any]):
        starts = network_config.get("routing_start_ids")
        edges = network_config.get("routing_edges")
        if not isinstance(starts, Mapping) or not isinstance(edges, Mapping):
            raise DynamicRoutingError("network_config must define routing_start_ids and routing_edges.")
        result = {}
        for key, expected_first, expected_second, expected_start in GENEVA_ROUTE_PAIRS:
            edge_key = "northbound_ramp1" if key == "northbound" else key
            raw_edges = edges.get(edge_key)
            if (not isinstance(raw_edges, (list, tuple)) or len(raw_edges) != 2
                    or tuple(raw_edges) != (expected_first, expected_second)):
                raise DynamicRoutingError(
                    f"routing_edges[{edge_key!r}] must be {[expected_first, expected_second]!r}."
                )
            if starts.get(key) != expected_start:
                raise DynamicRoutingError(
                    f"routing_start_ids[{key!r}] must be {expected_start!r}."
                )
            result[key] = (expected_first, expected_second, expected_start)
        return result

    @staticmethod
    def _load_route_ids(network_config: Mapping[str, Any], project_root: str | Path | None) -> set[str]:
        files = network_config.get("additional_files")
        if not isinstance(files, list):
            raise DynamicRoutingError("network_config.additional_files must list the routes file.")
        route_files = [item for item in files if isinstance(item, str) and Path(item).name.lower().startswith("routesdistributions")]
        if len(route_files) != 1:
            raise DynamicRoutingError("Expected exactly one routesDistributions XML in additional_files.")
        root_dir = Path(project_root or Path(__file__).resolve().parent).resolve()
        route_path = Path(route_files[0])
        if not route_path.is_absolute():
            route_path = root_dir / route_path
        if not route_path.is_file():
            raise FileNotFoundError(f"Configured Geneva routes file does not exist: {route_path}")
        root = ET.parse(route_path).getroot()
        return {
            node.get("id") for node in root.iter()
            if node.tag in {"route", "routeDistribution"} and node.get("id")
        }

    def _plan(self, session: Any, prepared_data: Mapping[str, Sequence[Sequence[float]]],
              context: RoutingBoundaryContext) -> dict[str, RoutingAssignment]:
        plan = self.plan_provider(session, prepared_data, context)
        if not isinstance(plan, GenevaRoutingPlan) or not isinstance(plan.assignments, Mapping):
            raise DynamicRoutingError("plan_provider must return GenevaRoutingPlan with assignments.")
        expected = set(self.pairs)
        if set(plan.assignments) != expected:
            raise DynamicRoutingError(
                f"Routing plan must contain exactly six pairs; missing={sorted(expected-set(plan.assignments))}, "
                f"extra={sorted(set(plan.assignments)-expected)}."
            )
        validated = {}
        for key in self.pairs:
            assignment = plan.assignments[key]
            if not isinstance(assignment, RoutingAssignment):
                raise DynamicRoutingError(f"Routing assignment for {key!r} has the wrong type.")
            route_id = _nonempty_id(assignment.route_id, f"route ID for {key}")
            if route_id not in self.known_route_ids:
                raise DynamicRoutingError(f"Unknown route/routeDistribution ID {route_id!r} for {key}.")
            vehicle_ids = tuple(
                vehicle_id
                for vehicle_id in _ids(assignment.vehicle_ids, f"vehicle IDs for {key}")
                if is_dynamic_routing_vehicle_eligible(vehicle_id)
            )
            raw_cohorts = assignment.discovered_cohorts
            if isinstance(raw_cohorts, (str, bytes)) or not isinstance(raw_cohorts, Sequence):
                raise DynamicRoutingError(f"discovered_cohorts for {key!r} must be a sequence.")
            cohorts = []
            for index, cohort in enumerate(raw_cohorts):
                if not isinstance(cohort, RoutingCohort):
                    raise DynamicRoutingError(
                        f"discovered_cohorts[{index}] for {key!r} must be RoutingCohort."
                    )
                cohort_route_id = _nonempty_id(cohort.route_id, f"discovery route ID for {key}")
                if cohort_route_id not in self.known_route_ids:
                    raise DynamicRoutingError(
                        f"Unknown discovery route ID {cohort_route_id!r} for {key}."
                    )
                cohort_ids = tuple(
                    vehicle_id
                    for vehicle_id in _ids(
                        cohort.vehicle_ids, f"discovered vehicle IDs for {key}"
                    )
                    if is_dynamic_routing_vehicle_eligible(vehicle_id)
                )
                discovered_at = cohort.discovered_at_global_time_seconds
                if (isinstance(discovered_at, bool) or not isinstance(discovered_at, int)
                        or discovered_at < 0 or discovered_at > context.global_time_seconds):
                    raise DynamicRoutingError(
                        f"Discovery time for {key!r} must be an integer no later than this boundary."
                    )
                if cohort_ids:
                    cohorts.append(
                        RoutingCohort(cohort_route_id, cohort_ids, discovered_at)
                    )
            validated[key] = RoutingAssignment(route_id, vehicle_ids, tuple(cohorts))
        return validated

    @staticmethod
    def _validate_context(context: RoutingBoundaryContext, *, initial: bool) -> None:
        if not isinstance(context, RoutingBoundaryContext):
            raise DynamicRoutingError("context must be RoutingBoundaryContext.")
        if (context.hour_index < 0 or context.hour_index >= 24
                or context.minute_index < 0 or context.minute_index >= 60
                or context.demand_row_index != context.hour_index * 60 + context.minute_index
                or context.global_time_seconds != context.demand_row_index * 60):
            raise DynamicRoutingError("Routing context hour, minute, row, and global time are inconsistent.")
        if initial and context.minute_index != 0:
            raise DynamicRoutingError("Initial route setup is only valid at minute_index 0.")
        if not initial and context.minute_index == 0:
            raise DynamicRoutingError("Dynamic routing updates are separate from minute-zero setup.")

    @staticmethod
    def _state_maps(state: RoutingState) -> tuple[dict, dict]:
        if not isinstance(state, RoutingState):
            raise DynamicRoutingError("routing_state must be RoutingState.")
        temporary = {} if state.temporary is None else state.temporary
        permanent = {} if state.permanent is None else state.permanent
        if not isinstance(temporary, dict) or not isinstance(permanent, dict):
            raise DynamicRoutingError("RoutingState temporary and permanent values must be dictionaries.")
        return temporary, permanent

    @staticmethod
    def _cohort(vehicle_ids: Sequence[str], route_id: str, global_time: int):
        return [list(vehicle_ids), [route_id], [global_time]]

    def initial_route_setup(self, session: Any,
                            prepared_data: Mapping[str, Sequence[Sequence[float]]],
                            context: RoutingBoundaryContext,
                            routing_state: RoutingState) -> RoutingState:
        """Initialize step-zero temporary cohorts without running dynamic routing."""
        self._validate_context(context, initial=True)
        assignments = self._plan(session, prepared_data, context)
        temporary, permanent = self._state_maps(routing_state)
        if any(assignment.discovered_cohorts for assignment in assignments.values()):
            raise DynamicRoutingError(
                "Initial route setup cannot consume post-step discovery cohorts."
            )
        next_temporary = {
            key: [self._cohort(assignments[key].vehicle_ids, assignments[key].route_id,
                               context.global_time_seconds)]
            for key in self.pairs
        }
        return RoutingState(temporary=next_temporary, permanent=permanent)

    def routing_update(self, session: Any,
                       prepared_data: Mapping[str, Sequence[Sequence[float]]],
                       context: RoutingBoundaryContext,
                       routing_state: RoutingState) -> RoutingState:
        """Apply one minute-boundary route update using the session connection."""
        self._validate_context(context, initial=False)
        assignments = self._plan(session, prepared_data, context)
        temporary, permanent = self._state_maps(routing_state)
        connection = getattr(session, "connection", None)
        edge_api = getattr(connection, "edge", None)
        vehicle_api = getattr(connection, "vehicle", None)
        get_edge_ids = getattr(edge_api, "getLastStepVehicleIDs", None)
        set_route_id = getattr(vehicle_api, "setRouteID", None)
        if connection is None or not callable(get_edge_ids) or not callable(set_route_id):
            raise DynamicRoutingError("A session-owned connection with edge and vehicle routing APIs is required.")

        # Validate all existing cohort records before any TraCI mutation.
        for kind, mapping in (("temporary", temporary), ("permanent", permanent)):
            for key, cohorts in mapping.items():
                if key not in self.pairs or not isinstance(cohorts, list):
                    raise DynamicRoutingError(f"Invalid {kind} routing state for pair {key!r}.")
                for cohort in cohorts:
                    if (not isinstance(cohort, list) or len(cohort) != 3
                            or not isinstance(cohort[1], list) or len(cohort[1]) != 1
                            or cohort[1][0] not in self.known_route_ids):
                        raise DynamicRoutingError(f"Malformed {kind} routing cohort for pair {key!r}.")
                    _ids(cohort[0], f"stored {kind} vehicle IDs for {key}")

        next_temporary = {}
        next_permanent = {}
        for key, (start_edge, _next_edge, edge_start_id) in self.pairs.items():
            route_id = assignments[key].route_id
            prior_temporary = []
            for cohort in temporary.get(key, []):
                eligible_ids = [
                    vehicle_id for vehicle_id in cohort[0]
                    if is_dynamic_routing_vehicle_eligible(vehicle_id)
                ]
                if eligible_ids:
                    prior_temporary.append(
                        cohort if len(eligible_ids) == len(cohort[0])
                        else [eligible_ids, list(cohort[1]), list(cohort[2])]
                    )
            prior_temporary.extend(
                self._cohort(
                    cohort.vehicle_ids,
                    cohort.route_id,
                    cohort.discovered_at_global_time_seconds,
                )
                for cohort in assignments[key].discovered_cohorts
            )
            permanent_cohorts = []
            for cohort in permanent.get(key, []):
                eligible_ids = [
                    vehicle_id for vehicle_id in cohort[0]
                    if is_dynamic_routing_vehicle_eligible(vehicle_id)
                ]
                if eligible_ids:
                    permanent_cohorts.append(
                        cohort if len(eligible_ids) == len(cohort[0])
                        else [eligible_ids, list(cohort[1]), list(cohort[2])]
                    )
            for cohort in prior_temporary:
                if cohort[0]:
                    permanent_cohorts.append(cohort)
            current_temporary = [self._cohort(
                assignments[key].vehicle_ids, route_id, context.global_time_seconds
            )]

            current_edge_ids = _ids(get_edge_ids(start_edge), f"live vehicle IDs on {start_edge}")
            buckets = (current_temporary, permanent_cohorts)
            for cohorts in buckets:
                for cohort in list(cohorts):
                    for vehicle_id in list(cohort[0]):
                        if vehicle_id not in current_edge_ids:
                            continue
                        for cohort_route_id in list(cohort[1]):
                            # The legacy helper uses string.index(edgeStart_id),
                            # i.e. substring matching, rather than route topology.
                            if (
                                is_dynamic_routing_vehicle_eligible(vehicle_id)
                                and edge_start_id in cohort_route_id
                            ):
                                set_route_id(vehicle_id, cohort_route_id)
                                cohort[0].remove(vehicle_id)

            if context.global_time_seconds % self.cleanup_interval == 0:
                get_all_ids = getattr(vehicle_api, "getIDList", None)
                if not callable(get_all_ids):
                    raise DynamicRoutingError("Session connection lacks vehicle.getIDList for permanent cleanup.")
                all_ids = set(_ids(get_all_ids(), "live vehicle IDs"))
                for cohort in permanent_cohorts:
                    cohort[0][:] = [vehicle_id for vehicle_id in cohort[0] if vehicle_id in all_ids]
            permanent_cohorts = [cohort for cohort in permanent_cohorts if cohort[0]]
            next_temporary[key] = current_temporary
            next_permanent[key] = permanent_cohorts
        return RoutingState(temporary=next_temporary, permanent=next_permanent)

    # Names directly matching the shared engine callback contract.
    __call__ = routing_update

