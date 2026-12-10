"""Mock-only composition of the production shared Geneva evaluation components.

The helpers in this module create no SUMO process and no TraCI connection.
They use the real validators, dataset clock, controller adapters, calibrator,
traffic calculation, routing, observation, VSL, report, and shared engine APIs,
but supply an in-memory session and deterministic solver.
"""

from __future__ import annotations

from collections import Counter
import copy
from dataclasses import dataclass
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping

from dataset_compatibility_validator import DatasetCompatibilityValidator
from dqn_evaluation_controllers import (
    ADAPTER_TYPES,
    AdaptiveCongestionDQNAdapter,
    ImprovedDQNAdapter,
    OriginalDQNAdapter,
    StabilityAwareDQNAdapter,
    TrafficObservation,
)
from evaluation_dataset_clock import EvaluationDatasetClock
from geneva_hourly_report_adapter import GenevaHourlyReportAdapter, REPORT_COLUMNS
from geneva_ramp_flow_provider import GenevaRampFlowProvider
from geneva_traffic_calculation_provider import GenevaTrafficCalculationProvider
from shared_sumo_evaluation_engine import (
    ADAPTIVE_CONGESTION_DQN_OBSERVATION_SCHEDULE,
    IMPROVED_DQN_OBSERVATION_SCHEDULE,
    ORIGINAL_DQN_OBSERVATION_SCHEDULE,
    STABILITY_AWARE_DQN_OBSERVATION_SCHEDULE,
    EvaluationSchedule,
    FixedVSLController,
    RoutingStateLifecycle,
    run_shared_evaluation,
)
from sumo_calibrator_adapter import GenevaCalibratorAdapter
from sumo_dynamic_routing_adapter import GenevaDynamicRoutingAdapter
from sumo_observation_provider import SumoObservationProvider
from sumo_vsl_adapter import SumoVSLAdapter
from traffic_group_calculator import TrafficGroupCalculator


PROJECT_ROOT = Path(__file__).resolve().parent
FAMILY_SCHEDULES = {
    "original": ORIGINAL_DQN_OBSERVATION_SCHEDULE,
    "improved": IMPROVED_DQN_OBSERVATION_SCHEDULE,
    "stability_aware": STABILITY_AWARE_DQN_OBSERVATION_SCHEDULE,
    "adaptive_congestion": ADAPTIVE_CONGESTION_DQN_OBSERVATION_SCHEDULE,
}


def _read_json(name: str) -> dict[str, Any]:
    with (PROJECT_ROOT / name).open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{name} must contain a JSON object.")
    return value


def load_mock_project_configuration() -> tuple[dict, dict, dict, dict]:
    """Load current configuration for validation, without loading a workbook."""
    return tuple(_read_json(name) for name in (
        "dataset_config.json", "network_config.json",
        "traffic_group_config.json", "simulation_config.json",
    ))  # type: ignore[return-value]


def build_synthetic_prepared_data(
    network_config: Mapping[str, Any], traffic_group_config: Mapping[str, Any],
    rows: int = 1441,
) -> dict[str, list[tuple[float, float, float, float]]]:
    """Build standardized records for the configured 14 Geneva detectors."""
    if isinstance(rows, bool) or not isinstance(rows, int) or rows < 60:
        raise ValueError("rows must be an integer of at least 60.")
    detector_ids = {
        detector
        for group in traffic_group_config.get("traffic_groups", {}).values()
        for detector in group
    }
    detector_ids.update(
        detector
        for group in network_config.get("calibrator_input_mapping", {}).values()
        for detector in group
    )
    if len(detector_ids) != 14:
        raise ValueError(f"Expected 14 configured detector IDs; found {len(detector_ids)}.")

    base_flows = {
        "X_0224_03": 10.0, "X_0224_04": 10.0,
        "X_0224_01": 20.0, "X_0224_02": 20.0,
        "X_0272_01": 5.0, "X_0272_02": 5.0,
        "X_0272_03": 7.5, "X_0272_04": 7.5,
        "X_0200_04": 3.0, "X_0200_05": 3.0, "X_0200_06": 4.0,
        "X_0200_01": 10.0, "X_0200_02": 10.0, "X_0200_03": 10.0,
    }
    data = {}
    for detector_id in sorted(detector_ids):
        records = []
        for row in range(rows):
            car_flow = base_flows[detector_id]
            if row == 1 and detector_id == "X_0200_04":
                car_flow += 15.0  # changes q5 and thus one route plan
            records.append((car_flow, 80.0, 0.0, 70.0))
        data[detector_id] = records
    return data


