"""Mock-only tests for the production shared-evaluation assembler."""

from __future__ import annotations

import json
import importlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import shared_evaluation_assembler as assembler
import shared_sumo_evaluation_engine
import sumo_session_backend
from dqn_evaluation_controllers import OriginalDQNAdapter
from shared_sumo_evaluation_engine import (
    EvaluationResult,
    EvaluationSchedule,
    FixedVSLController,
    RoutingStateLifecycle,
)


PROJECT = Path(__file__).resolve().parent
_DEFAULT_CONTROLLER = object()


class _Calculator:
    def __init__(self, groups, speed_groups):
        self.GROUPS = groups
        self.SPEED_GROUPS = speed_groups

    def calculate(self, _prepared_data, _row):
        return {}


class _Validator:
    can_proceed = True

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def validate(self, _prepared_data, _labels):
        return {"can_proceed": self.can_proceed, "errors": [] if self.can_proceed else ["bad input"]}


class _FakeSession:
    def __init__(self, output_directory):
        self.output_directory = output_directory
        self.start_calls = 0

    def start(self):
        self.start_calls += 1


class _SessionFactory:
    calls = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.calls.append(self)
        self.run_root = Path(kwargs["output_directory"]) / "fake_strategy" / kwargs["run_id"]

    def __call__(self, hour):
        return _FakeSession(self.run_root / f"hour_{hour:02d}")


class _TrafficProvider:
    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.plan_provider = self._plan
        self.reference_values_provider = self._references
        self.discovery_calls = []
        self.close_calls = 0
        self.instances.append(self)

    def _plan(self, *_args):
        return {}

    def _references(self, *_args):
        return {}

    def step_vehicle_discovery(self, *args):
        self.discovery_calls.append(args)

    def close(self):
        self.close_calls += 1


class _ObservationProvider:
    def initial_observation(self, *_args):
        return object()


class _VSLAdapter:
    def apply_to_session(self, *_args):
        pass


class _CalibratorAdapter:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def update(self, *_args):
        pass


class _RoutingAdapter:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs

    def initial_route_setup(self, *_args):
        pass

    def routing_update(self, *_args):
        pass


class _ReportAdapter:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.observation = object()
        self.hour_complete_calls = []

    def step_observation(self, *_args):
        return self.observation

    def hour_complete_sink(self, event):
        self.hour_complete_calls.append(event)

    def interval_report_provider(self, *_args):
        return None


class _RampProvider:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class _Controller(FixedVSLController):
    def __init__(self):
        super().__init__(60)
        self.close_calls = 0

    def close(self):
        self.close_calls += 1


