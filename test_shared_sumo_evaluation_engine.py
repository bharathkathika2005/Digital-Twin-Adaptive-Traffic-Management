"""Mock-only tests for shared observation, routing, and report contracts."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from dqn_evaluation_controllers import EvaluationTransitionContext, TrafficObservation
from evaluation_dataset_clock import EvaluationDatasetClock
from evaluation_event_sinks import EvaluationEventCollector
from shared_sumo_evaluation_engine import (
    ADAPTIVE_CONGESTION_DQN_OBSERVATION_SCHEDULE,
    IMPROVED_DQN_OBSERVATION_SCHEDULE,
    ORIGINAL_DQN_OBSERVATION_SCHEDULE,
    STABILITY_AWARE_DQN_OBSERVATION_SCHEDULE,
    CalibratorInterval,
    EvaluationSchedule,
    FixedVSLController,
    IntervalReportMeasurements,
    ObservationAccumulatorLifecycle,
    ObservationKind,
    ObservationSchedule,
    RoutingBoundaryContext,
    RoutingState,
    RoutingStateLifecycle,
    run_shared_evaluation,
)


def _prepared_data(rows: int = 1441):
    return {"Detector_A": [(10.0, 80.0, 1.0, 60.0)] * rows}


def _labels(count: int = 24):
    return [f"Hour {index + 1}" for index in range(count)]


def _sample(vehicle_count=2.0, speed=70.0, occupancy=0.125, halting=1.0, max_halting=3.0):
    return TrafficObservation(vehicle_count, speed, occupancy, halting, max_halting)


class FakeSession:
    def __init__(self, hour_index, events=None):
        self.hour_index = hour_index
        self.events = events if events is not None else []
        self.steps = 0
        self.started = False
        self.closed = False
        self.close_calls = 0

    def start(self):
        self.started = True
        self.events.append(("start", self.hour_index))

    def simulation_step(self):
        self.steps += 1
        if self.steps == 1:
            self.events.append(("step", self.hour_index, self.steps))

    def close(self):
        self.close_calls += 1
        self.closed = True
        self.events.append(("close", self.hour_index))


class FakeController:
    family_id = "fake_dqn"

    def __init__(self, events=None):
        self.events = events if events is not None else []
        self.state_calls = 0
        self.action_calls = 0
        self.closed = False
        self.close_calls = 0
        self.close_error = None

    def build_state(self, observation):
        self.state_calls += 1
        self.events.append(("build_state", self.state_calls))
        return (observation.vehicle_count, observation.mean_speed_kmh)

    def select_action(self, state):
        self.action_calls += 1
        action = (self.action_calls - 1) % 4
        self.events.append(("select_action", self.action_calls, action))
        return action

    def close(self):
        self.close_calls += 1
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


class SharedSUMOEngineTests(unittest.TestCase):
    def _dependencies(
        self,
        hours=1,
        controller=None,
        events=None,
        observation_schedule=ORIGINAL_DQN_OBSERVATION_SCHEDULE,
        sample_factory=None,
        include_step_provider=True,
    ):
        events = events if events is not None else []
        sessions = []
        calibrations = []
        step_samples = []
        applied = []

        def session_factory(hour_index):
            session = FakeSession(hour_index, events)
            sessions.append(session)
            return session

        def calibrator_provider(session, prepared, row, global_time, interval):
            events.append(("calibrator", session.hour_index, row, interval.begin_seconds))
            calibrations.append((session.hour_index, row, global_time, interval))

        def step_observation_provider(
            session, hour_index, minute_index, row, step_index, simulation_time
        ):
            events.append(("sample", hour_index, minute_index, step_index))
            sample = (
                sample_factory(hour_index, minute_index, step_index, simulation_time)
                if sample_factory is not None
                else _sample(vehicle_count=float(hour_index + 2))
            )
            step_samples.append((hour_index, minute_index, row, step_index, simulation_time, sample))
            return sample

        def initial_observation_provider(session, hour_index, row, global_time):
            events.append(("initial_observation", hour_index, row, global_time))
            return _sample(vehicle_count=9.0, speed=90.0)

        def apply_vsl(session, speed):
            events.append(("apply", session.hour_index, speed))
            applied.append((session.hour_index, speed))

        args = dict(
            controller=controller or FakeController(events),
            prepared_data=_prepared_data(),
            reporting_labels=_labels(),
            session_factory=session_factory,
            dataset_clock=EvaluationDatasetClock(),
            calibrator_update_provider=calibrator_provider,
            apply_vsl=apply_vsl,
            initial_observation_provider=initial_observation_provider,
            step_observation_provider=(step_observation_provider if include_step_provider else None),
            observation_schedule=observation_schedule,
            schedule=EvaluationSchedule(hours=hours),
        )
        return args, sessions, calibrations, step_samples, applied, events

    def test_engine_import_has_no_sumo_import_or_start_side_effect(self):
        self.assertNotIn("traci", sys.modules)
        import shared_sumo_evaluation_engine  # noqa: F401
        self.assertNotIn("traci", sys.modules)

    def test_all_family_observation_lifecycles_are_explicit(self):
        self.assertEqual(
            ORIGINAL_DQN_OBSERVATION_SCHEDULE.hourly_accumulator_lifecycle,
            ObservationAccumulatorLifecycle.RESET_AT_HOUR,
        )
        for family_schedule in (
            IMPROVED_DQN_OBSERVATION_SCHEDULE,
            STABILITY_AWARE_DQN_OBSERVATION_SCHEDULE,
            ADAPTIVE_CONGESTION_DQN_OBSERVATION_SCHEDULE,
        ):
            self.assertEqual(family_schedule.decision_interval_seconds, 60)
            self.assertEqual(
                family_schedule.hourly_accumulator_lifecycle,
                ObservationAccumulatorLifecycle.CARRY_REMAINDER,
            )

    def test_explicit_three_interval_schedule_uses_rows_zero_to_two_and_no_terminal_decision(self):
        production = EvaluationSchedule()
        self.assertEqual(production.hours, 24)
        self.assertEqual(production.demand_interval_count, 1440)
        self.assertEqual(production.total_steps, 345600)

        bounded = EvaluationSchedule.three_interval_integration_test()
        self.assertTrue(bounded.is_bounded_integration_test)
        self.assertEqual(bounded.hours, 1)
        self.assertEqual(bounded.intervals_per_hour, 3)
        self.assertEqual(bounded.demand_interval_count, 3)
        self.assertEqual(bounded.total_steps, 720)
        self.assertEqual(bounded.duration_seconds, 180)

        controller = FixedVSLController(100)
        args, sessions, calibrations, _samples, applied, _events = self._dependencies(
            hours=1, controller=controller
        )
        boundaries = []
        intervals = []
        hourly = []
        args.update(
            schedule=bounded,
            boundary_event_sink=boundaries.append,
            interval_event_sink=intervals.append,
            hour_complete_sink=hourly.append,
        )
        result = run_shared_evaluation(**args)

        self.assertEqual(result.hourly_sessions, 1)
        self.assertEqual(result.demand_intervals, 3)
        self.assertEqual(result.simulation_steps, 720)
        self.assertEqual(result.final_global_time_seconds, 180)
        self.assertEqual([item[1] for item in calibrations], [0, 1])
        self.assertEqual([item[2] for item in calibrations], [60, 120])
        self.assertEqual(
            [item[3] for item in calibrations],
            [CalibratorInterval(60, 120), CalibratorInterval(120, 180)],
        )
        first_step = next(i for i, event in enumerate(_events)
                          if event[:3] == ("step", 0, 1))
        first_calibration = next(i for i, event in enumerate(_events)
                                 if event[0] == "calibrator")
        self.assertLess(first_step, first_calibration)
        self.assertEqual([event.demand_row_index for event in boundaries], [0, 1, 2])
        self.assertEqual([event.global_time_seconds for event in boundaries], [0, 60, 120])
        self.assertEqual([event.demand_row_index for event in intervals], [0, 1, 2])
        self.assertEqual([event.global_end_time_seconds for event in intervals], [60, 120, 180])
        self.assertEqual([session.steps for session in sessions], [720])
        self.assertEqual([session.close_calls for session in sessions], [1])
        self.assertTrue(sessions[0].closed)
        self.assertEqual(applied, [(0, 100)])
        self.assertEqual(hourly, [])
        self.assertNotIn(180, [event.global_time_seconds for event in boundaries])

    def test_failed_run_summary_reports_actual_successful_simulation_steps(self):
        schedule = EvaluationSchedule.three_interval_integration_test()
        for successful_steps in (0, 13):
            with self.subTest(successful_steps=successful_steps), tempfile.TemporaryDirectory() as temp:
                root = Path(temp) / "run"
                root.mkdir()
                events = []
                sessions = []
                failure = RuntimeError("injected SUMO step failure")

                class FailingStepSession(FakeSession):
                    def simulation_step(self):
                        if self.steps >= successful_steps:
                            raise failure
                        self.steps += 1

                args, *_ = self._dependencies(
                    hours=1, controller=FixedVSLController(100), events=events
                )

                def session_factory(hour_index):
                    session = FailingStepSession(hour_index, events)
                    sessions.append(session)
                    return session

                collector = EvaluationEventCollector(
                    output_root=root,
                    run_id=f"failed-{successful_steps}",
                    strategy_id="fixed_vsl_100",
                    strategy_family="fixed_vsl",
                    dataset_id="d" * 64,
                    reward_contract_id=None,
                    schedule=schedule,
                )
                args.update(
                    schedule=schedule,
                    session_factory=session_factory,
                    boundary_event_sink=collector.on_boundary,
                    interval_event_sink=collector.on_interval,
                )

                with self.assertRaises(RuntimeError) as raised:
                    run_shared_evaluation(**args)
                self.assertIs(raised.exception, failure)
                summary = collector.finalize(error=raised.exception)
                self.assertEqual(summary["status"], "failed")
                self.assertEqual(summary["completed_simulation_steps"], successful_steps)
                self.assertEqual(summary["completed_interval_count"], 0)
                self.assertEqual(len(sessions), 1)
                self.assertEqual(sessions[0].steps, successful_steps)
                self.assertEqual(sessions[0].close_calls, 1)

    def test_bounded_schedule_is_fixed_vsl_only_and_cleans_up_failed_start(self):
        args, _sessions, *_ = self._dependencies(hours=1)
        args["schedule"] = EvaluationSchedule.three_interval_integration_test()
        with self.assertRaisesRegex(ValueError, "only for fixed-VSL"):
            run_shared_evaluation(**args)

        controller = FixedVSLController(100)
        args, _sessions, *_ = self._dependencies(hours=1, controller=controller)
        created = []

        class FailingSession(FakeSession):
            def start(self):
                self.events.append(("start-failed", self.hour_index))
                raise RuntimeError("bounded startup failure")

        def session_factory(hour_index):
            session = FailingSession(hour_index)
            created.append(session)
            return session

        args["session_factory"] = session_factory
        args["schedule"] = EvaluationSchedule.three_interval_integration_test()
        with self.assertRaisesRegex(RuntimeError, "bounded startup failure"):
            run_shared_evaluation(**args)
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].close_calls, 1)
        self.assertEqual(created[0].steps, 0)
        self.assertTrue(created[0].closed)

    def test_full_day_runs_exact_sessions_steps_rows_and_reports(self):
        controller = FakeController()
        args, sessions, calibrations, samples, applied, _ = self._dependencies(
            hours=24, controller=controller
        )
        boundaries = []
        intervals = []
        hourly = []
        args.update(
            boundary_event_sink=boundaries.append,
            interval_event_sink=intervals.append,
            hour_complete_sink=hourly.append,
        )

        result = run_shared_evaluation(**args)

        self.assertEqual(result.hourly_sessions, 24)
        self.assertEqual(result.simulation_steps, 345600)
        self.assertEqual(result.demand_intervals, 1440)
        self.assertEqual(result.final_global_time_seconds, 86400)
        self.assertEqual([session.steps for session in sessions], [14400] * 24)
        self.assertTrue(all(session.closed for session in sessions))
        expected_calibrator_rows = list(range(1439))
        self.assertEqual([entry[1] for entry in calibrations], expected_calibrator_rows)
        self.assertEqual(len(calibrations), 1439)
        self.assertEqual(len(boundaries), 1440)
        self.assertEqual(len(intervals), 1440)
        self.assertEqual(len(hourly), 24)
        self.assertTrue(all(len(event.intervals) == 60 for event in hourly))
        self.assertEqual([event.demand_row_index for event in intervals], list(range(1440)))
        self.assertEqual([event.reporting_label for event in hourly], _labels())
        self.assertEqual(controller.state_calls, 24 * 60)
        self.assertEqual(len(applied), 24 * 60)
        self.assertEqual(len(samples), 345600)
        self.assertEqual(controller.action_calls, 24 * 60)
        self.assertEqual(boundaries[0].action_index, 0)
        self.assertEqual(boundaries[0].observation_kind, ObservationKind.INITIAL_INSTANTANEOUS)
        self.assertEqual(boundaries[1].action_index, 1)
        self.assertEqual(intervals[-1].global_end_time_seconds, 86400)
        self.assertEqual(controller.close_calls, 1)

    def test_calibrator_rows_resume_cleanly_at_hourly_session_boundaries(self):
        args, sessions, calibrations, *_rest, events = self._dependencies(
            hours=2, controller=FixedVSLController(80)
        )
        result = run_shared_evaluation(**args)

        self.assertEqual(result.hourly_sessions, 2)
        self.assertEqual([session.steps for session in sessions], [14400, 14400])
        self.assertEqual(len(calibrations), 119)
        first_hour = [item for item in calibrations if item[0] == 0]
        second_hour = [item for item in calibrations if item[0] == 1]
        self.assertEqual([item[1] for item in first_hour], list(range(59)))
        self.assertEqual([item[2] for item in first_hour], list(range(60, 3600, 60)))
        self.assertEqual([item[1] for item in second_hour], list(range(59, 119)))
        self.assertEqual([item[2] for item in second_hour], list(range(3600, 7200, 60)))
        self.assertEqual(len({item[2] for item in calibrations}), 119)

        # Only hour zero retains XML for [0, 60). The later session receives
        # the preceding global detector row at local zero to avoid a gap.
        self.assertLess(events.index(("step", 0, 1)),
                        events.index(("calibrator", 0, 0, 60.0)))
        self.assertLess(events.index(("calibrator", 1, 59, 0.0)),
                        events.index(("step", 1, 1)))

    def test_initial_dqn_action_uses_instantaneous_observation_before_first_step(self):
        events = []
        controller = FakeController(events)
        args, _, _, _, _, _ = self._dependencies(
            hours=1, controller=controller, events=events
        )
        boundaries = []
        interval_events = []
        args["boundary_event_sink"] = boundaries.append
        args["interval_event_sink"] = interval_events.append

        run_shared_evaluation(**args)

        first_step = next(i for i, item in enumerate(events) if item[0] == "step")
        initial_observation = next(i for i, item in enumerate(events) if item[0] == "initial_observation")
        first_build = next(i for i, item in enumerate(events) if item[0] == "build_state")
        first_action = next(i for i, item in enumerate(events) if item[0] == "select_action")
        first_apply = next(i for i, item in enumerate(events) if item[0] == "apply")
        self.assertLess(initial_observation, first_build)
        self.assertLess(first_build, first_action)
        self.assertLess(first_action, first_apply)
        self.assertLess(first_apply, first_step)
        self.assertEqual(boundaries[0].global_time_seconds, 0)
        self.assertEqual(boundaries[0].observation_kind, ObservationKind.INITIAL_INSTANTANEOUS)
        self.assertEqual(boundaries[0].observation.vehicle_count, 9.0)
        self.assertEqual(boundaries[0].action_index, 0)
        self.assertEqual(boundaries[1].global_time_seconds, 60)
        self.assertEqual(boundaries[1].demand_row_index, 1)
        self.assertEqual(boundaries[1].observation.vehicle_count, 2.0)
        self.assertEqual(boundaries[1].observation_kind, ObservationKind.COMPLETED_INTERVAL)
        self.assertEqual(boundaries[1].action_index, 1)
        self.assertEqual(boundaries[1].reward_transition.previous_demand_row_index, 0)

        self.assertEqual(interval_events[0].completed_observation.vehicle_count, 2.0)

    def test_decisions_continue_on_each_60_second_boundary_after_initial_interval(self):
        args, _, _, _, _, _ = self._dependencies(hours=1)
        boundaries = []
        args["boundary_event_sink"] = boundaries.append

        run_shared_evaluation(**args)

        self.assertEqual(
            [event.global_time_seconds for event in boundaries if event.action_index is not None],
            list(range(0, 3600, 60)),
        )
        self.assertEqual(boundaries[59].global_time_seconds, 3540)
        self.assertEqual(boundaries[59].action_index, 3)

    def test_carry_and_reset_hourly_accumulator_lifecycles(self):
        def sample_by_hour(hour, minute, step, sim_time):
            del minute, step, sim_time
            return _sample(vehicle_count=1.0 if hour == 0 else 3.0)

        observed = {}
        for policy, schedule in (
            ("carry", IMPROVED_DQN_OBSERVATION_SCHEDULE),
            ("reset", ORIGINAL_DQN_OBSERVATION_SCHEDULE),
        ):
            args, *_ = self._dependencies(
                hours=2,
                observation_schedule=schedule,
                sample_factory=sample_by_hour,
            )
            boundaries = []
            args["boundary_event_sink"] = boundaries.append
            run_shared_evaluation(**args)
            observed[policy] = boundaries[61].observation.vehicle_count
            # Transition context is hourly: the minute-zero action at hour 1
            # is scored only when its own following interval completes.
            self.assertIsNone(boundaries[60].reward_transition)
            self.assertEqual(boundaries[61].reward_transition.previous_demand_row_index, 60)

        self.assertEqual(observed["carry"], 2.0)
        self.assertEqual(observed["reset"], 3.0)

    def test_fixed_vsl_is_applied_at_each_session_start_without_fake_observations(self):
        events = []
        class TrackingFixedVSLController(FixedVSLController):
            def __init__(self, speed):
                super().__init__(speed)
                self.close_calls = 0

            def close(self):
                self.close_calls += 1

        controller = TrackingFixedVSLController(80)
        args, sessions, _, _, applied, _ = self._dependencies(
            hours=2, controller=controller, events=events, include_step_provider=False,
            observation_schedule=None,
        )
        boundaries = []
        intervals = []
        args.update(boundary_event_sink=boundaries.append, interval_event_sink=intervals.append)

        run_shared_evaluation(**args)

        self.assertEqual(applied, [(0, 80), (1, 80)])
        self.assertEqual([session.steps for session in sessions], [14400, 14400])
        self.assertIsNone(boundaries[0].observation)
        self.assertEqual(boundaries[0].applied_vsl_kmh, 80)
        self.assertTrue(all(event.completed_observation is None for event in intervals))
        for hour_index in range(2):
            apply_position = events.index(("apply", hour_index, 80))
            step_position = events.index(("step", hour_index, 1))
            self.assertLess(apply_position, step_position)
        self.assertEqual(controller.close_calls, 1)

    def test_interval_and_hour_events_keep_report_measurements_separate(self):
        args, *_ = self._dependencies(hours=1)
        interval_events = []
        hourly_events = []

        def report_provider(session, prepared, event):
            del session, prepared
            return IntervalReportMeasurements(
                reference_flow_values={"f_E_in_ref": float(event.demand_row_index)},
                live_flow_measurements={"f_E_in": 12.0},
                tts_contribution=0.25,
                tts_cumulative=0.25 * (event.minute_index + 1),
            )

        args.update(
            interval_report_provider=report_provider,
            interval_event_sink=interval_events.append,
            hour_complete_sink=hourly_events.append,
        )
        run_shared_evaluation(**args)

        self.assertEqual(len(interval_events), 60)
        self.assertEqual(len(hourly_events), 1)
        self.assertEqual(len(hourly_events[0].intervals), 60)
        self.assertEqual(interval_events[0].reference_flow_values["f_E_in_ref"], 0.0)
        self.assertEqual(interval_events[0].live_flow_measurements["f_E_in"], 12.0)
        self.assertEqual(interval_events[-1].tts_cumulative, 15.0)
        self.assertEqual(interval_events[0].completed_observation.occupancy_raw, 0.125)
        self.assertEqual(interval_events[0].applied_vsl_kmh, 60)
        self.assertEqual(interval_events[0].action_index, 0)

    def test_routing_callback_order_and_persistent_state_lifecycle(self):
        events = []
        args, _, _, _, _, _ = self._dependencies(hours=2, events=events)
        route_contexts = []
        initial_contexts = []

        def initial_route_setup(session, prepared, route_context, state):
            del prepared
            initial_contexts.append((route_context, state.temporary, state.permanent))
            events.append(("route_setup", route_context.hour_index, route_context.minute_index))
            return RoutingState(
                temporary=("initialized", route_context.hour_index),
                permanent=(state.permanent or "retained-route-state"),
            )

        def route_provider(session, prepared, route_context, state):
            del prepared
            self.assertIsInstance(route_context, RoutingBoundaryContext)
            route_contexts.append((route_context, state.temporary, state.permanent))
            events.append(("route", route_context.hour_index, route_context.minute_index))
            return RoutingState(
                temporary=(route_context.hour_index, route_context.minute_index),
                permanent=(state.permanent or "retained-route-state"),
            )

        args.update(
            initial_route_setup_provider=initial_route_setup,
            routing_update_provider=route_provider,
            routing_state_lifecycle=RoutingStateLifecycle.PERSIST_PERMANENT,
        )
        run_shared_evaluation(**args)

        self.assertEqual(len(initial_contexts), 2)
        self.assertEqual(len(route_contexts), 118)
        self.assertEqual(initial_contexts[0][0].demand_row_index, 0)
        self.assertEqual(initial_contexts[0][0].global_time_seconds, 0)
        self.assertEqual(initial_contexts[0][0].session_time_seconds, 0)
        self.assertEqual(initial_contexts[1][0].hour_index, 1)
        self.assertIsNone(initial_contexts[1][1])
        self.assertEqual(initial_contexts[1][2], "retained-route-state")
        # Dynamic routing starts at minute 1, never session minute zero.
        self.assertEqual(route_contexts[0][0].minute_index, 1)
        self.assertEqual(route_contexts[0][0].demand_row_index, 1)
        self.assertEqual(route_contexts[59][0].minute_index, 1)
        self.assertEqual(route_contexts[59][0].hour_index, 1)
        self.assertEqual(route_contexts[59][1], ("initialized", 1))
        self.assertEqual(route_contexts[59][2], "retained-route-state")
        # Setup follows calibration and precedes initial action/first step.
        setup0 = events.index(("route_setup", 0, 0))
        initial0 = events.index(("initial_observation", 0, 0, 0))
        first_step = events.index(("step", 0, 1))
        self.assertLess(setup0, initial0)
        self.assertLess(initial0, first_step)
        # The first calibrator update follows completion of the XML-backed
        # [0, 60) interval. It uses the first prepared-data row (index 0) for
        # [60, 120), then precedes the minute-one route update.
        names = [item[0] for item in events]
        calibration_position = events.index(("calibrator", 0, 0, 60.0))
        apply_position = next(
            index for index in range(calibration_position + 1, len(events))
            if events[index][0] == "apply"
        )
        route_position = events.index(("route", 0, 1))
        self.assertLess(calibration_position, apply_position)
        self.assertLess(apply_position, route_position)
        self.assertIn("step", names)

    def test_routing_state_can_be_reset_completely_at_hour_boundary(self):
        args, *_ = self._dependencies(hours=2)
        states = []

        def initial_setup(session, prepared, route_context, state):
            del session, prepared
            states.append((route_context.hour_index, "setup", state.permanent))
            return RoutingState(temporary="temp", permanent="state")

        def route_provider(session, prepared, route_context, state):
            del session, prepared
            states.append((route_context.hour_index, route_context.minute_index, state.permanent))
            return RoutingState(temporary=route_context.minute_index, permanent="state")

        args.update(
            initial_route_setup_provider=initial_setup,
            routing_update_provider=route_provider,
            routing_state_lifecycle=RoutingStateLifecycle.RESET_ALL,
        )
        run_shared_evaluation(**args)
        self.assertEqual(states[0], (0, "setup", None))
        self.assertEqual(states[60], (1, "setup", None))
        self.assertEqual(states[61], (1, 1, "state"))

    def test_initial_action_has_no_reward_until_its_interval_completes(self):
        args, *_ = self._dependencies(hours=1)
        boundaries = []
        rewards = []

        def reward_provider(transition):
            rewards.append(transition)
            return 0.5

        args.update(boundary_event_sink=boundaries.append, reward_provider=reward_provider)
        run_shared_evaluation(**args)

        self.assertIsNone(boundaries[0].reward)
        self.assertIsNone(boundaries[0].reward_transition)
        self.assertEqual(boundaries[0].observation_kind, ObservationKind.INITIAL_INSTANTANEOUS)
        self.assertEqual(boundaries[1].action_index, 1)
        self.assertEqual(boundaries[1].reward_transition.previous_action_index, 0)
        self.assertEqual(boundaries[1].reward_transition.previous_applied_vsl_kmh, 60.0)
        self.assertEqual(boundaries[1].reward_transition.previous_demand_row_index, 0)
        self.assertEqual(boundaries[1].reward, 0.5)
        self.assertEqual(rewards[0].previous_rewarded_vsl_kmh, None)
        self.assertEqual(rewards[1].previous_rewarded_vsl_kmh, 60.0)
        self.assertEqual(len(rewards), 59)

    def test_context_resets_at_hour_boundary_and_reward_does_not_cross_it(self):
        args, *_ = self._dependencies(hours=2)
        boundaries = []
        args.update(boundary_event_sink=boundaries.append, reward_provider=lambda transition: 1.0)
        run_shared_evaluation(**args)

        self.assertIsNone(boundaries[60].reward_transition)
        self.assertEqual(boundaries[61].reward_transition.previous_demand_row_index, 60)
        self.assertEqual(boundaries[62].reward_transition.previous_demand_row_index, 61)

    def test_final_boundary_has_no_extra_demand_or_simulation_step(self):
        args, sessions, calibrations, _, _, _ = self._dependencies(hours=24)
        result = run_shared_evaluation(**args)

        self.assertEqual(result.final_global_time_seconds, 86400)
        self.assertEqual(len(calibrations), 1439)
        self.assertEqual(calibrations[0][1:3], (0, 60))
        self.assertEqual(calibrations[58][1:3], (58, 3540))
        self.assertEqual(calibrations[59][1:3], (59, 3600))
        self.assertEqual(calibrations[-1][1:3], (1438, 86340))
        self.assertEqual(len({entry[1] for entry in calibrations}), len(calibrations))
        # Each session's first [0, 60) interval is XML-defined. At the next
        # session, the first callback resumes at that hour's first data row.
        self.assertEqual(result.simulation_steps, 24 * 14400)
        self.assertEqual([session.steps for session in sessions], [14400] * 24)
        self.assertEqual(args["controller"].action_calls, 24 * 60)

    def test_calibrator_interval_rejects_shifted_or_overlapping_ranges(self):
        with self.assertRaises(ValueError):
            CalibratorInterval(30, 90)
        with self.assertRaises(ValueError):
            CalibratorInterval(60, 121)
        with self.assertRaises(ValueError):
            CalibratorInterval(3540, 3601)
        self.assertEqual(CalibratorInterval.for_minute(59), CalibratorInterval(3540, 3600))
        with self.assertRaises(ValueError):
            CalibratorInterval.for_minute(60)

    def test_dqn_requires_explicit_observation_schedule_and_per_step_provider(self):
        args, *_ = self._dependencies(hours=1)
        args["observation_schedule"] = None
        with self.assertRaisesRegex(ValueError, "explicit ObservationSchedule"):
            run_shared_evaluation(**args)
        args["observation_schedule"] = ORIGINAL_DQN_OBSERVATION_SCHEDULE
        args["step_observation_provider"] = None
        with self.assertRaisesRegex(ValueError, "per-step observation provider"):
            run_shared_evaluation(**args)

    def test_dqn_requires_initial_instantaneous_observation_provider(self):
        args, *_ = self._dependencies(hours=1)
        args["initial_observation_provider"] = None
        with self.assertRaisesRegex(ValueError, "initial instantaneous observation"):
            run_shared_evaluation(**args)
        self.assertEqual(args["controller"].close_calls, 0)

    def test_validation_failure_does_not_transfer_controller_ownership(self):
        args, *_ = self._dependencies(hours=1)
        args["reporting_labels"] = []
        controller = args["controller"]
        with self.assertRaisesRegex(ValueError, "reporting labels"):
            run_shared_evaluation(**args)
        self.assertEqual(controller.close_calls, 0)

    def test_sessions_close_if_calibrator_operation_raises(self):
        args, sessions, *_ = self._dependencies(hours=1)

        def fail(*_args):
            raise RuntimeError("injected calibrator failure")

        args["calibrator_update_provider"] = fail
        controller = args["controller"]
        with self.assertRaisesRegex(RuntimeError, "injected calibrator failure"):
            run_shared_evaluation(**args)
        self.assertEqual(len(sessions), 1)
        self.assertTrue(sessions[0].closed)
        self.assertEqual(sessions[0].steps, 240)
        self.assertEqual(sessions[0].close_calls, 1)
        self.assertEqual(controller.close_calls, 1)

    def test_startup_failure_always_retries_idempotent_session_cleanup(self):
        initial_cleanup_error = RuntimeError("initial startup cleanup failed")
        retry_cleanup_error = RuntimeError("engine cleanup retry failed")

        class StartupFailureSession(FakeSession):
            def __init__(self, hour_index, events, *, initial_error=None,
                         retry_error=None):
                super().__init__(hour_index, events)
                self.initial_error = initial_error
                self.retry_error = retry_error
                self.cleanup_effects = 0

            def start(self):
                self.events.append(("start", self.hour_index))
                if self.initial_error is None:
                    # Model a backend whose startup cleanup already completed.
                    self.closed = True
                    self.cleanup_effects += 1
                else:
                    startup_error.cleanup_error = self.initial_error
                raise startup_error

            def close(self):
                self.close_calls += 1
                if self.closed:
                    return
                if self.retry_error is not None:
                    raise self.retry_error
                self.closed = True
                self.cleanup_effects += 1

        scenarios = (
            # Startup cleanup completed; close is still invoked safely and is
            # idempotent, while the startup failure remains primary.
            (None, None, True, False),
            # Backend startup cleanup failed, but the engine's close retry works.
            (initial_cleanup_error, None, True, False),
            # Both cleanup attempts fail; the retry error remains diagnosable.
            (initial_cleanup_error, retry_cleanup_error, False, True),
        )
        for initial_error, retry_error, should_close, should_attach_retry in scenarios:
            with self.subTest(initial_error=initial_error, retry_error=retry_error):
                startup_error = RuntimeError("startup failed")
                args, _sessions, *_ = self._dependencies(hours=2)
                created = []

                def session_factory(hour_index):
                    session = StartupFailureSession(
                        hour_index,
                        args["controller"].events,
                        initial_error=initial_error,
                        retry_error=retry_error,
                    )
                    created.append(session)
                    return session

                args["session_factory"] = session_factory
                with self.assertRaises(RuntimeError) as raised:
                    run_shared_evaluation(**args)

                self.assertIs(raised.exception, startup_error)
                self.assertEqual(len(created), 1)
                session = created[0]
                self.assertEqual(session.steps, 0)
                self.assertEqual(session.close_calls, 1)
                self.assertEqual(args["controller"].close_calls, 1)
                if should_close:
                    self.assertTrue(session.closed)
                    self.assertEqual(session.cleanup_effects, 1)
                else:
                    self.assertFalse(session.closed)
                    self.assertEqual(session.cleanup_effects, 0)
                if should_attach_retry:
                    self.assertEqual(
                        raised.exception.session_cleanup_errors,
                        (retry_cleanup_error,),
                    )
                    if callable(getattr(raised.exception, "add_note", None)):
                        self.assertIn(
                            "engine cleanup retry failed",
                            "\n".join(getattr(raised.exception, "__notes__", ())),
                        )
                self.assertIs(
                    getattr(raised.exception, "cleanup_error", None),
                    initial_error,
                )

    def test_controller_closes_after_route_callback_failure(self):
        args, sessions, *_ = self._dependencies(hours=1)
        controller = args["controller"]

        def fail_route(*_args):
            raise RuntimeError("injected route setup failure")

        args.update(
            initial_route_setup_provider=fail_route,
            routing_state_lifecycle=RoutingStateLifecycle.RESET_ALL,
        )
        with self.assertRaisesRegex(RuntimeError, "injected route setup failure"):
            run_shared_evaluation(**args)
        self.assertEqual(sessions[0].close_calls, 1)
        self.assertEqual(controller.close_calls, 1)

    def test_controller_cleanup_error_does_not_mask_execution_error(self):
        args, sessions, *_ = self._dependencies(hours=1)
        controller = args["controller"]
        controller.close_error = ValueError("controller cleanup failure")

        def fail_calibration(*_args):
            raise RuntimeError("original execution failure")

        args["calibrator_update_provider"] = fail_calibration
        with self.assertRaisesRegex(RuntimeError, "original execution failure"):
            run_shared_evaluation(**args)
        self.assertEqual(controller.close_calls, 1)
        self.assertEqual(sessions[0].close_calls, 1)

    def test_injected_transition_context_is_reused_but_reset_per_hour(self):
        args, *_ = self._dependencies(hours=1)
        context = EvaluationTransitionContext(previous_selected_action=1)
        args["transition_context"] = context
        run_shared_evaluation(**args)
        self.assertEqual(context.previous_selected_action, 3)
        self.assertEqual(context.previously_applied_vsl_kmh, 120.0)
        self.assertEqual(context.previous_mean_speed_kmh, 70.0)
        self.assertEqual(context.previous_demand_row_index, 59)


if __name__ == "__main__":
    unittest.main()
