"""Controller-neutral orchestration for shared, hourly SUMO evaluations.

This module intentionally has no SUMO/TraCI imports and performs no I/O. A
caller supplies session, measurement, calibration, routing, reward, and report
callbacks. Prepared detector records and reporting labels stay separate.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
import math
from numbers import Real
from typing import Any, Callable, Mapping, Protocol, Sequence

from dqn_evaluation_controllers import (
    EvaluationController,
    EvaluationTransitionContext,
    TrafficObservation,
    VSL_ACTIONS_KMH,
)
from evaluation_dataset_clock import EvaluationDatasetClock


@dataclass(frozen=True)
class EvaluationSchedule:
    """Production schedule plus an explicit three-interval test schedule.

    ``hours`` remains the number of SUMO sessions for ordinary schedules.
    The bounded mode is intentionally fixed to one session and three demand
    intervals so it cannot silently become a shorter production run.
    """

    hours: int = 24
    step_length_seconds: float = 0.25
    decision_interval_seconds: int = 60
    bounded_test_interval_count: int | None = None

    def __post_init__(self) -> None:
        if isinstance(self.hours, bool) or not isinstance(self.hours, int):
            raise TypeError("hours must be an integer.")
        if not 1 <= self.hours <= 24:
            raise ValueError("hours must be between 1 and 24.")
        if self.step_length_seconds != 0.25:
            raise ValueError("The shared evaluation step length must be 0.25 seconds.")
        if self.decision_interval_seconds != 60:
            raise ValueError("The shared evaluation decision interval must be 60 seconds.")
        if self.steps_per_interval != 240:
            raise ValueError("A 60-second interval must contain exactly 240 steps.")
        if self.bounded_test_interval_count is not None:
            if (
                isinstance(self.bounded_test_interval_count, bool)
                or not isinstance(self.bounded_test_interval_count, int)
                or self.hours != 1
                or self.bounded_test_interval_count != 3
            ):
                raise ValueError(
                    "Bounded integration-test schedules must be exactly one session "
                    "with three demand intervals."
                )

    @classmethod
    def three_interval_integration_test(cls) -> "EvaluationSchedule":
        """Return the explicit one-session, three-minute integration-test plan."""
        return cls(hours=1, bounded_test_interval_count=3)

    @property
    def is_bounded_integration_test(self) -> bool:
        return self.bounded_test_interval_count is not None

    @property
    def steps_per_interval(self) -> int:
        return round(self.decision_interval_seconds / self.step_length_seconds)

    @property
    def intervals_per_hour(self) -> int:
        if self.bounded_test_interval_count is not None:
            return self.bounded_test_interval_count
        return 3600 // self.decision_interval_seconds

    @property
    def steps_per_hour(self) -> int:
        return self.intervals_per_hour * self.steps_per_interval

    @property
    def demand_interval_count(self) -> int:
        return self.hours * self.intervals_per_hour

    @property
    def total_steps(self) -> int:
        return self.hours * self.steps_per_hour

    @property
    def duration_seconds(self) -> int:
        if self.bounded_test_interval_count is not None:
            return self.demand_interval_count * self.decision_interval_seconds
        return self.hours * 3600


class ObservationAccumulatorLifecycle(str, Enum):
    """How unconsumed live samples are handled across hourly SUMO restarts."""

    RESET_AT_HOUR = "reset_at_hour"
    CARRY_REMAINDER = "carry_remainder"


class ObservationKind(str, Enum):
    """Distinguish a live start observation from completed interval averages."""

    INITIAL_INSTANTANEOUS = "initial_instantaneous"
    COMPLETED_INTERVAL = "completed_interval"


@dataclass(frozen=True)
class ObservationSchedule:
    """Family-specific interval cadence and hourly accumulator policy.

    The first DQN action uses an instantaneous session-start observation.
    Subsequent actions use the preceding interval's accumulated samples.
    """

    decision_interval_seconds: int = 60
    hourly_accumulator_lifecycle: ObservationAccumulatorLifecycle = (
        ObservationAccumulatorLifecycle.RESET_AT_HOUR
    )

    def __post_init__(self) -> None:
        if self.decision_interval_seconds != 60:
            raise ValueError("DQN decisions must use 60-second intervals.")
        if not isinstance(
            self.hourly_accumulator_lifecycle, ObservationAccumulatorLifecycle
        ):
            raise TypeError(
                "hourly_accumulator_lifecycle must be an "
                "ObservationAccumulatorLifecycle value."
            )


ORIGINAL_DQN_OBSERVATION_SCHEDULE = ObservationSchedule(
    hourly_accumulator_lifecycle=ObservationAccumulatorLifecycle.RESET_AT_HOUR
)
IMPROVED_DQN_OBSERVATION_SCHEDULE = ObservationSchedule(
    hourly_accumulator_lifecycle=ObservationAccumulatorLifecycle.CARRY_REMAINDER
)
STABILITY_AWARE_DQN_OBSERVATION_SCHEDULE = ObservationSchedule(
    hourly_accumulator_lifecycle=ObservationAccumulatorLifecycle.CARRY_REMAINDER
)
ADAPTIVE_CONGESTION_DQN_OBSERVATION_SCHEDULE = ObservationSchedule(
    hourly_accumulator_lifecycle=ObservationAccumulatorLifecycle.CARRY_REMAINDER
)


@dataclass(frozen=True)
class CalibratorInterval:
    """Validated session-local 60-second half-open calibrator interval."""

    begin_seconds: float
    end_seconds: float

    def __post_init__(self) -> None:
        begin = _finite_seconds(self.begin_seconds, "begin_seconds")
        end = _finite_seconds(self.end_seconds, "end_seconds")
        if begin < 0 or begin >= 3600:
            raise ValueError("Calibrator interval begin must be within [0, 3600].")
        if begin % 60 != 0:
            raise ValueError("Calibrator interval begin must align to a 60-second boundary.")
        if end != begin + 60:
            raise ValueError("Calibrator interval must be exactly 60 seconds and half-open.")
        if end > 3600:
            raise ValueError("Calibrator interval cannot extend past the hourly session.")

    @classmethod
    def for_minute(cls, minute_index: int) -> "CalibratorInterval":
        if isinstance(minute_index, bool) or not isinstance(minute_index, int):
            raise TypeError("minute_index must be an integer.")
        if not 0 <= minute_index < 60:
            raise ValueError("minute_index must be in [0, 59].")
        begin = minute_index * 60
        return cls(float(begin), float(begin + 60))


def _finite_seconds(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be numeric.")
    converted = float(value)
    if not math.isfinite(converted):
        raise ValueError(f"{name} must be finite.")
    return converted


class SimulationSession(Protocol):
    """Minimal injected session interface; implementations may wrap TraCI."""

    def start(self) -> None: ...

    def simulation_step(self) -> None: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class RewardTransition:
    """Completed transition scored before selecting the next action."""

    previous_state: tuple[float, ...] | None
    previous_action_index: int
    previous_applied_vsl_kmh: float
    previous_demand_row_index: int | None
    current_observation: TrafficObservation
    previous_rewarded_vsl_kmh: float | None


@dataclass(frozen=True)
class EvaluationBoundaryEvent:
    """Pre-step event; its action applies to this demand row's next interval."""

    hour_index: int
    minute_index: int
    global_time_seconds: int
    demand_row_index: int
    calibrator_interval: CalibratorInterval
    reporting_label: str
    observation: TrafficObservation | None
    observation_kind: ObservationKind | None
    state: tuple[float, ...] | None
    action_index: int | None
    applied_vsl_kmh: int | None
    reward: float | None
    reward_transition: RewardTransition | None
    transition_context: EvaluationTransitionContext


