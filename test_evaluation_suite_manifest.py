"""Mock-only tests for suite manifest/preflight infrastructure.

These tests use temporary text/XML files and patched validators. They never
load checkpoints or invoke the shared simulation engine.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import evaluation_suite_manifest as suite
from shared_sumo_evaluation_engine import EvaluationSchedule
from sumo_session_backend import _slug_with_digest


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _strategy_plans(suite_root: Path, *, missing_checkpoint: bool = False):
    base = suite_root / "strategies"
    result = []
    for strategy_id in suite.EXPECTED_STRATEGY_IDS:
        fixed = suite.FIXED_SPEEDS_KMH.get(strategy_id)
        checkpoint = None
        checkpoint_hash = None
        if strategy_id in suite.DQN_STRATEGY_IDS and not missing_checkpoint:
            checkpoint = suite_root.parent / "inputs" / f"{strategy_id}.pth"
            checkpoint_hash = hashlib.sha256(strategy_id.encode("utf-8")).hexdigest()
        result.append(
            suite.SuiteStrategyPlan(
                strategy_id=strategy_id,
                run_id=f"suite_{strategy_id}",
                output_root=base / _slug_with_digest(strategy_id) / f"suite_{strategy_id}",
                fixed_speed_kmh=fixed,
                checkpoint_path=checkpoint,
                checkpoint_sha256=checkpoint_hash,
                checkpoint_seed=42 if checkpoint is not None else None,
            )
        )
    return result


def _plan(root: Path, *, strategies=None, demand=None) -> suite.EvaluationSuitePlan:
    suite_root = root / "suite"
    strategies = _strategy_plans(suite_root) if strategies is None else strategies
    sim_config = {
        "step_length": 0.25,
        "decision_interval_seconds": 60,
        "simulation_duration_hours": 24,
        "random_seed": 28815,
        "vsl": {"control_edge": "N_ES149", "actions": [60, 80, 100, 120]},
    }
    approval_state = "approved" if demand is not None else "pending"
    approval_common = {
        "decision_status": approval_state,
        "approver": "synthetic-test-owner" if demand is not None else None,
        "approval_date": "2026-01-01" if demand is not None else None,
        "reference": "synthetic-fixture" if demand is not None else None,
    }
    approval_assignments = {}
    for entry in strategies:
        if entry.strategy_id in suite.DQN_STRATEGY_IDS:
            approval_assignments[entry.strategy_id] = {
                "checkpoint_path": str(entry.checkpoint_path),
                "checkpoint_sha256": entry.checkpoint_sha256,
                "checkpoint_seed": entry.checkpoint_seed,
            }
    approvals = {
        "demand": {
            **approval_common,
            "approved_configuration_sha256": None if demand is None else demand.get("sha256"),
        },
        "checkpoints": {**approval_common, "approved_assignments": approval_assignments},
        "seed_policy": {
            **approval_common,
            "sumo_seed": 28815 if demand is not None else None,
            "ramp_flow_solver_seed": 991 if demand is not None else None,
            "sumo_seed_reset_each_hour": True if demand is not None else None,
            "ramp_flow_rng_independence_policy": suite.RAMP_FLOW_RNG_POLICY if demand is not None else None,
            "replication_policy": {"mode": "single_paired_seed", "replication_count": 1} if demand is not None else None,
        },
    }
    return suite.EvaluationSuitePlan(
        suite_id="suite_test",
        suite_root=suite_root,
        session_output_base=suite_root / "strategies",
        payload_path=root / "prepared.json",
        reporting_labels_path=None,
        project_root=root,
        dataset_config={"file_path": str(root / "source.xlsx")},
        network_config={"sumocfg": str(root / "network.sumocfg")},
        traffic_group_config={},
        simulation_config=sim_config,
        demand_flow_selection=demand,
        strategies=strategies,
        ramp_flow_solver_seed=991,
        schedule=EvaluationSchedule(),
        sumo_seed_reset_each_hour=True if demand is not None else None,
        ramp_flow_rng_independence_policy=suite.RAMP_FLOW_RNG_POLICY if demand is not None else None,
        replication_policy={"mode": "single_paired_seed", "replication_count": 1} if demand is not None else None,
        approval_metadata=approvals,
    )


def _successful_preflight(plan, store):
    payload = Path(plan.payload_path)
    payload.parent.mkdir(parents=True, exist_ok=True)
    payload.write_text("payload fixture", encoding="utf-8")
    source = Path(plan.project_root) / "source.xlsx"
    source.write_text("source fixture", encoding="utf-8")
    flow = Path(plan.project_root) / "flow.xml"
    flow.write_text("flow fixture", encoding="utf-8")
    sumocfg = Path(plan.project_root) / "network.sumocfg"
    sumocfg.write_text("<configuration><input/></configuration>", encoding="utf-8")
    for entry in plan.strategies:
        if entry.checkpoint_path is not None:
            checkpoint = Path(entry.checkpoint_path)
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            checkpoint.write_text(entry.strategy_id, encoding="utf-8")
    effective_dataset = {"file_path": str(source.resolve())}
    identity = {"dataset_id": "b" * 64, "source_sha256": "d" * 64}
    selection = {"mode": "original", "path": str(flow.resolve()), "sha256": _sha(flow)}
    with (
        patch.object(suite, "_validate_payload_provenance", return_value=(payload, {"detector": [[1, 2, 3, 4]]}, [], {"dataset_id": "b" * 64}, effective_dataset, identity)),
        patch.object(suite, "DatasetCompatibilityValidator") as validator,
        patch.object(suite, "_validate_geneva_configuration"),
        patch.object(suite, "_validate_demand_selection", return_value=(selection, flow.resolve())),
        patch.object(suite, "_sumocfg_input_provenance", return_value=[]),
        patch.object(suite, "_selected_dqn_spec") as selected_spec,
        patch.object(suite, "_validate_approval_metadata"),
    ):
        validator.return_value.validate.return_value = {"can_proceed": True, "errors": []}

        def selected(*, strategy_id, checkpoint_path, expected_checkpoint_sha256, **_):
            return {
                "checkpoint_path": str(Path(checkpoint_path).resolve()),
                "checkpoint_sha256": expected_checkpoint_sha256,
                "architecture": {"input_size": 4, "hidden_layers": [64, 64], "output_size": 4},
            }

        selected_spec.side_effect = selected
        result = suite.preflight_suite(plan, store)
        for strategy_id in suite.EXPECTED_STRATEGY_IDS:
            store.mark_handoff_prepared(strategy_id)
        store.start_policy_verification()
        store.finish_policy_verification()
        return result


class EvaluationSuiteManifestTests(unittest.TestCase):
    def test_exact_eight_strategy_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "suite"
            records = suite._strategy_records(_strategy_plans(root), root)
            self.assertEqual(tuple(item["strategy_id"] for item in records), suite.EXPECTED_STRATEGY_IDS)
            with self.assertRaisesRegex(suite.SuiteManifestError, "exactly the eight"):
                suite._strategy_records(_strategy_plans(root)[:-1], root)
            duplicate = _strategy_plans(root)
            duplicate[-1] = duplicate[-2]
            with self.assertRaisesRegex(suite.SuiteManifestError, "exactly the eight"):
                suite._strategy_records(duplicate, root)

    def test_fixed_strategy_rejects_checkpoint(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "suite"
            strategies = _strategy_plans(root)
            strategies[4] = suite.SuiteStrategyPlan(
                strategy_id="fixed_vsl_60",
                run_id="suite_fixed_vsl_60",
                output_root=strategies[4].output_root,
                fixed_speed_kmh=60,
                checkpoint_path=Path(temp) / "unexpected.pth",
                checkpoint_sha256="a" * 64,
            )
            with self.assertRaisesRegex(suite.SuiteManifestError, "must not have a checkpoint"):
                suite._strategy_records(strategies, root)

    def test_manifest_records_canonical_controller_type_and_checkpoint_seed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "suite"
            records = suite._strategy_records(_strategy_plans(root), root)
            self.assertEqual(records[0]["controller_type"], "dqn")
            self.assertEqual(records[0]["family_id"], "original")
            self.assertEqual(records[0]["checkpoint_seed"], 42)
            self.assertEqual(records[4]["controller_type"], "fixed_vsl")
            self.assertIsNone(records[4]["checkpoint_seed"])

    def test_approval_metadata_stays_pending_by_default(self):
        with tempfile.TemporaryDirectory() as temp:
            plan = _plan(Path(temp))
            store = suite.SuiteManifestStore.create(plan)
            self.assertEqual(store.manifest["operational_metadata_version"], 2)
            self.assertEqual(store.manifest["approval_metadata"]["demand"]["decision_status"], "pending")
            self.assertIsNone(store.manifest["seed_policy"]["sumo_seed_reset_each_hour"])

    def test_pending_approval_blocks_operational_preflight(self):
        with tempfile.TemporaryDirectory() as temp:
            plan = _plan(Path(temp))
            with self.assertRaisesRegex(suite.SuiteManifestError, "pending or not approved"):
                suite._validate_approval_metadata(plan, {"sha256": "c" * 64})

    def test_checkpoint_seed_is_explicit_and_must_match_approved_assignment(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _plan(root, demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            strategies = list(plan.strategies)
            strategies[0] = replace(strategies[0], checkpoint_seed=None)
            invalid = replace(plan, strategies=strategies)
            with self.assertRaisesRegex(suite.SuiteManifestError, "differs from the selected seed"):
                suite._validate_approval_metadata(invalid, {"sha256": "c" * 64})

    def test_preflight_rejects_dqn_checkpoint_with_missing_seed_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            strategies = _strategy_plans(root / "suite")
            strategies[0] = replace(strategies[0], checkpoint_seed=None)
            plan = _plan(root, strategies=strategies)
            store = suite.SuiteManifestStore.create(plan)
            with self.assertRaises(suite.SuitePreflightError) as raised:
                _successful_preflight(plan, store)
            self.assertTrue(any(
                "checkpoint seed metadata is missing or invalid" in item["message"]
                for item in raised.exception.errors
            ))

    def test_approved_demand_hash_must_match_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            plan = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            with self.assertRaisesRegex(suite.SuiteManifestError, "does not match"):
                suite._validate_approval_metadata(plan, {"sha256": "d" * 64})

    def test_seed_policy_requires_supported_hourly_and_solver_rng_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            plan = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            seed_approval = dict(plan.approval_metadata["seed_policy"])
            seed_approval["sumo_seed_reset_each_hour"] = False
            approvals = dict(plan.approval_metadata)
            approvals["seed_policy"] = seed_approval
            invalid = replace(
                plan,
                sumo_seed_reset_each_hour=False,
                approval_metadata=approvals,
            )
            with self.assertRaisesRegex(suite.SuiteManifestError, "Only the implemented same-seed reset"):
                suite._validate_approval_metadata(invalid, {"sha256": "c" * 64})

    def test_approval_seed_fields_reject_booleans(self):
        with tempfile.TemporaryDirectory() as temp:
            base = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            approvals = dict(base.approval_metadata)
            seed_record = dict(approvals["seed_policy"])
            seed_record["sumo_seed"] = True
            approvals["seed_policy"] = seed_record
            invalid_sumo = replace(base, approval_metadata=approvals,
                                   simulation_config={**base.simulation_config, "random_seed": 1})
            with self.assertRaisesRegex(suite.SuiteManifestError, "Approved SUMO seed must be"):
                suite._validate_approval_metadata(invalid_sumo, {"sha256": "c" * 64})

            approvals = dict(base.approval_metadata)
            seed_record = dict(approvals["seed_policy"])
            seed_record["ramp_flow_solver_seed"] = True
            approvals["seed_policy"] = seed_record
            invalid_solver = replace(base, approval_metadata=approvals, ramp_flow_solver_seed=1)
            with self.assertRaisesRegex(suite.SuiteManifestError, "Approved ramp-flow solver seed must be"):
                suite._validate_approval_metadata(invalid_solver, {"sha256": "c" * 64})

    def test_replication_count_rejects_boolean(self):
        with tempfile.TemporaryDirectory() as temp:
            base = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            approvals = dict(base.approval_metadata)
            seed_record = dict(approvals["seed_policy"])
            seed_record["replication_policy"] = {"mode": "single_paired_seed", "replication_count": True}
            approvals["seed_policy"] = seed_record
            invalid = replace(base, approval_metadata=approvals,
                              replication_policy={"mode": "single_paired_seed", "replication_count": True})
            with self.assertRaisesRegex(suite.SuiteManifestError, "Replication count must be an integer"):
                suite._validate_approval_metadata(invalid, {"sha256": "c" * 64})

    def test_approval_date_requires_canonical_yyyy_mm_dd(self):
        with tempfile.TemporaryDirectory() as temp:
            base = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            approvals = dict(base.approval_metadata)
            demand = dict(approvals["demand"])
            demand["approval_date"] = "20260101"
            approvals["demand"] = demand
            invalid = replace(base, approval_metadata=approvals)
            with self.assertRaisesRegex(suite.SuiteManifestError, "canonical YYYY-MM-DD"):
                suite._validate_approval_metadata(invalid, {"sha256": "c" * 64})

    def test_missing_dqn_selection_is_recorded_as_blocked_and_cannot_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = root / "prepared.json"
            payload.write_text("fixture", encoding="utf-8")
            sumocfg = root / "network.sumocfg"
            sumocfg.write_text("<configuration><input/></configuration>", encoding="utf-8")
            plan = _plan(root, strategies=_strategy_plans(root / "suite", missing_checkpoint=True))
            store = suite.SuiteManifestStore.create(plan)
            fake_identity = {"dataset_id": "b" * 64}
            with (
                patch.object(suite, "_validate_payload_provenance", return_value=(payload, {}, [], {"dataset_id": "b" * 64}, {"file_path": "source.xlsx"}, fake_identity)),
                patch.object(suite, "DatasetCompatibilityValidator") as validator,
                patch.object(suite, "_validate_geneva_configuration"),
                patch.object(suite, "_validate_demand_selection", return_value=({"mode": "original", "path": str(root / "flow.xml"), "sha256": "c" * 64}, root / "flow.xml")),
                patch.object(suite, "_sumocfg_input_provenance", return_value=[]),
            ):
                validator.return_value.validate.return_value = {"can_proceed": True, "errors": []}
                with self.assertRaises(suite.SuitePreflightError):
                    suite.preflight_suite(plan, store)
            self.assertEqual(store.manifest["suite_status"], "blocked")
            with self.assertRaisesRegex(suite.SuiteManifestError, "not preflight-passed"):
                store.require_execution_ready()
            with self.assertRaises(suite.SuiteManifestError):
                store.mark_strategy_running("original")

    def test_missing_demand_selection_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            cfg = Path(temp) / "scenario.sumocfg"
            cfg.write_text("<configuration><input/></configuration>", encoding="utf-8")
            with self.assertRaisesRegex(suite.SuiteManifestError, "must be explicit"):
                suite._validate_demand_selection(None, flow_file_override=None, sumocfg_path=cfg)

    def test_demand_selection_relative_paths_resolve_from_project_root(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            original = project / "in" / "flow" / "flows.flows.xml"
            original.parent.mkdir(parents=True)
            original.write_text("<routes><flow id='f' begin='0' end='60' number='1'/></routes>", encoding="utf-8")
            sumocfg = project / "scenario.sumocfg"
            sumocfg.write_text(
                "<configuration><input><additional-files value='in/flow/flows.flows.xml'/></input></configuration>",
                encoding="utf-8",
            )
            selection = {"mode": "original", "path": "in/flow/flows.flows.xml", "sha256": _sha(original)}
            normalized, resolved = suite._validate_demand_selection(
                selection,
                flow_file_override=None,
                sumocfg_path=sumocfg,
                project_root=project,
            )
            self.assertEqual(resolved, original.resolve())
            self.assertEqual(normalized["path"], str(original.resolve()))

    def test_explicit_override_path_resolves_from_project_root(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            original = project / "in" / "flow" / "flows.flows.xml"
            original.parent.mkdir(parents=True)
            original.write_text("<routes><flow id='base' begin='0' end='60' number='1'/></routes>", encoding="utf-8")
            override = project / "experimental" / "flows.xml"
            override.parent.mkdir()
            override.write_text(
                "<routes><flow id='exp' begin='0' end='60' number='1' from='a' to='b'/></routes>",
                encoding="utf-8",
            )
            sumocfg = project / "scenario.sumocfg"
            sumocfg.write_text(
                "<configuration><input><additional-files value='in/flow/flows.flows.xml'/></input></configuration>",
                encoding="utf-8",
            )
            selection = {"mode": "override", "path": "experimental/flows.xml", "sha256": _sha(override)}
            normalized, resolved = suite._validate_demand_selection(
                selection,
                flow_file_override="experimental/flows.xml",
                sumocfg_path=sumocfg,
                project_root=project,
            )
            self.assertEqual(resolved, override.resolve())
            self.assertEqual(normalized["path"], str(override.resolve()))

    def test_output_collision_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "suite"
            strategies = _strategy_plans(root)
            strategies[0].output_root.parent.mkdir(parents=True)
            strategies[0].output_root.mkdir()
            plan = _plan(Path(temp), strategies=strategies)
            with self.assertRaisesRegex(FileExistsError, "Session output base already exists"):
                suite._validate_output_layout(plan, root, suite._strategy_records(strategies, root))

    def test_manifest_creation_is_exclusive(self):
        with tempfile.TemporaryDirectory() as temp:
            plan = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            store = suite.SuiteManifestStore.create(plan)
            self.assertTrue(store.manifest_path.is_file())
            with self.assertRaises(FileExistsError):
                suite.SuiteManifestStore.create(plan)

    def test_atomic_status_updates_persist(self):
        with tempfile.TemporaryDirectory() as temp:
            plan = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            store = suite.SuiteManifestStore.create(plan)
            _successful_preflight(plan, store)
            stored = json.loads(store.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(stored["suite_status"], "preflight_passed")
            self.assertTrue(all(item["preflight_status"] == "preflight_passed" for item in stored["strategies"]))
            self.assertEqual(list(store.suite_root.glob(".suite_manifest.*.tmp")), [])
            store.mark_strategy_running("original")
            self.assertEqual(json.loads(store.manifest_path.read_text(encoding="utf-8"))["suite_status"], "running")

    def test_incomplete_suite_cannot_be_marked_completed(self):
        with tempfile.TemporaryDirectory() as temp:
            plan = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            store = suite.SuiteManifestStore.create(plan)
            _successful_preflight(plan, store)
            with self.assertRaisesRegex(suite.SuiteManifestError, "cannot be marked completed"):
                store.mark_suite_completed()

    def test_incomplete_strategy_summary_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            plan = _plan(Path(temp), demand={"mode": "original", "path": "flow.xml", "sha256": "c" * 64})
            store = suite.SuiteManifestStore.create(plan)
            _successful_preflight(plan, store)
            store.mark_strategy_running("original")
            with self.assertRaisesRegex(suite.SuiteManifestError, "Strategy result is incomplete"):
                store.mark_strategy_completed("original", {"status": "failed", "completed_simulation_steps": 0})
            self.assertEqual(store.manifest["strategies"][0]["execution_status"], "running")


if __name__ == "__main__":
    unittest.main()
