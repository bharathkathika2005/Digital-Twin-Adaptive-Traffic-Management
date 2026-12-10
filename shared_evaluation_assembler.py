"""Import-safe assembly of production components for shared SUMO evaluation.

This module constructs callbacks and adapters only when ``build_shared_evaluation``
is explicitly called. It does not load a workbook or checkpoint, create output
directories, start SUMO, or execute the pipeline. A caller must supply a
prevalidated payload, an existing empty per-run output directory, and a
controller whose checkpoint selection has already been explicitly verified.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from typing import Any, Callable, Mapping, Sequence

from dataset_compatibility_validator import DatasetCompatibilityValidator
from dqn_evaluation_controllers import (
    ADAPTER_TYPES,
)
from evaluation_dataset_clock import EvaluationDatasetClock
from evaluation_event_sinks import DQNRewardReporter, EvaluationEventCollector
from geneva_hourly_report_adapter import GenevaHourlyReportAdapter
from geneva_ramp_flow_provider import GenevaRampFlowProvider
from geneva_traffic_calculation_provider import GenevaTrafficCalculationProvider
from shared_sumo_evaluation_engine import (
    ADAPTIVE_CONGESTION_DQN_OBSERVATION_SCHEDULE,
    EvaluationSchedule,
    FixedVSLController,
    IMPROVED_DQN_OBSERVATION_SCHEDULE,
    ORIGINAL_DQN_OBSERVATION_SCHEDULE,
    RoutingStateLifecycle,
    STABILITY_AWARE_DQN_OBSERVATION_SCHEDULE,
    run_shared_evaluation,
)
from sumo_calibrator_adapter import GenevaCalibratorAdapter
from sumo_dynamic_routing_adapter import GenevaDynamicRoutingAdapter
from sumo_observation_provider import SumoObservationProvider
from sumo_session_backend import SumoSessionFactory, validate_sumo_flow_file
from sumo_vsl_adapter import SumoVSLAdapter


GENEVA_NETWORK_NAME = "Geneva Motorway Scenario-II"
GENEVA_VSL_EDGE = "N_ES149"
GENEVA_ACTIONS_KMH = (60, 80, 100, 120)
SUPPORTED_DQN_FAMILIES = frozenset(ADAPTER_TYPES)
FIXED_STRATEGIES = {f"fixed_vsl_{speed}": speed for speed in GENEVA_ACTIONS_KMH}
OBSERVATION_SCHEDULES = {
    "original": ORIGINAL_DQN_OBSERVATION_SCHEDULE,
    "improved": IMPROVED_DQN_OBSERVATION_SCHEDULE,
    "stability_aware": STABILITY_AWARE_DQN_OBSERVATION_SCHEDULE,
    "adaptive_congestion": ADAPTIVE_CONGESTION_DQN_OBSERVATION_SCHEDULE,
}
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class SharedEvaluationAssemblyError(ValueError):
    """Raised when a shared evaluation assembly fails preflight."""


class SharedEvaluationExecutionDisabled(RuntimeError):
    """Raised when execution is attempted without explicit authorization."""


@dataclass
class SharedEvaluationAssembly:
    """Run-scoped production dependencies and their shared-engine arguments."""

    strategy_id: str
    dataset_id: str
    controller: Any
    prepared_data: Mapping[str, Sequence[Sequence[float]]]
    reporting_labels: Sequence[str]
    output_root: Path
    session_factory: Callable[[int], Any]
    dataset_clock: EvaluationDatasetClock
    traffic_group_calculator: Any
    ramp_flow_provider: GenevaRampFlowProvider
    traffic_calculation_provider: GenevaTrafficCalculationProvider
    observation_provider: SumoObservationProvider
    vsl_adapter: SumoVSLAdapter
    calibrator_adapter: GenevaCalibratorAdapter
    routing_adapter: GenevaDynamicRoutingAdapter
    report_adapter: GenevaHourlyReportAdapter
    event_collector: EvaluationEventCollector
    schedule: EvaluationSchedule
    observation_schedule: Any | None
    reward_provider: Callable[[Any], Any] | None = None
    boundary_event_sink: Callable[[Any], Any] | None = None
    interval_event_sink: Callable[[Any], Any] | None = None
    user_hour_complete_sink: Callable[[Any], Any] | None = None
    _executed: bool = field(default=False, init=False, repr=False)

    def engine_arguments(self) -> dict[str, Any]:
        """Return the exact callback bundle consumed by the shared engine."""

        return {
            "controller": self.controller,
            "prepared_data": self.prepared_data,
            "reporting_labels": self.reporting_labels,
            "session_factory": self.session_factory,
            "dataset_clock": self.dataset_clock,
            "calibrator_update_provider": self.calibrator_adapter.update,
            "apply_vsl": self.vsl_adapter.apply_to_session,
            "initial_observation_provider": self.observation_provider.initial_observation,
            "step_observation_provider": self._step_observation,
            "observation_schedule": self.observation_schedule,
            "boundary_event_sink": self._boundary_event,
            "interval_event_sink": self._interval_event,
            "hour_complete_sink": self._hour_complete,
            "reward_provider": self.reward_provider,
            "initial_route_setup_provider": self.routing_adapter.initial_route_setup,
            "routing_update_provider": self.routing_adapter.routing_update,
            "routing_state_lifecycle": RoutingStateLifecycle.PERSIST_PERMANENT,
            "interval_report_provider": self.report_adapter.interval_report_provider,
            "schedule": self.schedule,
        }

    def _boundary_event(self, event: Any) -> None:
        self.event_collector.on_boundary(event)
        if self.boundary_event_sink is not None:
            self.boundary_event_sink(event)

    def _interval_event(self, event: Any) -> None:
        self.event_collector.on_interval(event)
        if self.interval_event_sink is not None:
            self.interval_event_sink(event)

    def _step_observation(
        self,
        session: Any,
        hour_index: int,
        minute_index: int,
        demand_row_index: int,
        step_index: int,
        sample_time_seconds: float,
    ):
        observation = self.report_adapter.step_observation(
            session,
            hour_index,
            minute_index,
            demand_row_index,
            step_index,
            sample_time_seconds,
        )
        self.traffic_calculation_provider.step_vehicle_discovery(
            session,
            hour_index,
            minute_index,
            demand_row_index,
            step_index,
            sample_time_seconds,
        )
        return observation

    def _hour_complete(self, event: Any) -> None:
        # Keep the legacy workbook report and event summary tied to the same hour.
        self.report_adapter.hour_complete_sink(event)
        self.event_collector.on_hour_complete(event)
        if self.user_hour_complete_sink is not None:
            self.user_hour_complete_sink(event)

    def close_non_engine_resources(self) -> None:
        """Close the run-scoped traffic cache; the engine owns controller/sessions."""

        self.traffic_calculation_provider.close()


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise SharedEvaluationAssemblyError(f"{label} must be a mapping.")
    return value


def _validate_geneva_configuration(
    network_config: Mapping[str, Any], simulation_config: Mapping[str, Any]
) -> None:
    if network_config.get("network_name") != GENEVA_NETWORK_NAME:
        raise SharedEvaluationAssemblyError(
            f"Only {GENEVA_NETWORK_NAME!r} is supported by this assembler."
        )
    expected_values = {
        "simulation_duration_hours": 24,
        "decision_interval_seconds": 60,
        "step_length": 0.25,
        "measurement_interval_seconds": 1,
        "seconds_per_minute": 60,
        "seconds_per_hour": 3600,
    }
    for field_name, expected in expected_values.items():
        if simulation_config.get(field_name) != expected:
            raise SharedEvaluationAssemblyError(
                f"simulation_config.{field_name} must be {expected!r}; "
                f"found {simulation_config.get(field_name)!r}."
            )
    if network_config.get("step_length") != 0.25:
        raise SharedEvaluationAssemblyError("network_config.step_length must be 0.25 seconds.")
    vsl_config = simulation_config.get("vsl")
    if not isinstance(vsl_config, Mapping):
        raise SharedEvaluationAssemblyError("simulation_config.vsl must be an object.")
    if vsl_config.get("control_edge") != GENEVA_VSL_EDGE:
        raise SharedEvaluationAssemblyError(
            f"The shared Geneva evaluation control edge must remain {GENEVA_VSL_EDGE}."
        )
    if vsl_config.get("actions") != list(GENEVA_ACTIONS_KMH):
        raise SharedEvaluationAssemblyError(
            f"simulation_config.vsl.actions must be {list(GENEVA_ACTIONS_KMH)}."
        )


def _validate_controller(
    strategy_id: Any,
    controller: Any,
    controller_spec: Mapping[str, Any] | None,
    project_root: Path,
) -> tuple[str, int | None, Any | None]:
    if not isinstance(strategy_id, str) or not strategy_id.strip():
        raise SharedEvaluationAssemblyError("strategy_id must be a non-empty string.")
    if controller is None:
        raise SharedEvaluationAssemblyError("A selected evaluation controller is required.")

    if strategy_id in FIXED_STRATEGIES:
        expected_speed = FIXED_STRATEGIES[strategy_id]
        if not isinstance(controller, FixedVSLController):
            raise SharedEvaluationAssemblyError(
                f"Strategy {strategy_id!r} requires FixedVSLController."
            )
        if controller.fixed_vsl_kmh != expected_speed:
            raise SharedEvaluationAssemblyError(
                f"Strategy {strategy_id!r} requires fixed VSL {expected_speed} km/h; "
                f"controller supplies {controller.fixed_vsl_kmh!r}."
            )
        if controller_spec is not None:
            raise SharedEvaluationAssemblyError(
                "Fixed-VSL strategies do not accept a DQN controller spec."
            )
        return strategy_id, expected_speed, None

    if strategy_id not in SUPPORTED_DQN_FAMILIES:
        raise SharedEvaluationAssemblyError(
            f"Unsupported evaluation strategy {strategy_id!r}."
        )
    expected_controller_type = ADAPTER_TYPES[strategy_id]
    if not isinstance(controller, expected_controller_type):
        raise SharedEvaluationAssemblyError(
            f"Strategy {strategy_id!r} requires {expected_controller_type.__name__}."
        )
    if getattr(controller, "family_id", None) != strategy_id:
        raise SharedEvaluationAssemblyError(
            f"Controller family does not match strategy {strategy_id!r}."
        )
    if not isinstance(controller_spec, Mapping):
        raise SharedEvaluationAssemblyError(
            "DQN strategies require an explicit controller_spec with selected "
            "checkpoint_path and checkpoint_sha256."
        )
    checkpoint_path_value = controller_spec.get("checkpoint_path")
    checkpoint_hash = controller_spec.get("checkpoint_sha256")
    if not isinstance(checkpoint_path_value, str) or not checkpoint_path_value.strip():
        raise SharedEvaluationAssemblyError(
            "DQN controller_spec.checkpoint_path must be explicitly selected."
        )
    if not isinstance(checkpoint_hash, str) or not _SHA256_PATTERN.fullmatch(checkpoint_hash):
        raise SharedEvaluationAssemblyError(
            "DQN controller_spec.checkpoint_sha256 must be a lowercase SHA-256 digest."
        )
    validate_spec = getattr(controller, "validate_spec", None)
    if not callable(validate_spec):
        raise SharedEvaluationAssemblyError("DQN controller must provide validate_spec().")
    try:
        validate_spec(controller_spec)
    except (TypeError, ValueError) as exc:
        raise SharedEvaluationAssemblyError(
            f"DQN controller spec is incompatible: {exc}"
        ) from exc

    checkpoint_path = Path(checkpoint_path_value).expanduser()
    if not checkpoint_path.is_absolute():
        checkpoint_path = project_root / checkpoint_path
    checkpoint_path = checkpoint_path.resolve()
    if not checkpoint_path.is_file():
        raise SharedEvaluationAssemblyError(
            f"Selected DQN checkpoint is not a regular file: {checkpoint_path}"
        )
    return strategy_id, None, controller_spec


def _paths_overlap(path: Path, protected: Path) -> bool:
    path = path.resolve()
    protected = protected.resolve()
    return path == protected or path in protected.parents or protected in path.parents


def _validated_flow_override(
    value: str | Path | None, project_root: Path, output_path: Path
) -> Path | None:
    if value is None:
        return None
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise SharedEvaluationAssemblyError(
            "flow_file_override must be a non-empty path when provided."
        )
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = project_root / path
    path = path.resolve()
    if _paths_overlap(output_path, path):
        raise SharedEvaluationAssemblyError(
            f"Evaluation output overlaps experimental flow input: {path}"
        )
    try:
        path = validate_sumo_flow_file(path)
    except (OSError, ValueError) as exc:
        raise SharedEvaluationAssemblyError(
            f"Experimental flow override is invalid: {exc}"
        ) from exc
    return path


def build_shared_evaluation(
    *,
    prepared_data: Mapping[str, Sequence[Sequence[float]]],
    reporting_labels: Sequence[str],
    dataset_id: str,
    dataset_config: Mapping[str, Any],
    network_config: Mapping[str, Any],
    traffic_group_config: Mapping[str, Any],
    simulation_config: Mapping[str, Any],
    traffic_group_calculator: Any,
    strategy_id: str,
    controller: Any,
    output_root: str | Path,
    session_output_base: str | Path,
    run_id: str,
    project_root: str | Path,
    controller_spec: Mapping[str, Any] | None = None,
    reward_provider: Callable[[Any], Any] | None = None,
    boundary_event_sink: Callable[[Any], Any] | None = None,
    interval_event_sink: Callable[[Any], Any] | None = None,
    hour_complete_sink: Callable[[Any], Any] | None = None,
    simplex_solver: Callable[..., Any] | None = None,
    simplex_random_source: Any | None = None,
    traci_api: Any | None = None,
    process_factory: Any | None = None,
    session_factory_type: Any = SumoSessionFactory,
    schedule: EvaluationSchedule | None = None,
    flow_file_override: str | Path | None = None,
    runtime_provenance_context: Mapping[str, Any] | None = None,
) -> SharedEvaluationAssembly:
    """Build all production adapters without starting SUMO or loading weights.

    ``output_root`` is the already-created, empty strategy/run directory where
    hourly subdirectories will be placed. ``session_output_base`` is the
    ancestor passed to ``SumoSessionFactory``; its strategy/run/hour layout
    must resolve each session's parent to ``output_root``.
    """

    prepared_data = _mapping(prepared_data, "prepared_data")
    dataset_config = _mapping(dataset_config, "dataset_config")
    network_config = _mapping(network_config, "network_config")
    traffic_group_config = _mapping(traffic_group_config, "traffic_group_config")
    simulation_config = _mapping(simulation_config, "simulation_config")
    if not isinstance(dataset_id, str) or not _SHA256_PATTERN.fullmatch(dataset_id):
        raise SharedEvaluationAssemblyError(
            "dataset_id must be a lowercase 64-character SHA-256 identifier."
        )
    if not callable(getattr(traffic_group_calculator, "calculate", None)):
        raise SharedEvaluationAssemblyError(
            "traffic_group_calculator must provide calculate(prepared_data, row)."
        )
    if (
        getattr(traffic_group_calculator, "GROUPS", None)
        != traffic_group_config.get("traffic_groups")
        or getattr(traffic_group_calculator, "SPEED_GROUPS", None)
        != traffic_group_config.get("speed_groups")
    ):
        raise SharedEvaluationAssemblyError(
            "The supplied traffic_group_calculator does not match traffic_group_config."
        )

    root = Path(project_root).expanduser().resolve()
    _validate_geneva_configuration(network_config, simulation_config)
    strategy_id, _fixed_speed, selected_spec = _validate_controller(
        strategy_id, controller, controller_spec, root
    )
    runtime_context = dict(runtime_provenance_context or {})
    runtime_context.setdefault("controller_id", strategy_id)
    runtime_context.setdefault(
        "controller_type", "fixed_vsl" if _fixed_speed is not None else "dqn"
    )
    if selected_spec is not None:
        runtime_context.setdefault("checkpoint_path", selected_spec.get("checkpoint_path"))
        runtime_context.setdefault("checkpoint_sha256", selected_spec.get("checkpoint_sha256"))
    if _fixed_speed is not None and reward_provider is not None:
        raise SharedEvaluationAssemblyError(
            "Fixed-VSL strategies do not accept a DQN reward provider."
        )
    selected_reward_provider = reward_provider
    if _fixed_speed is None and selected_reward_provider is None:
        selected_reward_provider = DQNRewardReporter(strategy_id, simulation_config)

    validation_report = DatasetCompatibilityValidator(
        dataset_config=dataset_config,
        network_config=network_config,
        traffic_group_config=traffic_group_config,
        simulation_config=simulation_config,
        project_dir=root,
    ).validate(prepared_data, reporting_labels)
    if not validation_report.get("can_proceed"):
        errors = validation_report.get("errors", [])
        raise SharedEvaluationAssemblyError(
            "Prepared data failed compatibility validation: "
            + "; ".join(str(error) for error in errors)
        )

    output_path = Path(output_root).expanduser().resolve()
    base_path = Path(session_output_base).expanduser().resolve()
    resolved_flow_override = _validated_flow_override(
        flow_file_override, root, output_path
    )
    if not output_path.is_dir():
        raise SharedEvaluationAssemblyError(
            f"The unique output_root must already exist as a directory: {output_path}"
        )
    if any(output_path.iterdir()):
        raise FileExistsError(
            f"Refusing to use a missing or non-empty run output directory: {output_path}"
        )
    if not base_path.is_dir():
        raise SharedEvaluationAssemblyError(
            f"session_output_base must already exist as a directory: {base_path}"
        )
    if not isinstance(run_id, str) or not run_id.strip():
        raise SharedEvaluationAssemblyError("run_id must be a non-empty explicit identifier.")

    production_schedule = EvaluationSchedule(
        hours=24,
        step_length_seconds=simulation_config["step_length"],
        decision_interval_seconds=simulation_config["decision_interval_seconds"],
    )
    if schedule is None:
        schedule = production_schedule
    elif not isinstance(schedule, EvaluationSchedule):
        raise SharedEvaluationAssemblyError(
            "schedule must be an EvaluationSchedule or None."
        )
    elif schedule != production_schedule and not schedule.is_bounded_integration_test:
        raise SharedEvaluationAssemblyError(
            "Only the default production schedule or the explicit three-interval "
            "bounded integration-test schedule is supported by the assembler."
        )
    if schedule.is_bounded_integration_test and _fixed_speed is None:
        raise SharedEvaluationAssemblyError(
            "The bounded integration-test schedule is restricted to fixed-VSL strategies."
        )

    dataset_source = dataset_config.get("file_path")
    if isinstance(dataset_source, str) and dataset_source.strip():
        source_path = Path(dataset_source).expanduser()
        if not source_path.is_absolute():
            source_path = root / source_path
        if _paths_overlap(output_path, source_path):
            raise SharedEvaluationAssemblyError(
                f"Evaluation output overlaps configured dataset source: {source_path}"
            )
    if selected_spec is not None:
        checkpoint_path = Path(selected_spec["checkpoint_path"]).expanduser()
        if not checkpoint_path.is_absolute():
            checkpoint_path = root / checkpoint_path
        if _paths_overlap(output_path, checkpoint_path.parent):
            raise SharedEvaluationAssemblyError(
                "Evaluation output overlaps the selected checkpoint directory."
            )

    sumocfg_value = network_config.get("sumocfg")
    if not isinstance(sumocfg_value, str) or not sumocfg_value.strip():
        raise SharedEvaluationAssemblyError("network_config.sumocfg must be explicit.")
    sumocfg_path = Path(sumocfg_value).expanduser()
    if not sumocfg_path.is_absolute():
        sumocfg_path = root / sumocfg_path
    executable_value = simulation_config.get("sumo_executable")
    if not isinstance(executable_value, str) or not executable_value.strip():
        raise SharedEvaluationAssemblyError(
            "simulation_config.sumo_executable must be explicit."
        )
    sumo_executable = Path(executable_value).expanduser()
    if not sumo_executable.is_absolute():
        sumo_executable = root / sumo_executable

    try:
        session_factory = session_factory_type(
            sumocfg_path=sumocfg_path,
            sumo_executable=sumo_executable,
            seed=simulation_config["random_seed"],
            output_directory=base_path,
            strategy_id=strategy_id,
            reporting_labels=reporting_labels,
            run_id=run_id,
            start_simulation=simulation_config.get("start_simulation", True),
            quit_on_end=simulation_config.get("quit_on_end", True),
            traci_api=traci_api,
            process_factory=process_factory,
            flow_file_override=resolved_flow_override,
            runtime_context=runtime_context,
        )
        for hour_index in range(schedule.hours):
            session = session_factory(hour_index)
            session_directory = Path(session.output_directory).expanduser().resolve()
            if session_directory.parent != output_path:
                raise SharedEvaluationAssemblyError(
                    "session factory output layout does not match output_root: "
                    f"hour {hour_index} resolves to {session_directory}."
                )
            if session_directory.exists():
                raise FileExistsError(
                    f"Hourly session output already exists: {session_directory}"
                )
    except SharedEvaluationAssemblyError:
        raise
    except (KeyError, OSError, TypeError, ValueError, RuntimeError) as exc:
        raise SharedEvaluationAssemblyError(
            f"Could not validate the configured SUMO session backend: {exc}"
        ) from exc

    dataset_clock = EvaluationDatasetClock()
    simplex_provider = GenevaRampFlowProvider(
        num_simplex_runs=simulation_config.get("num_simplex_runs", 300),
        solver=simplex_solver,
        random_source=simplex_random_source,
    )
    traffic_provider = None
    try:
        traffic_provider = GenevaTrafficCalculationProvider(
            dataset_id=dataset_id,
            traffic_group_calculator=traffic_group_calculator,
            simplex_provider=simplex_provider,
            network_config=network_config,
            simulation_config=simulation_config,
            step_length_seconds=simulation_config["step_length"],
            measurement_interval_seconds=simulation_config["measurement_interval_seconds"],
        )
        observation_provider = SumoObservationProvider()
        vsl_adapter = SumoVSLAdapter()
        calibrator_adapter = GenevaCalibratorAdapter(
            network_config=network_config,
            simulation_config=simulation_config,
            traffic_group_calculator=traffic_group_calculator,
            ramp_flow_provider=traffic_provider,
            dataset_clock=dataset_clock,
            project_root=root,
        )
        routing_adapter = GenevaDynamicRoutingAdapter(
            network_config,
            plan_provider=traffic_provider.plan_provider,
            routing_cleanup_interval_seconds=(
                simulation_config["routing_cleanup_interval_seconds"]
            ),
            project_root=root,
        )
        report_adapter = GenevaHourlyReportAdapter(
            network_config=network_config,
            run_output_directory=output_path,
            observation_provider=observation_provider,
            reference_values_provider=traffic_provider.reference_values_provider,
            step_length_seconds=simulation_config["step_length"],
            measurement_interval_seconds=simulation_config["measurement_interval_seconds"],
            decision_interval_seconds=simulation_config["decision_interval_seconds"],
            seconds_per_minute=simulation_config["seconds_per_minute"],
            seconds_per_hour=simulation_config["seconds_per_hour"],
        )
        event_collector = EvaluationEventCollector(
            output_root=output_path,
            run_id=run_id,
            strategy_id=strategy_id,
            strategy_family="fixed_vsl" if _fixed_speed is not None else strategy_id,
            dataset_id=dataset_id,
            reward_contract_id=(
                None if _fixed_speed is not None
                else getattr(controller, "reward_contract_id", None)
            ),
            reward_provider_source=(
                "not_applicable" if _fixed_speed is not None
                else "caller_supplied" if reward_provider is not None
                else "built_in_contract"
            ),
            schedule=schedule,
            experimental_flow_override=resolved_flow_override,
            runtime_provenance_provider=getattr(session_factory, "runtime_provenance", None),
            runtime_identity=runtime_context,
        )
    except Exception:
        if traffic_provider is not None:
            traffic_provider.close()
        raise

    observation_schedule = OBSERVATION_SCHEDULES.get(strategy_id)
    return SharedEvaluationAssembly(
        strategy_id=strategy_id,
        dataset_id=dataset_id,
        controller=controller,
        prepared_data=prepared_data,
        reporting_labels=reporting_labels,
        output_root=output_path,
        session_factory=session_factory,
        dataset_clock=dataset_clock,
        traffic_group_calculator=traffic_group_calculator,
        ramp_flow_provider=simplex_provider,
        traffic_calculation_provider=traffic_provider,
        observation_provider=observation_provider,
        vsl_adapter=vsl_adapter,
        calibrator_adapter=calibrator_adapter,
        routing_adapter=routing_adapter,
        report_adapter=report_adapter,
        event_collector=event_collector,
        schedule=schedule,
        observation_schedule=observation_schedule,
        reward_provider=selected_reward_provider,
        boundary_event_sink=boundary_event_sink,
        interval_event_sink=interval_event_sink,
        user_hour_complete_sink=hour_complete_sink,
    )


def run_shared_evaluation_assembly(
    assembly: SharedEvaluationAssembly,
    *,
    allow_execution: bool = False,
) -> Any:
    """Execute the assembled engine only after an explicit ``True`` gate.

    ``run_shared_evaluation`` owns and closes the controller after its
    dependency validation, and closes each started session. This wrapper only
    closes the provider-owned traffic/discovery cache and preserves an engine
    exception if provider cleanup also fails.
    """

    if allow_execution is not True:
        raise SharedEvaluationExecutionDisabled(
            "Shared SUMO evaluation is disabled. Pass allow_execution=True only "
            "from a separately authorized execution entry point."
        )
    if not isinstance(assembly, SharedEvaluationAssembly):
        raise TypeError("assembly must be a SharedEvaluationAssembly.")
    if assembly._executed:
        raise RuntimeError("A shared evaluation assembly can be executed only once.")
    assembly._executed = True
    try:
        result = run_shared_evaluation(**assembly.engine_arguments())
    except BaseException as execution_error:
        cleanup_errors = []
        try:
            assembly.event_collector.finalize(error=execution_error)
        except BaseException as cleanup_error:
            cleanup_errors.append(("event output finalization", cleanup_error))
        try:
            assembly.close_non_engine_resources()
        except BaseException as cleanup_error:
            cleanup_errors.append(("traffic-provider cleanup", cleanup_error))
        _attach_cleanup_errors(execution_error, cleanup_errors)
        raise
    cleanup_errors = []
    try:
        assembly.event_collector.finalize(engine_result=result)
    except BaseException as cleanup_error:
        cleanup_errors.append(("event output finalization", cleanup_error))
    try:
        assembly.close_non_engine_resources()
    except BaseException as cleanup_error:
        cleanup_errors.append(("traffic-provider cleanup", cleanup_error))
    if cleanup_errors:
        primary = cleanup_errors[0][1]
        _attach_cleanup_errors(primary, cleanup_errors[1:])
        raise primary
    return result


def _attach_cleanup_errors(primary: BaseException, failures: Sequence[tuple[str, BaseException]]) -> None:
    if not failures:
        return
    diagnostics = "; ".join(f"{name}: {error}" for name, error in failures)
    if hasattr(primary, "add_note"):
        primary.add_note(f"Additional cleanup diagnostics: {diagnostics}")
    else:
        try:
            primary.cleanup_errors = tuple(failures)
        except Exception:
            pass


__all__ = [
    "SharedEvaluationAssembly",
    "SharedEvaluationAssemblyError",
    "SharedEvaluationExecutionDisabled",
    "build_shared_evaluation",
    "run_shared_evaluation_assembly",
]