@dataclass(frozen=True)
class IntervalReportMeasurements:
    """Optional adapter-supplied values for one completed report interval."""

    reference_flow_values: Mapping[str, Real] | None = None
    live_flow_measurements: Mapping[str, Real] | None = None
    tts_contribution: Real | None = None
    tts_cumulative: Real | None = None


@dataclass(frozen=True)
class IntervalCompletionEvent:
    """Completed demand interval, separate from the controller boundary event."""

    hour_index: int
    minute_index: int
    demand_row_index: int
    global_start_time_seconds: int
    global_end_time_seconds: int
    session_start_time_seconds: int
    session_end_time_seconds: int
    completed_observation: TrafficObservation | None
    action_index: int | None
    applied_vsl_kmh: int | None
    reference_flow_values: Mapping[str, Real] | None
    live_flow_measurements: Mapping[str, Real] | None
    tts_contribution: float | None
    tts_cumulative: float | None
    reporting_label: str


@dataclass(frozen=True)
class HourCompleteEvent:
    """All completed interval records for one reporting hour."""

    hour_index: int
    global_start_time_seconds: int
    global_end_time_seconds: int
    reporting_label: str
    intervals: tuple[IntervalCompletionEvent, ...]


@dataclass(frozen=True)
class EvaluationResult:
    """Counts for a successfully completed shared evaluation schedule."""

    hourly_sessions: int
    simulation_steps: int
    demand_intervals: int
    final_global_time_seconds: int


class _SimulationStepProgress:
    """Internal counter shared with the exception path for accurate reporting."""

    def __init__(self) -> None:
        self.completed_steps: int | None = None