class SharedEvaluationAssemblerTests(unittest.TestCase):
    def setUp(self):
        self.configs = {
            key: json.loads((PROJECT / filename).read_text(encoding="utf-8"))
            for key, filename in (
                ("dataset", "dataset_config.json"),
                ("network", "network_config.json"),
                ("groups", "traffic_group_config.json"),
                ("simulation", "simulation_config.json"),
            )
        }
        self.calculator = _Calculator(
            self.configs["groups"]["traffic_groups"],
            self.configs["groups"]["speed_groups"],
        )
        self.prepared_data = {"synthetic_detector": [(1.0, 2.0, 0.0, 1.0)]}
        self.labels = [f"hour_{i}" for i in range(24)]
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.experimental_flows = self.base / "flows.flows.experimental.xml"
        self.experimental_flows.write_text(
            "<routes><flow id='f' begin='0' end='60' from='a' to='b'/></routes>",
            encoding="utf-8",
        )
        self.output = self.base / "fake_strategy" / "unit-test-run"
        self.output.mkdir(parents=True)
        self.controller = _Controller()
        _SessionFactory.calls.clear()
        _TrafficProvider.instances.clear()

    def _build(
        self, *, strategy="fixed_vsl_60", controller=_DEFAULT_CONTROLLER,
        validator_type=_Validator, **kwargs,
    ):
        with (
            patch.object(assembler, "DatasetCompatibilityValidator", validator_type),
            patch.object(assembler, "GenevaRampFlowProvider", _RampProvider),
            patch.object(assembler, "GenevaTrafficCalculationProvider", _TrafficProvider),
            patch.object(assembler, "SumoObservationProvider", _ObservationProvider),
            patch.object(assembler, "SumoVSLAdapter", _VSLAdapter),
            patch.object(assembler, "GenevaCalibratorAdapter", _CalibratorAdapter),
            patch.object(assembler, "GenevaDynamicRoutingAdapter", _RoutingAdapter),
            patch.object(assembler, "GenevaHourlyReportAdapter", _ReportAdapter),
        ):
            return assembler.build_shared_evaluation(
                prepared_data=self.prepared_data,
                reporting_labels=self.labels,
                dataset_id="a" * 64,
                dataset_config=self.configs["dataset"],
                network_config=self.configs["network"],
                traffic_group_config=self.configs["groups"],
                simulation_config=self.configs["simulation"],
                traffic_group_calculator=self.calculator,
                strategy_id=strategy,
                controller=self.controller if controller is _DEFAULT_CONTROLLER else controller,
                output_root=self.output,
                session_output_base=self.base,
                run_id="unit-test-run",
                project_root=PROJECT,
                session_factory_type=_SessionFactory,
                **kwargs,
            )

    def test_module_import_does_not_construct_sessions_or_run_engine(self):
        with (
            patch.object(sumo_session_backend, "SumoSessionFactory") as factory_type,
            patch.object(shared_sumo_evaluation_engine, "run_shared_evaluation") as engine,
        ):
            importlib.reload(assembler)
        factory_type.assert_not_called()
        engine.assert_not_called()
        importlib.reload(assembler)

    def test_build_is_dry_and_wires_production_callbacks(self):
        assembly = self._build()
        self.assertEqual(assembly.strategy_id, "fixed_vsl_60")
        self.assertEqual(assembly.output_root, self.output.resolve())
        self.assertEqual(assembly.schedule.hours, 24)
        self.assertIs(assembly.engine_arguments()["routing_state_lifecycle"], RoutingStateLifecycle.PERSIST_PERMANENT)
        self.assertEqual(_SessionFactory.calls[0].kwargs["run_id"], "unit-test-run")
        self.assertEqual(_TrafficProvider.instances[0].close_calls, 0)
        self.assertIsNone(_SessionFactory.calls[0].kwargs["flow_file_override"])
        self.assertIsNone(assembly.event_collector.experimental_flow_override)
        self.assertEqual(list(self.output.iterdir()), [])
        # No session is started while the assembly is built; only inert session descriptors are made.
        session = _SessionFactory.calls[0](0)
        self.assertEqual(session.start_calls, 0)
        self.assertFalse(Path(session.output_directory).exists())

    def test_only_explicit_three_interval_fixed_vsl_schedule_is_accepted(self):
        bounded = EvaluationSchedule.three_interval_integration_test()
        assembly = self._build(
            strategy="fixed_vsl_100",
            controller=FixedVSLController(100),
            schedule=bounded,
        )
        self.assertIs(assembly.schedule, bounded)
        self.assertEqual(assembly.engine_arguments()["schedule"].demand_interval_count, 3)
        self.assertEqual(assembly.engine_arguments()["schedule"].total_steps, 720)
        self.assertEqual(_SessionFactory.calls[-1](0).output_directory,
                         self.base / "fake_strategy" / "unit-test-run" / "hour_00")
        self.assertEqual(_TrafficProvider.instances[-1].close_calls, 0)

        with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError,
                                    "explicit three-interval"):
            self._build(
                strategy="fixed_vsl_100",
                controller=FixedVSLController(100),
                schedule=EvaluationSchedule(hours=1),
            )

    def test_explicit_flow_override_reaches_session_factory_and_marks_run(self):
        assembly = self._build(flow_file_override=self.experimental_flows)
        self.assertEqual(
            _SessionFactory.calls[-1].kwargs["flow_file_override"],
            self.experimental_flows.resolve(),
        )
        self.assertEqual(
            assembly.event_collector.experimental_flow_override,
            str(self.experimental_flows.resolve()),
        )

    def test_relative_flow_override_resolves_from_project_root(self):
        assembly = self._build(
            flow_file_override=os.path.relpath(self.experimental_flows, PROJECT)
        )
        self.assertEqual(
            _SessionFactory.calls[-1].kwargs["flow_file_override"],
            self.experimental_flows.resolve(),
        )
        self.assertEqual(
            assembly.event_collector.experimental_flow_override,
            str(self.experimental_flows.resolve()),
        )

    def test_experimental_flow_override_overlapping_output_is_rejected(self):
        overlapping = self.output / "experimental.xml"
        overlapping.write_text(
            "<routes><flow id='f' begin='0' end='60' from='a' to='b'/></routes>",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError, "overlaps experimental flow"):
            self._build(flow_file_override=overlapping)

    def test_cali_vehicle_discovery_and_reporting_share_the_assembly_wrapper(self):
        assembly = self._build()
        event = (object(), 0, 0, 0, 1, 1.0)
        observation = assembly._step_observation(*event)
        self.assertIs(observation, assembly.report_adapter.observation)
        self.assertEqual(len(assembly.traffic_calculation_provider.discovery_calls), 1)
        self.assertEqual(assembly.traffic_calculation_provider.discovery_calls[0], event)
        self.assertIs(
            assembly.routing_adapter.kwargs["plan_provider"],
            assembly.traffic_calculation_provider.plan_provider,
        )

    def test_invalid_strategy_and_missing_controller_are_rejected(self):
        with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError, "Unsupported evaluation strategy"):
            self._build(strategy="unknown")
        with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError, "controller is required"):
            self._build(controller=None)

    def test_wrong_dqn_family_and_fixed_controller_mismatch_are_rejected(self):
        with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError, "requires OriginalDQNAdapter"):
            self._build(strategy="original", controller=self.controller)
        with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError, "requires fixed VSL 80"):
            self._build(strategy="fixed_vsl_80", controller=self.controller)

    def test_validation_failure_and_output_collision_are_rejected(self):
        class RejectingValidator(_Validator):
            can_proceed = False

        with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError, "failed compatibility validation"):
            self._build(validator_type=RejectingValidator)
        (self.output / "existing.txt").write_text("protected", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self._build()

    def test_missing_output_root_is_rejected_without_creating_it(self):
        previous_output = self.output
        self.output = self.base / "not-created"
        try:
            with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError, "must already exist"):
                self._build()
            self.assertFalse(self.output.exists())
        finally:
            self.output = previous_output

    def test_dqn_assembly_requires_explicit_existing_checkpoint_and_spec(self):
        policy = lambda _state: [0.0, 1.0, 0.0, 0.0]
        dqn = OriginalDQNAdapter(policy)
        with self.assertRaisesRegex(assembler.SharedEvaluationAssemblyError, "explicit controller_spec"):
            self._build(strategy="original", controller=dqn)

    def test_dqn_assembly_accepts_explicit_spec_without_loading_weights(self):
        policy = lambda _state: [0.0, 1.0, 0.0, 0.0]
        dqn = OriginalDQNAdapter(policy)
        checkpoint_directory = self.base / "inputs"
        checkpoint_directory.mkdir()
        checkpoint = checkpoint_directory / "selected-model.pth"
        checkpoint.write_bytes(b"mock checkpoint placeholder")
        checkpoint_spec = {
            "family_id": "original",
            "algorithm_id": "DQN",
            "architecture": {"input_size": 2, "hidden_layers": [32, 32], "output_size": 4},
            "state_features": [
                {"name": "vehicle_count", "divisor": 10.0, "upper_clip": 1.0},
                {"name": "mean_speed_kmh", "divisor": 120.0, "upper_clip": 1.0},
            ],
            "actions_kmh": [60, 80, 100, 120],
            "reward_contract_id": "reward_v2",
            "decision_interval_seconds": 60,
            "checkpoint_path": str(checkpoint),
            "checkpoint_sha256": "b" * 64,
        }
        assembly = self._build(
            strategy="original", controller=dqn, controller_spec=checkpoint_spec
        )
        self.assertIs(assembly.controller, dqn)
        self.assertEqual(assembly.observation_schedule.decision_interval_seconds, 60)

    def test_default_execution_is_denied_and_explicit_execution_only_delegates(self):
        assembly = self._build()
        with patch.object(assembler, "run_shared_evaluation") as engine:
            engine.return_value = EvaluationResult(0, 0, 0, 0)
            with self.assertRaises(assembler.SharedEvaluationExecutionDisabled):
                assembler.run_shared_evaluation_assembly(assembly)
            engine.assert_not_called()
            result = assembler.run_shared_evaluation_assembly(assembly, allow_execution=True)
            self.assertIs(engine.return_value, result)
            engine.assert_called_once_with(**assembly.engine_arguments())
        self.assertEqual(self.controller.close_calls, 0)
        self.assertEqual(assembly.traffic_calculation_provider.close_calls, 1)

    def test_engine_failure_keeps_controller_ownership_with_engine_and_closes_provider(self):
        assembly = self._build()
        failure = RuntimeError("mock engine failure")
        with patch.object(assembler, "run_shared_evaluation", side_effect=failure):
            with self.assertRaisesRegex(RuntimeError, "mock engine failure"):
                assembler.run_shared_evaluation_assembly(assembly, allow_execution=True)
        self.assertEqual(self.controller.close_calls, 0)
        self.assertEqual(assembly.traffic_calculation_provider.close_calls, 1)


if __name__ == "__main__":
    unittest.main()
