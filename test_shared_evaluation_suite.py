"""Mock-only tests for eight-strategy suite orchestration.

Prepared input, policy loading, and execution APIs are patched. No SUMO,
TraCI, real checkpoint, pipeline, or simulation code is invoked.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import evaluation_suite_manifest as manifest_api
import shared_evaluation_suite as orchestration
from shared_evaluation_prepared_input import PreparedSharedEvaluation
from shared_sumo_evaluation_engine import EvaluationSchedule
from sumo_session_backend import SumoSession, _slug_with_digest


def _make_plan(root: Path, *, missing_checkpoint: bool = False) -> manifest_api.EvaluationSuitePlan:
    suite_root = root / "suite"
    sim = {
        "step_length": 0.25,
        "decision_interval_seconds": 60,
        "simulation_duration_hours": 24,
        "random_seed": 28815,
        "vsl": {"control_edge": "N_ES149", "actions": [60, 80, 100, 120]},
    }
    strategies = []
    for strategy_id in manifest_api.EXPECTED_STRATEGY_IDS:
        fixed_speed = manifest_api.FIXED_SPEEDS_KMH.get(strategy_id)
        checkpoint = None
        digest = None
        if strategy_id in manifest_api.DQN_STRATEGY_IDS and not missing_checkpoint:
            checkpoint = root / "inputs" / f"{strategy_id}.pth"
            digest = hashlib.sha256(strategy_id.encode("utf-8")).hexdigest()
        run_id = f"{strategy_id}_run"
        strategies.append(
            manifest_api.SuiteStrategyPlan(
                strategy_id=strategy_id,
                run_id=run_id,
                output_root=suite_root / "strategies" / _slug_with_digest(strategy_id) / run_id,
                fixed_speed_kmh=fixed_speed,
                checkpoint_path=checkpoint,
                checkpoint_sha256=digest,
            )
        )
    return manifest_api.EvaluationSuitePlan(
        suite_id="suite_mock",
        suite_root=suite_root,
        session_output_base=suite_root / "strategies",
        payload_path=root / "payload.json",
        reporting_labels_path=root / "labels.csv",
        project_root=root,
        dataset_config={"file_path": str(root / "source.csv")},
        network_config={"sumocfg": str(root / "scenario.sumocfg")},
        traffic_group_config={"traffic_groups": {}, "speed_groups": {}},
        simulation_config=sim,
        demand_flow_selection={"mode": "original", "path": "flows.flows.xml", "sha256": "c" * 64},
        strategies=strategies,
        ramp_flow_solver_seed=4721,
        schedule=EvaluationSchedule(),
    )


def _fake_preflight(plan, store):
    if any(
        entry.strategy_id in manifest_api.DQN_STRATEGY_IDS
        and (entry.checkpoint_path is None or entry.checkpoint_sha256 is None)
        for entry in plan.strategies
    ):
        error = {"scope": "strategy", "strategy_id": "original", "message": "missing DQN checkpoint"}
        store._record_preflight([error], seal=manifest_api._PREFLIGHT_SEAL)
        raise manifest_api.SuitePreflightError([error], store.manifest)
    store._record_preflight([], seal=manifest_api._PREFLIGHT_SEAL)
    return store.manifest


def _fake_handoff(strategy_id: str, plan: manifest_api.EvaluationSuitePlan) -> PreparedSharedEvaluation:
    class Controller:
        def __init__(self):
            self.close_calls = 0

        def close(self):
            self.close_calls += 1

    assembly = SimpleNamespace(
        strategy_id=strategy_id,
        _executed=False,
        output_root=next(item.output_root for item in plan.strategies if item.strategy_id == strategy_id),
        controller=Controller(),
    )
    return PreparedSharedEvaluation(
        assembly=assembly,
        metadata={"dataset_id": "d" * 64},
        payload_path=Path(plan.payload_path),
        reporting_labels_path=None,
        controller_spec=(
            {"checkpoint_path": str(plan.strategies[0].checkpoint_path), "checkpoint_sha256": "a" * 64}
            if strategy_id in manifest_api.DQN_STRATEGY_IDS
            else None
        ),
        controller_registry_path=Path(plan.project_root) / "evaluation_controller_registry.json" if strategy_id in manifest_api.DQN_STRATEGY_IDS else None,
    )


class SharedEvaluationSuiteTests(unittest.TestCase):
    def _prepare(self, root, plan, *, build_side_effect=None):
        store = manifest_api.SuiteManifestStore.create(plan)
        build_calls = []

        def build(**kwargs):
            build_calls.append(kwargs)
            if build_side_effect is not None:
                return build_side_effect(kwargs)
            return _fake_handoff(kwargs["strategy_id"], plan)

        with (
            patch.object(orchestration, "preflight_suite", side_effect=_fake_preflight) as preflight,
            patch.object(orchestration, "build_prepared_shared_evaluation", side_effect=build),
            patch.object(orchestration, "load_verified_inference_policy") as loader,
            patch.object(orchestration, "execute_prepared_shared_evaluation") as executor,
            patch.object(SumoSession, "start") as session_start,
        ):
            suite = orchestration.prepare_evaluation_suite(
                plan,
                traffic_group_calculator=SimpleNamespace(calculate=lambda *_: None),
                manifest_store=store,
            )
            return suite, store, build_calls, preflight, loader, executor, session_start

    def test_all_eight_handoffs_are_built_once_with_shared_inputs_and_isolation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _make_plan(root)
            suite, store, calls, preflight, loader, executor, start = self._prepare(root, plan)
            self.assertEqual(len(calls), 8)
            self.assertEqual(
                [item["strategy_id"] for item in calls],
                list(manifest_api.EXPECTED_STRATEGY_IDS),
            )
            self.assertEqual(tuple(suite.handoffs), manifest_api.EXPECTED_STRATEGY_IDS)
            self.assertEqual(len({str(item["output_root"]) for item in calls}), 8)
            self.assertEqual(len({item["run_id"] for item in calls}), 8)
            for item in calls:
                self.assertIs(item["payload_path"], plan.payload_path)
                self.assertIs(item["dataset_config"], plan.dataset_config)
                self.assertIs(item["network_config"], plan.network_config)
                self.assertIs(item["traffic_group_config"], plan.traffic_group_config)
                self.assertIs(item["simulation_config"], plan.simulation_config)
                self.assertEqual(item["schedule"], plan.schedule)
                self.assertIs(item["flow_file_override"], plan.flow_file_override)
            rngs = [item["simplex_random_source"] for item in calls]
            self.assertEqual(len({id(rng) for rng in rngs}), 8)
            self.assertEqual(
                [rng.random() for rng in rngs],
                [np.random.default_rng(plan.ramp_flow_solver_seed).random() for _ in range(8)],
            )
            self.assertTrue(all(item["handoff_status"] == "completed" for item in store.manifest["strategies"]))
            self.assertEqual(store.manifest["suite_status"], "preflight_passed")
            preflight.assert_called_once_with(plan, store)
            loader.assert_not_called()
            executor.assert_not_called()
            start.assert_not_called()

    def test_missing_checkpoint_preflight_blocks_all_builds(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _make_plan(root, missing_checkpoint=True)
            store = manifest_api.SuiteManifestStore.create(plan)
            with (
                patch.object(orchestration, "preflight_suite", side_effect=_fake_preflight),
                patch.object(orchestration, "build_prepared_shared_evaluation") as builder,
                patch.object(SumoSession, "start") as start,
            ):
                with self.assertRaises(manifest_api.SuitePreflightError):
                    orchestration.prepare_evaluation_suite(
                        plan,
                        traffic_group_calculator=SimpleNamespace(calculate=lambda *_: None),
                        manifest_store=store,
                    )
            builder.assert_not_called()
            start.assert_not_called()
            self.assertEqual(store.manifest["suite_status"], "blocked")
            self.assertTrue(all(item["execution_status"] == "not_started" for item in store.manifest["strategies"]))

    def test_failed_handoff_blocks_whole_suite_and_no_later_strategy_is_skipped_silently(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _make_plan(root)
            failed_strategy = "stability_aware"
            calls = []

            def fail_third(kwargs):
                calls.append(kwargs["strategy_id"])
                if kwargs["strategy_id"] == failed_strategy:
                    raise RuntimeError("mock handoff failure")
                return _fake_handoff(kwargs["strategy_id"], plan)

            store = manifest_api.SuiteManifestStore.create(plan)
            with (
                patch.object(orchestration, "preflight_suite", side_effect=_fake_preflight),
                patch.object(orchestration, "build_prepared_shared_evaluation", side_effect=lambda **kw: fail_third(kw)),
                patch.object(orchestration, "execute_prepared_shared_evaluation") as executor,
                patch.object(SumoSession, "start") as start,
            ):
                with self.assertRaisesRegex(orchestration.SuitePreparationError, failed_strategy):
                    orchestration.prepare_evaluation_suite(
                        plan,
                        traffic_group_calculator=SimpleNamespace(calculate=lambda *_: None),
                        manifest_store=store,
                    )
            self.assertEqual(calls, list(manifest_api.EXPECTED_STRATEGY_IDS[:3]))
            self.assertEqual(store.manifest["suite_status"], "blocked")
            self.assertEqual(store.manifest["strategies"][2]["handoff_status"], "failed")
            self.assertTrue(all(item["execution_status"] == "not_started" for item in store.manifest["strategies"]))
            executor.assert_not_called()
            start.assert_not_called()
            with self.assertRaises(orchestration.SuiteExecutionDisabled):
                orchestration.execute_evaluation_suite(
                    orchestration.PreparedEvaluationSuite(plan, store, {}),
                )

    def test_policy_verification_is_separate_explicit_and_all_four_precede_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _make_plan(root)
            suite, store, _, _, loader, executor, start = self._prepare(root, plan)
            with self.assertRaises(orchestration.SuitePolicyVerificationDisabled):
                orchestration.verify_suite_inference_policies(suite)
            loader.assert_not_called()
            self.assertEqual(store.manifest["policy_verification_status"], "not_started")
            with patch.object(
                orchestration,
                "load_verified_inference_policy",
                side_effect=lambda handoff: handoff,
            ) as mocked_loader:
                orchestration.verify_suite_inference_policies(
                    suite, allow_checkpoint_loading=True
                )
                self.assertEqual(mocked_loader.call_count, 4)
            self.assertTrue(suite.policies_verified)
            self.assertEqual(store.manifest["policy_verification_status"], "completed")
            self.assertEqual(
                [item["strategy_id"] for item in store.manifest["strategies"] if item["policy_status"] == "completed"],
                ["original", "improved", "stability_aware", "adaptive_congestion"],
            )
            with self.assertRaises(orchestration.SuiteExecutionDisabled):
                orchestration.execute_evaluation_suite(suite)
            executor.assert_not_called()
            start.assert_not_called()

    def test_policy_failure_blocks_execution_before_any_session(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _make_plan(root)
            suite, store, _, _, loader, executor, start = self._prepare(root, plan)
            counter = {"n": 0}

            def fail_fourth(handoff):
                counter["n"] += 1
                if counter["n"] == 4:
                    raise ValueError("mock tensor compatibility failure")
                return handoff

            with patch.object(
                orchestration,
                "load_verified_inference_policy",
                side_effect=fail_fourth,
            ) as mocked_loader:
                with self.assertRaises(orchestration.SuitePolicyVerificationError):
                    orchestration.verify_suite_inference_policies(
                        suite, allow_checkpoint_loading=True
                    )
                self.assertEqual(mocked_loader.call_count, 4)
            with self.assertRaises(manifest_api.SuiteManifestError):
                orchestration.execute_evaluation_suite(suite, allow_execution=True)
            executor.assert_not_called()
            start.assert_not_called()
            self.assertEqual(store.manifest["suite_status"], "blocked")
            self.assertEqual(store.manifest["policy_verification_status"], "failed")
            self.assertTrue(all(item["execution_status"] == "not_started" for item in store.manifest["strategies"]))

    def test_explicit_mock_execution_records_all_manifest_transitions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _make_plan(root)
            suite, store, _, _, loader, executor, start = self._prepare(root, plan)
            with patch.object(
                orchestration,
                "load_verified_inference_policy",
                side_effect=lambda handoff: handoff,
            ):
                orchestration.verify_suite_inference_policies(
                    suite, allow_checkpoint_loading=True
                )

            def fake_execute(handoff, *, allow_execution):
                self.assertIs(allow_execution, True)
                result_dir = handoff.assembly.output_root / "evaluation_results_v1"
                result_dir.mkdir()
                summary = {
                    "status": "completed",
                    "completed_hour_count": 24,
                    "completed_interval_count": 1440,
                    "metric_interval_count": 1440,
                    "completed_simulation_steps": 345600,
                    "completed_demand_duration_seconds": 86400,
                    "decision_count": 1440,
                }
                (result_dir / "strategy_summary.json").write_text(json.dumps(summary), encoding="utf-8")
                return {"strategy_id": handoff.assembly.strategy_id}

            with patch.object(
                orchestration,
                "execute_prepared_shared_evaluation",
                side_effect=fake_execute,
            ) as mocked_executor:
                results = orchestration.execute_evaluation_suite(
                    suite, allow_execution=True
                )
            self.assertEqual(tuple(results), manifest_api.EXPECTED_STRATEGY_IDS)
            self.assertEqual(store.manifest["suite_status"], "completed")
            self.assertTrue(store.manifest["suite_complete"])
            self.assertTrue(all(item["execution_status"] == "completed" for item in store.manifest["strategies"]))
            self.assertEqual(mocked_executor.call_count, 8)
            start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