class FixedVSLController:
    """Small controller-compatible constant-VSL baseline implementation."""

    def __init__(self, speed_kmh: int):
        if isinstance(speed_kmh, bool) or speed_kmh not in VSL_ACTIONS_KMH:
            raise ValueError(f"Fixed VSL must be one of {list(VSL_ACTIONS_KMH)} km/h.")
        self.fixed_vsl_kmh = int(speed_kmh)
        self.family_id = f"fixed_vsl_{self.fixed_vsl_kmh}"

    def validate_spec(self, spec: Mapping[str, Any]) -> None:
        configured = spec.get("speed_kmh")
        if configured is not None and configured != self.fixed_vsl_kmh:
            raise ValueError(
                f"Fixed VSL spec speed_kmh {configured!r} does not match "
                f"controller speed {self.fixed_vsl_kmh}."
            )

    def build_state(self, observation: TrafficObservation) -> tuple[float, ...]:
        observation.validated_values()
        return ()

    def select_action(self, state: Sequence[float]) -> int:
        del state
        return VSL_ACTIONS_KMH.index(self.fixed_vsl_kmh)

    def close(self) -> None:
        """No resources are held by a fixed controller."""


@dataclass
class RoutingState:
    """Opaque temporary and permanent state owned by an injected route adapter."""

    temporary: Any = None
    permanent: Any = None


class RoutingStateLifecycle(str, Enum):
    RESET_ALL = "reset_all"
    PERSIST_PERMANENT = "persist_permanent"


@dataclass(frozen=True)
class RoutingBoundaryContext:
    hour_index: int
    minute_index: int
    demand_row_index: int
    global_time_seconds: int
    session_time_seconds: float


@dataclass(frozen=True)
class GenevaReportSchema:
    """Column metadata for the legacy 25-column hourly Geneva report."""

    columns: tuple[str, ...] = (
        "f_E_in_ref", "f_E_in", "f_N_in_ref", "f_N_in", "f_S_in_ref", "f_S_in",
        "f_E_out_ref", "f_E_out", "f_N_out_ref", "f_N_out", "f_S_out_ref", "f_S_out",
        "TTS", "f_on_ramp_x12_N_ref", "f_on_ramp_x12_N", "f_on_ramp_x11_S_ref",
        "f_on_ramp_x11_S", "f_on_ramp_x15_E_ref", "f_on_ramp_x15_E",
        "f_on_ramp_x16_N_ref", "f_on_ramp_x16_N", "f_off_ramp_x13_S_ref",
        "f_off_ramp_x13_S", "f_off_ramp_x9_N_ref", "f_off_ramp_x9_N",
    )


GENEVA_REPORT_SCHEMA = GenevaReportSchema()


SessionFactory = Callable[[int], SimulationSession]
StepObservationProvider = Callable[
    [SimulationSession, int, int, int, int, float], TrafficObservation
]
InitialObservationProvider = Callable[
    [SimulationSession, int, int, int], TrafficObservation
]
CalibratorUpdateProvider = Callable[
    [SimulationSession, Mapping[str, Sequence[Sequence[Real]]], int, int, CalibratorInterval],
    None,
]
VSLApplier = Callable[[SimulationSession, int], None]
BoundaryEventSink = Callable[[EvaluationBoundaryEvent], None]
IntervalEventSink = Callable[[IntervalCompletionEvent], None]
HourCompleteSink = Callable[[HourCompleteEvent], None]
RewardProvider = Callable[[RewardTransition], Real | None]
RoutingUpdateProvider = Callable[
    [SimulationSession, Mapping[str, Sequence[Sequence[Real]]], RoutingBoundaryContext, RoutingState],
    RoutingState,
]
InitialRouteSetupProvider = Callable[
    [SimulationSession, Mapping[str, Sequence[Sequence[Real]]], RoutingBoundaryContext, RoutingState],
    RoutingState,
]
IntervalReportProvider = Callable[
    [SimulationSession, Mapping[str, Sequence[Sequence[Real]]], IntervalCompletionEvent],
    IntervalReportMeasurements | None,
]