def validate_synthetic_input(
    prepared_data: Mapping[str, Any], reporting_labels: list[str] | tuple[str, ...],
) -> dict[str, Any]:
    dataset_config, network_config, groups_config, simulation_config = (
        load_mock_project_configuration()
    )
    report = DatasetCompatibilityValidator(
        dataset_config, network_config, groups_config, simulation_config,
        project_dir=PROJECT_ROOT,
    ).validate(prepared_data, reporting_labels)
    if not report["can_proceed"]:
        raise ValueError("Synthetic prepared input failed compatibility validation: "
                         + "; ".join(report["errors"]))
    return report


class RowMemoizedTrafficCalculator:
    """Cache actual calculator outputs by detector-row fingerprint.

    This is a composition helper, not a second traffic formula. It avoids
    recalculating q/speed groups for calibration, reports, and route planning;
    a changed input row is rejected instead of returning stale values.
    """

    def __init__(self, calculator: TrafficGroupCalculator):
        self.calculator = calculator
        self.calls: Counter[int] = Counter()
        self._rows: dict[int, tuple[tuple, dict[str, float]]] = {}

    @staticmethod
    def _fingerprint(prepared_data: Mapping[str, Any], row: int) -> tuple:
        return tuple(
            (detector, tuple(prepared_data[detector][row]))
            for detector in sorted(prepared_data)
        )

    def calculate(self, prepared_data: Mapping[str, Any], row: int) -> dict[str, float]:
        fingerprint = self._fingerprint(prepared_data, row)
        cached = self._rows.get(row)
        if cached is not None:
            if cached[0] != fingerprint:
                raise ValueError(f"Prepared detector values changed for cached row {row}.")
            return dict(cached[1])
        values = self.calculator.calculate(prepared_data, row)
        self.calls[row] += 1
        normalized = {key: float(value) for key, value in values.items()}
        self._rows[row] = (fingerprint, normalized)
        return dict(normalized)


class DeterministicRandom:
    def uniform(self, _low: float, _high: float) -> float:
        return 0.25

    def randint(self, _low: int, _high: int) -> int:
        return 0


def deterministic_simplex_solver(_objective, **_kwargs):
    """A fixed feasible test vector; this deliberately does not call linprog."""
    return SimpleNamespace(success=True, x=(0.0, 5.0, 5.0, 5.0, 5.0, 5.0))


class MockPolicy:
    def __init__(self, action_index: int = 1):
        self.action_index = action_index
        self.states: list[tuple[float, ...]] = []
        self.training_api_calls: list[str] = []
        self.eval_calls = 0

    def eval(self):
        self.eval_calls += 1
        return self

    def __call__(self, state):
        state = tuple(state)
        self.states.append(state)
        scores = [0.0] * 4
        scores[self.action_index] = 1.0
        return scores

    def remember(self, *_args, **_kwargs):
        self.training_api_calls.append("remember")

    def train(self, *_args, **_kwargs):
        self.training_api_calls.append("train")

    def save(self, *_args, **_kwargs):
        self.training_api_calls.append("save")