class _ObservationAccumulator:
    """Accumulate source-equivalent means without assigning occupancy units."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.samples = 0
        self.vehicle_total = 0.0
        self.speed_total = 0.0
        self.speed_samples = 0
        self.occupancy_total = 0.0
        self.halting_total = 0.0
        self.maximum_halting = 0.0

    def add(self, observation: TrafficObservation) -> None:
        vehicle_count, speed, occupancy, halting, maximum_halting = (
            observation.validated_values()
        )
        self.samples += 1
        self.vehicle_total += vehicle_count
        if vehicle_count > 0:
            self.speed_total += speed
            self.speed_samples += 1
        self.occupancy_total += occupancy
        self.halting_total += halting
        self.maximum_halting = max(self.maximum_halting, maximum_halting)

    def value(self) -> TrafficObservation | None:
        if self.samples == 0:
            return None
        mean_speed = self.speed_total / self.speed_samples if self.speed_samples else 0.0
        return TrafficObservation(
            vehicle_count=self.vehicle_total / self.samples,
            mean_speed_kmh=mean_speed,
            occupancy_raw=self.occupancy_total / self.samples,
            average_halting=self.halting_total / self.samples,
            maximum_halting=self.maximum_halting,
        )


def run_shared_evaluation(
    *,
    controller: EvaluationController,
    prepared_data: Mapping[str, Sequence[Sequence[Real]]],
    reporting_labels: Sequence[str],
    session_factory: SessionFactory,
    dataset_clock: EvaluationDatasetClock,
    calibrator_update_provider: CalibratorUpdateProvider,
    apply_vsl: VSLApplier,
    initial_observation_provider: InitialObservationProvider | None = None,
    step_observation_provider: StepObservationProvider | None = None,
    observation_schedule: ObservationSchedule | None = None,
    boundary_event_sink: BoundaryEventSink | None = None,
    interval_event_sink: IntervalEventSink | None = None,
    hour_complete_sink: HourCompleteSink | None = None,
    reward_provider: RewardProvider | None = None,
    initial_route_setup_provider: InitialRouteSetupProvider | None = None,
    routing_update_provider: RoutingUpdateProvider | None = None,
    routing_state_lifecycle: RoutingStateLifecycle | None = None,
    interval_report_provider: IntervalReportProvider | None = None,
    schedule: EvaluationSchedule = EvaluationSchedule(),
    transition_context: EvaluationTransitionContext | None = None,
) -> EvaluationResult:
    """Run a mockable evaluation with no terminal step or demand row.

    After dependency validation, the engine takes ownership of ``controller``
    and closes it exactly once on success or failure. For each session the
    order at session minute zero is: SUMO session start, optional initial
    route setup, instantaneous DQN observation/action (or fixed VSL
    application), boundary event, then the first simulation step. The XML
    calibrator definitions provide the global initial [0, 60) interval. At
    every later global minute boundary, the calibrator callback receives the
    detector row for that interval. When a new hourly SUMO session starts, its
    first local interval is initialized from that hour's global detector row.
    Reporting events are emitted only after their intervals have completed.
    """
    is_fixed = getattr(controller, "fixed_vsl_kmh", None) is not None
    step_progress = _SimulationStepProgress()
    _validate_dependencies(
        controller=controller,
        prepared_data=prepared_data,
        reporting_labels=reporting_labels,
        session_factory=session_factory,
        dataset_clock=dataset_clock,
        calibrator_update_provider=calibrator_update_provider,
        apply_vsl=apply_vsl,
        initial_observation_provider=initial_observation_provider,
        step_observation_provider=step_observation_provider,
        observation_schedule=observation_schedule,
        initial_route_setup_provider=initial_route_setup_provider,
        routing_update_provider=routing_update_provider,
        routing_state_lifecycle=routing_state_lifecycle,
        interval_report_provider=interval_report_provider,
        schedule=schedule,
        is_fixed=is_fixed,
    )
    # Dependency validation completes before execution ownership transfers.
    # From this point, zero is an authoritative count until a step succeeds.
    step_progress.completed_steps = 0

    try:
        result = _run_validated_evaluation(
            controller=controller,
            prepared_data=prepared_data,
            reporting_labels=reporting_labels,
            session_factory=session_factory,
            dataset_clock=dataset_clock,
            calibrator_update_provider=calibrator_update_provider,
            apply_vsl=apply_vsl,
            initial_observation_provider=initial_observation_provider,
            step_observation_provider=step_observation_provider,
            observation_schedule=observation_schedule,
            boundary_event_sink=boundary_event_sink,
            interval_event_sink=interval_event_sink,
            hour_complete_sink=hour_complete_sink,
            reward_provider=reward_provider,
            initial_route_setup_provider=initial_route_setup_provider,
            routing_update_provider=routing_update_provider,
            routing_state_lifecycle=routing_state_lifecycle,
            interval_report_provider=interval_report_provider,
            schedule=schedule,
            transition_context=transition_context,
            is_fixed=is_fixed,
            step_progress=step_progress,
        )
    except BaseException as execution_error:
        _attach_completed_step_count(execution_error, step_progress.completed_steps)
        # Preserve the execution exception if controller cleanup also fails.
        try:
            controller.close()
        except BaseException:
            pass
        raise
    controller.close()
    return result


def _run_validated_evaluation(
    *,
    controller: EvaluationController,
    prepared_data: Mapping[str, Sequence[Sequence[Real]]],
    reporting_labels: Sequence[str],
    session_factory: SessionFactory,
    dataset_clock: EvaluationDatasetClock,
    calibrator_update_provider: CalibratorUpdateProvider,
    apply_vsl: VSLApplier,
    initial_observation_provider: InitialObservationProvider | None,
    step_observation_provider: StepObservationProvider | None,
    observation_schedule: ObservationSchedule | None,
    boundary_event_sink: BoundaryEventSink | None,
    interval_event_sink: IntervalEventSink | None,
    hour_complete_sink: HourCompleteSink | None,
    reward_provider: RewardProvider | None,
    initial_route_setup_provider: InitialRouteSetupProvider | None,
    routing_update_provider: RoutingUpdateProvider | None,
    routing_state_lifecycle: RoutingStateLifecycle | None,
    interval_report_provider: IntervalReportProvider | None,
    schedule: EvaluationSchedule,
    transition_context: EvaluationTransitionContext | None,
    is_fixed: bool,
    step_progress: _SimulationStepProgress,
) -> EvaluationResult:
    context = transition_context if transition_context is not None else EvaluationTransitionContext()
    fixed_action_index = None
    fixed_speed = None
    if is_fixed:
        fixed_action_index = _validate_action_index(controller.select_action(()))
        fixed_speed = getattr(controller, "fixed_vsl_kmh")
        if VSL_ACTIONS_KMH[fixed_action_index] != fixed_speed:
            raise ValueError("Fixed controller action does not match fixed_vsl_kmh.")

    decision_accumulator = _ObservationAccumulator()
    interval_accumulator = _ObservationAccumulator()
    routing_state = RoutingState()
    completed_sessions = 0
    total_steps = 0
    interval_count = 0

    for hour_index in range(schedule.hours):
        if not is_fixed and observation_schedule.hourly_accumulator_lifecycle is ObservationAccumulatorLifecycle.RESET_AT_HOUR:
            decision_accumulator.reset()
        interval_accumulator.reset()
        _reset_transition_context(context)

        if initial_route_setup_provider is not None or routing_update_provider is not None:
            if routing_state_lifecycle is RoutingStateLifecycle.PERSIST_PERMANENT:
                routing_state = RoutingState(permanent=routing_state.permanent)
            else:
                routing_state = RoutingState()

        session = session_factory(hour_index)
        started = False
        hourly_events: list[IntervalCompletionEvent] = []
        try:
            try:
                session.start()
            except BaseException as startup_error:
                # A backend may have attempted cleanup itself and retained
                # owned resources when that cleanup failed. Always give the
                # session one close() retry, while keeping startup as the
                # primary exception.
                try:
                    session.close()
                except BaseException as cleanup_error:
                    _attach_session_cleanup_failure(startup_error, cleanup_error)
                else:
                    if getattr(startup_error, "cleanup_error", None) is not None:
                        _add_exception_note(
                            startup_error,
                            "The session's initial startup cleanup failed; the engine's "
                            "close() retry completed successfully.",
                        )
                raise
            started = True

            for minute_index in range(schedule.intervals_per_hour):
                global_time = hour_index * 3600 + minute_index * 60
                row_index = dataset_clock.demand_row_for_hour_minute(
                    hour_index, minute_index
                )
                clock_row = dataset_clock.demand_row_at(global_time)
                if clock_row != row_index:
                    raise RuntimeError(
                        f"Dataset clock disagreement at {global_time}s: "
                        f"hour/minute row={row_index}, time row={clock_row}."
                    )
                interval = CalibratorInterval.for_minute(minute_index)

                # Preserve XML values for the evaluation's initial [0, 60)
                # interval. At every later global boundary, including local
                # minute zero after an hourly restart, install the detector
                # row for the interval that just completed. This keeps the
                # restarted sessions aligned with the legacy continuous clock.
                if global_time > 0:
                    calibrator_row = row_index - 1
                    calibrator_update_provider(
                        session,
                        prepared_data,
                        calibrator_row,
                        global_time,
                        interval,
                    )

                if minute_index == 0 and initial_route_setup_provider is not None:
                    route_context = RoutingBoundaryContext(
                        hour_index=hour_index,
                        minute_index=minute_index,
                        demand_row_index=row_index,
                        global_time_seconds=global_time,
                        session_time_seconds=interval.begin_seconds,
                    )
                    updated_state = initial_route_setup_provider(
                        session, prepared_data, route_context, routing_state
                    )
                    if not isinstance(updated_state, RoutingState):
                        raise TypeError(
                            "initial_route_setup_provider must return RoutingState."
                        )
                    routing_state = updated_state

                observation: TrafficObservation | None = None
                observation_kind: ObservationKind | None = None
                state: tuple[float, ...] | None = None
                if is_fixed:
                    action_index = fixed_action_index
                    applied_speed = fixed_speed
                    if minute_index == 0:
                        apply_vsl(session, applied_speed)
                elif minute_index == 0:
                    initial_observation = initial_observation_provider(
                        session, hour_index, row_index, global_time
                    )
                    if not isinstance(initial_observation, TrafficObservation):
                        raise TypeError(
                            "initial_observation_provider must return TrafficObservation."
                        )
                    initial_observation.validated_values()
                    observation = initial_observation
                    observation_kind = ObservationKind.INITIAL_INSTANTANEOUS
                    state = tuple(controller.build_state(observation))
                    action_index = _validate_action_index(controller.select_action(state))
                    applied_speed = VSL_ACTIONS_KMH[action_index]
                    apply_vsl(session, applied_speed)
                else:
                    observation = decision_accumulator.value()
                    if observation is None:
                        raise RuntimeError(
                            "No live observations were collected for the initial "
                            "or preceding DQN measurement interval."
                        )
                    decision_accumulator.reset()
                    observation_kind = ObservationKind.COMPLETED_INTERVAL
                    state = tuple(controller.build_state(observation))
                    action_index = _validate_action_index(controller.select_action(state))
                    applied_speed = VSL_ACTIONS_KMH[action_index]
                    apply_vsl(session, applied_speed)

                reward_transition = _build_reward_transition(context, observation)
                reward = None
                if reward_transition is not None:
                    if reward_provider is not None:
                        reward_value = reward_provider(reward_transition)
                        if reward_value is not None:
                            if isinstance(reward_value, bool) or not isinstance(reward_value, Real):
                                raise ValueError("reward_provider must return a numeric value or None.")
                            reward = float(reward_value)
                            if not math.isfinite(reward):
                                raise ValueError("reward_provider must return a finite value.")
                    context.previous_rewarded_vsl_kmh = (
                        reward_transition.previous_applied_vsl_kmh
                        if reward is not None
                        else context.previous_rewarded_vsl_kmh
                    )

                if action_index is not None and applied_speed is not None:
                    context.previous_state = state
                    context.previous_selected_action = action_index
                    context.previously_applied_vsl_kmh = float(applied_speed)
                    context.previous_mean_speed_kmh = (
                        float(observation.mean_speed_kmh) if observation is not None else None
                    )
                    context.previous_demand_row_index = row_index

                if minute_index > 0 and routing_update_provider is not None:
                    route_context = RoutingBoundaryContext(
                        hour_index=hour_index,
                        minute_index=minute_index,
                        demand_row_index=row_index,
                        global_time_seconds=global_time,
                        session_time_seconds=interval.begin_seconds,
                    )
                    updated_state = routing_update_provider(
                        session, prepared_data, route_context, routing_state
                    )
                    if not isinstance(updated_state, RoutingState):
                        raise TypeError("routing_update_provider must return RoutingState.")
                    routing_state = updated_state

                if boundary_event_sink is not None:
                    boundary_event_sink(EvaluationBoundaryEvent(
                        hour_index=hour_index,
                        minute_index=minute_index,
                        global_time_seconds=global_time,
                        demand_row_index=row_index,
                        calibrator_interval=interval,
                        reporting_label=reporting_labels[hour_index],
                        observation=observation,
                        observation_kind=observation_kind,
                        state=state,
                        action_index=action_index,
                        applied_vsl_kmh=applied_speed,
                        reward=reward,
                        reward_transition=reward_transition,
                        transition_context=replace(context),
                    ))

                interval_accumulator.reset()
                for step_index in range(schedule.steps_per_interval):
                    session.simulation_step()
                    total_steps += 1
                    step_progress.completed_steps = total_steps
                    if step_observation_provider is not None:
                        sample_time = (
                            global_time
                            + (step_index + 1) * schedule.step_length_seconds
                        )
                        sample = step_observation_provider(
                            session, hour_index, minute_index, row_index,
                            step_index, sample_time,
                        )
                        if not isinstance(sample, TrafficObservation):
                            raise TypeError(
                                "step_observation_provider must return TrafficObservation."
                            )
                        interval_accumulator.add(sample)
                        if not is_fixed:
                            decision_accumulator.add(sample)

                completed_observation = interval_accumulator.value()
                report_event = IntervalCompletionEvent(
                    hour_index=hour_index,
                    minute_index=minute_index,
                    demand_row_index=row_index,
                    global_start_time_seconds=global_time,
                    global_end_time_seconds=global_time + schedule.decision_interval_seconds,
                    session_start_time_seconds=int(interval.begin_seconds),
                    session_end_time_seconds=int(interval.end_seconds),
                    completed_observation=completed_observation,
                    action_index=action_index,
                    applied_vsl_kmh=applied_speed,
                    reference_flow_values=None,
                    live_flow_measurements=None,
                    tts_contribution=None,
                    tts_cumulative=None,
                    reporting_label=reporting_labels[hour_index],
                )
                if interval_report_provider is not None:
                    report_data = interval_report_provider(
                        session, prepared_data, report_event
                    )
                    if report_data is not None:
                        if not isinstance(report_data, IntervalReportMeasurements):
                            raise TypeError(
                                "interval_report_provider must return "
                                "IntervalReportMeasurements or None."
                            )
                        report_event = replace(
                            report_event,
                            reference_flow_values=_validated_measurements(
                                report_data.reference_flow_values, "reference_flow_values"
                            ),
                            live_flow_measurements=_validated_measurements(
                                report_data.live_flow_measurements, "live_flow_measurements"
                            ),
                            tts_contribution=_optional_nonnegative_float(
                                report_data.tts_contribution, "tts_contribution"
                            ),
                            tts_cumulative=_optional_nonnegative_float(
                                report_data.tts_cumulative, "tts_cumulative"
                            ),
                        )
                if interval_event_sink is not None:
                    interval_event_sink(report_event)
                hourly_events.append(report_event)
                interval_accumulator.reset()
                interval_count += 1
        finally:
            if started:
                session.close()

        if len(hourly_events) != schedule.intervals_per_hour:
            raise RuntimeError(
                f"Hour {hour_index} completed {len(hourly_events)} intervals; "
                f"expected {schedule.intervals_per_hour}."
            )
        if hour_complete_sink is not None and not schedule.is_bounded_integration_test:
            hour_complete_sink(HourCompleteEvent(
                hour_index=hour_index,
                global_start_time_seconds=hour_index * 3600,
                global_end_time_seconds=(hour_index + 1) * 3600,
                reporting_label=reporting_labels[hour_index],
                intervals=tuple(hourly_events),
            ))
        if not is_fixed and observation_schedule.hourly_accumulator_lifecycle is ObservationAccumulatorLifecycle.RESET_AT_HOUR:
            # Represents the legacy original-DQN terminal reset without its
            # extra SUMO step or a terminal observation/action.
            decision_accumulator.reset()

        completed_sessions += 1

    return EvaluationResult(
        hourly_sessions=completed_sessions,
        simulation_steps=total_steps,
        demand_intervals=interval_count,
        final_global_time_seconds=schedule.duration_seconds,
    )


def _reset_transition_context(context: EvaluationTransitionContext) -> None:
    context.previous_state = None
    context.previous_selected_action = None
    context.previously_applied_vsl_kmh = None
    context.previous_mean_speed_kmh = None
    context.previous_rewarded_vsl_kmh = None
    context.previous_demand_row_index = None


def _build_reward_transition(
    context: EvaluationTransitionContext,
    current_observation: TrafficObservation | None,
) -> RewardTransition | None:
    if (
        current_observation is None
        or context.previous_selected_action is None
        or context.previously_applied_vsl_kmh is None
    ):
        return None
    return RewardTransition(
        previous_state=context.previous_state,
        previous_action_index=context.previous_selected_action,
        previous_applied_vsl_kmh=float(context.previously_applied_vsl_kmh),
        previous_demand_row_index=context.previous_demand_row_index,
        current_observation=current_observation,
        previous_rewarded_vsl_kmh=context.previous_rewarded_vsl_kmh,
    )


def _optional_nonnegative_float(value: Real | None, name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be numeric or None.")
    converted = float(value)
    if not math.isfinite(converted) or converted < 0:
        raise ValueError(f"{name} must be finite and nonnegative.")
    return converted


def _validated_measurements(
    values: Mapping[str, Real] | None, name: str
) -> Mapping[str, float] | None:
    if values is None:
        return None
    if not isinstance(values, Mapping):
        raise ValueError(f"{name} must be a mapping or None.")
    validated: dict[str, float] = {}
    for key, value in values.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(f"{name} keys must be non-empty strings.")
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError(f"{name}[{key!r}] must be numeric.")
        numeric = float(value)
        if not math.isfinite(numeric) or numeric < 0:
            raise ValueError(f"{name}[{key!r}] must be finite and nonnegative.")
        validated[key] = numeric
    return validated


def _add_exception_note(error: BaseException, message: str) -> None:
    add_note = getattr(error, "add_note", None)
    if callable(add_note):
        add_note(message)


def _attach_session_cleanup_failure(
    startup_error: BaseException,
    cleanup_error: BaseException,
) -> None:
    """Keep the startup exception primary while exposing the close retry error."""
    existing = getattr(startup_error, "session_cleanup_errors", ())
    if not isinstance(existing, tuple):
        existing = (existing,)
    try:
        startup_error.session_cleanup_errors = (*existing, cleanup_error)
    except BaseException:
        pass
    _add_exception_note(
        startup_error,
        f"Additional session cleanup failure during startup retry: {cleanup_error}",
    )


def _attach_completed_step_count(
    error: BaseException, completed_steps: int | None
) -> None:
    """Attach the engine's actual successful-step count for failed-run reports."""
    if completed_steps is None:
        return
    try:
        error._shared_evaluation_completed_simulation_steps = completed_steps
    except BaseException:
        _add_exception_note(
            error,
            "Completed simulation-step count was unavailable to the event collector.",
        )