class MockSessionConnection:
    """TraCI-shaped in-memory connection; it never opens a TraCI session."""

    def __init__(self, session: "MockSession", events: list[tuple], fail_at=None):
        self.session = session
        self.events = events
        self.flow_calls: list[tuple] = []
        self.route_calls: list[tuple[str, str]] = []
        self.speed_calls: list[tuple[str, float]] = []
        self.edge = self
        self.vehicle = self
        self.lane = self
        self.calibrator = self
        self.fail_at = fail_at

    def setFlow(self, *args, **kwargs):
        if self.fail_at == "calibrator_api":
            raise RuntimeError("mock calibrator API failure")
        self.flow_calls.append((args, kwargs))
        self.events.append(("calibrator", self.session.hour_index, args[0], args[1], args[2]))

    def getLastStepVehicleNumber(self, _edge_id):
        return 5.0

    def getLastStepMeanSpeed(self, _edge_id):
        return 20.0

    def getLastStepOccupancy(self, _edge_id):
        return 7.25

    def getLastStepHaltingNumber(self, _edge_id):
        return 2.0 if self.session.steps % 2 else 4.0

    def getLaneNumber(self, _edge_id):
        return 1

    def getEdgeID(self, lane_id):
        return lane_id.rsplit("_", 1)[0]

    def setMaxSpeed(self, lane_id, speed_mps):
        self.speed_calls.append((lane_id, speed_mps))
        self.events.append(("vsl", self.session.hour_index, speed_mps))

    def getLastStepVehicleIDs(self, edge_id):
        # One synthetic vehicle remains on E_NS5 until the first boundary so
        # the previous row's route cohort is applied at that boundary.
        if self.session.persist_vehicle_across_hour:
            active = (
                (self.session.hour_index == 0 and self.session.steps == 1)
                or (self.session.hour_index == 1 and self.session.steps == 240)
            )
        else:
            active = self.session.steps <= 240
        if edge_id == "E_NS5" and active:
            return ("veh-discovered-row-zero",)
        if edge_id == "E_NS6" and not active:
            return ("veh-discovered-row-zero",)
        return ()

    def getSpeed(self, _vehicle_id):
        return 10.0

    def setRouteID(self, vehicle_id, route_id):
        self.route_calls.append((vehicle_id, route_id))
        self.events.append(("route", self.session.hour_index, vehicle_id, route_id))

    def getIDList(self):
        if self.session.persist_vehicle_across_hour:
            return ("veh-discovered-row-zero",)
        return ("veh-discovered-row-zero",) if self.session.steps <= 240 else ()

    def getIDCount(self):
        return 42


class MockSession:
    def __init__(self, hour_index: int, output_directory: Path, events: list[tuple],
                 *, fail_at=None, persist_vehicle_across_hour=False):
        self.hour_index = hour_index
        self.output_directory = output_directory
        self.events = events
        self.steps = 0
        self.started = False
        self.closed = False
        self.close_calls = 0
        self.fail_at = fail_at
        self.persist_vehicle_across_hour = persist_vehicle_across_hour
        self.connection = MockSessionConnection(self, events, fail_at)

    def start(self):
        if self.fail_at == "session_start":
            self.closed = True
            self.events.append(("startup_cleanup", self.hour_index))
            raise RuntimeError("mock session startup failure")
        self.started = True
        self.events.append(("session_start", self.hour_index))

    def simulation_step(self):
        self.steps += 1
        if self.steps == 1 or self.steps % 240 == 1:
            self.events.append(("simulation_step", self.hour_index, self.steps))

    def close(self):
        self.close_calls += 1
        if self.fail_at == "session_close":
            raise RuntimeError("mock session shutdown failure")
        self.closed = True
        self.events.append(("session_close", self.hour_index))


@dataclass
class MockEvaluationRun:
    result: Any
    controller: Any
    policy: MockPolicy | None
    sessions: list[MockSession]
    events: list[tuple]
    boundaries: list[Any]
    intervals: list[Any]
    hours: list[Any]
    report_writes: list[tuple]
    traffic_provider: GenevaTrafficCalculationProvider
    memoized_calculator: RowMemoizedTrafficCalculator
    calibrator_adapter: GenevaCalibratorAdapter
    calibrator_flows: list[tuple]
    routing_adapter: GenevaDynamicRoutingAdapter
    output_directory: Path
    validation_report: Mapping[str, Any]
    reward_transitions: list[Any]
    route_state_at_hour_start: list[Any]
    controller_close_calls: list[str]