def _validate_action_index(action_index: Any) -> int:
    if isinstance(action_index, bool) or not isinstance(action_index, int):
        raise ValueError("Controller action must be an integer action index.")
    if not 0 <= action_index < len(VSL_ACTIONS_KMH):
        raise ValueError(
            f"Controller action index must be in [0, {len(VSL_ACTIONS_KMH) - 1}]."
        )
    return action_index


def _validate_dependencies(
    *,
    controller: EvaluationController,
    prepared_data: Mapping[str, Sequence[Sequence[Real]]],
    reporting_labels: Sequence[str],
    session_factory: SessionFactory,
    dataset_clock: EvaluationDatasetClock,
    calibrator_update_provider: CalibratorUpdateProvider,
    apply_vsl: VSLApplier,
    initial_observation_provider: InitialObservationProvider | None,
    step_observation_provider: StepObservationProvider | None,
    observation_schedule: ObservationSchedule | None,
    routing_update_provider: RoutingUpdateProvider | None,
    routing_state_lifecycle: RoutingStateLifecycle | None,
    interval_report_provider: IntervalReportProvider | None,
    schedule: EvaluationSchedule,
    is_fixed: bool,
    initial_route_setup_provider: InitialRouteSetupProvider | None,
) -> None:
    if not isinstance(schedule, EvaluationSchedule):
        raise TypeError("schedule must be an EvaluationSchedule.")
    if schedule.is_bounded_integration_test and not is_fixed:
        raise ValueError(
            "The bounded three-interval integration-test schedule is supported "
            "only for fixed-VSL controllers."
        )
    if not isinstance(dataset_clock, EvaluationDatasetClock):
        raise TypeError("dataset_clock must be an EvaluationDatasetClock.")
    if not isinstance(prepared_data, Mapping) or not prepared_data:
        raise ValueError("prepared_data must be a non-empty detector-record mapping.")
    required_rows = schedule.demand_interval_count
    record_count = None
    for detector_id, records in prepared_data.items():
        if not isinstance(detector_id, str) or not detector_id:
            raise ValueError("Prepared detector IDs must be non-empty strings.")
        try:
            current_length = len(records)
        except TypeError as exc:
            raise ValueError(f"Records for detector {detector_id!r} must be sized.") from exc
        if current_length < required_rows:
            raise ValueError(
                f"Detector {detector_id!r} has {current_length} records; "
                f"at least {required_rows} demand records are required."
            )
        if record_count is None:
            record_count = current_length
        elif current_length != record_count:
            raise ValueError("Prepared detector record lengths must be consistent.")
        for row_index, record in enumerate(records):
            if not isinstance(record, (list, tuple)) or len(record) != 4:
                raise ValueError(
                    f"Record {row_index} for detector {detector_id!r} "
                    "must contain four standardized values."
                )
            for value_index, value in enumerate(record):
                if isinstance(value, bool) or not isinstance(value, Real):
                    raise ValueError(
                        f"Record {row_index}, value {value_index} for detector "
                        f"{detector_id!r} must be numeric."
                    )
                numeric = float(value)
                if not math.isfinite(numeric) or numeric < 0:
                    raise ValueError(
                        f"Record {row_index}, value {value_index} for detector "
                        f"{detector_id!r} must be finite and nonnegative."
                    )

    if isinstance(reporting_labels, (str, bytes)) or len(reporting_labels) < schedule.hours:
        raise ValueError(f"At least {schedule.hours} separate reporting labels are required.")
    if any(
        not isinstance(label, str) or not label.strip()
        for label in reporting_labels[:schedule.hours]
    ):
        raise ValueError("Reporting labels must be non-empty strings.")

    if observation_schedule is not None:
        if not isinstance(observation_schedule, ObservationSchedule):
            raise TypeError("observation_schedule must be an ObservationSchedule.")
        if observation_schedule.decision_interval_seconds != schedule.decision_interval_seconds:
            raise ValueError("Observation and evaluation decision intervals must match.")
    if not is_fixed:
        if observation_schedule is None:
            raise ValueError("DQN controllers require an explicit ObservationSchedule.")
        if initial_observation_provider is None:
            raise ValueError(
                "DQN controllers require an initial instantaneous observation provider."
            )
        if step_observation_provider is None:
            raise ValueError("DQN controllers require a per-step observation provider.")
    if initial_observation_provider is not None and not callable(initial_observation_provider):
        raise TypeError("initial_observation_provider must be callable or None.")
    if step_observation_provider is not None and not callable(step_observation_provider):
        raise TypeError("step_observation_provider must be callable or None.")
    if initial_route_setup_provider is not None and not callable(initial_route_setup_provider):
        raise TypeError("initial_route_setup_provider must be callable or None.")
    if routing_update_provider is not None and not callable(routing_update_provider):
        raise TypeError("routing_update_provider must be callable or None.")
    if (initial_route_setup_provider is not None or routing_update_provider is not None) and not isinstance(
        routing_state_lifecycle, RoutingStateLifecycle
    ):
        raise ValueError(
            "routing_state_lifecycle must be explicitly configured when a route "
            "setup or update callback is supplied."
        )
    if interval_report_provider is not None and not callable(interval_report_provider):
        raise TypeError("interval_report_provider must be callable or None.")

    for name, dependency in (
        ("controller", controller),
        ("session_factory", session_factory),
        ("calibrator_update_provider", calibrator_update_provider),
        ("apply_vsl", apply_vsl),
    ):
        if name == "controller":
            methods = ("build_state", "select_action", "close")
            if not all(callable(getattr(dependency, method, None)) for method in methods):
                raise TypeError("controller must implement build_state, select_action, and close.")
        elif not callable(dependency):
            raise TypeError(f"{name} must be callable.")