def run_mock_evaluation(
    family_id: str,
    prepared_data: Mapping[str, Any],
    reporting_labels: list[str] | tuple[str, ...],
    output_directory: str | Path,
    *,
    hours: int = 1,
    schedule: EvaluationSchedule | None = None,
    fixed_speed_kmh: int | None = None,
    action_index: int = 1,
    fail_at: str | None = None,
    persist_vehicle_across_hour: bool = False,
    trace: dict[str, Any] | None = None,
) -> MockEvaluationRun:
    """Compose and run production adapters against deterministic mock sessions."""
    output_root = Path(output_directory).resolve()
    if output_root.exists():
        raise FileExistsError(f"Mock output directory collision: {output_root}")
    dataset_config, network_config, groups_config, simulation_config = (
        load_mock_project_configuration()
    )
    validation = DatasetCompatibilityValidator(
        dataset_config, network_config, groups_config, simulation_config,
        project_dir=PROJECT_ROOT,
    ).validate(dict(prepared_data), reporting_labels)
    if not validation["can_proceed"]:
        raise ValueError("Prepared data rejected before engine start: "
                         + "; ".join(validation["errors"]))
    if isinstance(hours, bool) or not isinstance(hours, int) or not 1 <= hours <= 24:
        raise ValueError("hours must be an integer from 1 through 24.")
    selected_schedule = schedule if schedule is not None else EvaluationSchedule(hours=hours)
    if not isinstance(selected_schedule, EvaluationSchedule):
        raise TypeError("schedule must be an EvaluationSchedule or None.")
    if selected_schedule.hours != hours:
        raise ValueError("hours must match the explicitly supplied schedule.")
    if output_root.exists():
        raise FileExistsError(f"Mock output directory collision: {output_root}")

    if family_id == "fixed":
        if fixed_speed_kmh is None:
            raise ValueError("fixed_speed_kmh is required for the fixed controller.")
        controller = FixedVSLController(fixed_speed_kmh)
        policy = None
        observation_schedule = None
    else:
        try:
            adapter_type = ADAPTER_TYPES[family_id]
        except KeyError as exc:
            raise ValueError(f"Unsupported controller family {family_id!r}.") from exc
        if (isinstance(action_index, bool) or not isinstance(action_index, int)
                or not 0 <= action_index < 4):
            raise ValueError("action_index must be an integer from 0 through 3.")
        policy = MockPolicy(action_index)
        controller = adapter_type(policy)
        observation_schedule = FAMILY_SCHEDULES[family_id]
    output_root.mkdir(parents=True)

    traffic_groups = TrafficGroupCalculator(PROJECT_ROOT / "traffic_group_config.json")
    if fail_at == "invalid_traffic":
        class InvalidTrafficCalculator:
            def calculate(self, _prepared_data, _row):
                return {}
        traffic_groups = InvalidTrafficCalculator()
    memoized_calculator = RowMemoizedTrafficCalculator(traffic_groups)

    def solver(*args, **kwargs):
        if fail_at == "solver":
            raise RuntimeError("mock solver failure")
        if fail_at == "invalid_solver_result":
            return SimpleNamespace(success=True, x=(float("nan"),) * 6)
        return deterministic_simplex_solver(*args, **kwargs)

    simplex_provider = GenevaRampFlowProvider(
        num_simplex_runs=1,
        solver=solver,
        random_source=DeterministicRandom(),
    )
    traffic_provider = GenevaTrafficCalculationProvider(
        dataset_id="a" * 64,
        traffic_group_calculator=memoized_calculator,
        simplex_provider=simplex_provider,
        network_config=network_config,
        simulation_config=simulation_config,
        known_route_ids=None,
    )
    calibrator_adapter = GenevaCalibratorAdapter(
        network_config=network_config,
        simulation_config=simulation_config,
        traffic_group_calculator=memoized_calculator,
        ramp_flow_provider=traffic_provider,
        dataset_clock=EvaluationDatasetClock(),
        project_root=PROJECT_ROOT,
    )
    observation_provider = SumoObservationProvider()
    vsl_adapter = SumoVSLAdapter()
    routing_adapter = GenevaDynamicRoutingAdapter(
        network_config,
        plan_provider=traffic_provider.plan_provider,
        routing_cleanup_interval_seconds=simulation_config["routing_cleanup_interval_seconds"],
        project_root=PROJECT_ROOT,
    )
    report_writes: list[tuple] = []

    def report_writer(handle, rows, columns):
        if fail_at == "report_write":
            raise RuntimeError("mock report writer failure")
        report_writes.append((tuple(columns), tuple(dict(row) for row in rows)))
        handle.write(b"mock-xlsx-report")

    report_adapter = GenevaHourlyReportAdapter(
        network_config=network_config,
        run_output_directory=output_root,
        observation_provider=observation_provider,
        reference_values_provider=traffic_provider.reference_values_provider,
        writer=report_writer,
    )
    sessions: list[MockSession] = []
    events: list[tuple] = []
    calibrator_flows: list[tuple] = []
    route_state_at_hour_start: list[Any] = []

    def session_factory(hour_index: int) -> MockSession:
        hour_dir = output_root / f"hour_{hour_index:02d}"
        hour_dir.mkdir()
        session = MockSession(
            hour_index, hour_dir, events, fail_at=fail_at,
            persist_vehicle_across_hour=persist_vehicle_across_hour,
        )
        sessions.append(session)
        return session

    boundaries: list[Any] = []
    intervals: list[Any] = []
    hours_completed: list[Any] = []
    reward_transitions: list[Any] = []

    def step_provider(session, hour, minute, row, step, sample_time):
        if fail_at == "observation":
            raise RuntimeError("mock observation failure")
        observation = report_adapter.step_observation(
            session, hour, minute, row, step, sample_time
        )
        traffic_provider.step_vehicle_discovery(
            session, hour, minute, row, step, sample_time
        )
        if step % traffic_provider.steps_per_measurement == 0:
            events.append(("vehicle_discovery", hour, row, step))
        return observation

    def calibrator_callback(session, data, row, global_time, interval):
        if fail_at == "calibrator":
            raise RuntimeError("mock calibrator failure")
        if fail_at == "calibrator_api":
            session.connection.fail_at = "calibrator_api"
        flows = calibrator_adapter.update(session, data, row, global_time, interval)
        calibrator_flows.append((row, global_time, interval, flows))

    def apply_vsl(session, speed):
        if fail_at == "vsl":
            raise RuntimeError("mock VSL failure")
        vsl_adapter.apply_to_session(session, speed)

    def initial_route(session, data, context, state):
        events.append(("initial_route_setup", context.hour_index, context.demand_row_index))
        if context.hour_index > 0:
            route_state_at_hour_start.append(copy.deepcopy(state))
        if fail_at == "routing" and context.minute_index > 0:
            raise RuntimeError("mock routing failure")
        return routing_adapter.initial_route_setup(session, data, context, state)

    def dynamic_route(session, data, context, state):
        events.append(("dynamic_route_update", context.hour_index, context.demand_row_index))
        if fail_at == "routing":
            raise RuntimeError("mock routing failure")
        return routing_adapter.routing_update(session, data, context, state)

    def interval_report(session, data, event):
        if fail_at == "report":
            raise RuntimeError("mock report failure")
        return report_adapter.interval_report_provider(session, data, event)

    def hour_sink(event):
        report_adapter.hour_complete_sink(event)
        hours_completed.append(event)

    def reward(transition):
        reward_transitions.append(transition)
        return None

    if fail_at == "controller_cleanup":
        close_calls = []
        def failing_close():
            close_calls.append("close")
            raise RuntimeError("mock controller cleanup failure")
        controller.close = failing_close
    else:
        close_calls = []
        real_close = controller.close
        def tracked_close():
            close_calls.append("close")
            return real_close()
        controller.close = tracked_close

    if trace is not None:
        trace.update({
            "sessions": sessions, "events": events, "controller": controller,
            "controller_close_calls": close_calls,
            "traffic_provider": traffic_provider,
        })

    engine_result = run_shared_evaluation(
        controller=controller,
        prepared_data=prepared_data,
        reporting_labels=reporting_labels,
        session_factory=session_factory,
        dataset_clock=EvaluationDatasetClock(),
        calibrator_update_provider=calibrator_callback,
        apply_vsl=apply_vsl,
        initial_observation_provider=observation_provider.initial_observation,
        step_observation_provider=step_provider,
        observation_schedule=observation_schedule,
        boundary_event_sink=boundaries.append,
        interval_event_sink=intervals.append,
        hour_complete_sink=hour_sink,
        reward_provider=reward if policy is not None else None,
        initial_route_setup_provider=initial_route,
        routing_update_provider=dynamic_route,
        routing_state_lifecycle=RoutingStateLifecycle.PERSIST_PERMANENT,
        interval_report_provider=interval_report,
        schedule=selected_schedule,
    )
    return MockEvaluationRun(
        result=engine_result, controller=controller, policy=policy, sessions=sessions,
        events=events, boundaries=boundaries, intervals=intervals,
        hours=hours_completed, report_writes=report_writes,
        traffic_provider=traffic_provider, memoized_calculator=memoized_calculator,
        calibrator_adapter=calibrator_adapter, calibrator_flows=calibrator_flows,
        routing_adapter=routing_adapter,
        output_directory=output_root, validation_report=validation,
        reward_transitions=reward_transitions,
        route_state_at_hour_start=route_state_at_hour_start,
        controller_close_calls=close_calls,
    )

