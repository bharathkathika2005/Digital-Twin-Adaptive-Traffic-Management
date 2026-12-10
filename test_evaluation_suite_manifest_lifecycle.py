"""Mock-only tests for approval-input to fresh runtime manifest lifecycle."""
from __future__ import annotations

import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from dataclasses import replace
from contextlib import ExitStack, contextmanager
from types import SimpleNamespace
from unittest.mock import patch

import evaluation_suite_manifest as manifest_api
import shared_evaluation_suite as orchestration
from sumo_session_backend import SumoSession
from test_evaluation_suite_manifest import _plan, _successful_preflight
from test_shared_evaluation_suite import _fake_handoff, _fake_preflight


def _fresh_destinations(root: Path):
    suite_root = root / "runtime-suite"
    return (
        suite_root,
        root / "session-output",
        {sid: suite_root / "strategies" / sid for sid in manifest_api.EXPECTED_STRATEGY_IDS},
        {sid: f"fresh_{sid}" for sid in manifest_api.EXPECTED_STRATEGY_IDS},
    )


def _approved_plan(root: Path):
    flow = root / "flow.xml"
    flow.write_text("flow fixture", encoding="utf-8")
    digest = hashlib.sha256(flow.read_bytes()).hexdigest()
    return _plan(root, demand={"mode": "original", "path": str(flow), "sha256": digest})


def _rebased_plan(plan, root: Path):
    suite_root, session_base, output_roots, run_ids = _fresh_destinations(root)
    entries = tuple(
        replace(entry, output_root=output_roots[entry.strategy_id], run_id=run_ids[entry.strategy_id])
        for entry in plan.strategies
    )
    return replace(plan, suite_id="fresh_runtime_suite", suite_root=suite_root,
                   session_output_base=session_base, strategies=entries)


@contextmanager
def _preflight_patches(plan):
    from test_evaluation_suite_manifest import _sha

    flow = Path(plan.demand_flow_selection["path"])
    payload = Path(plan.payload_path)
    source = Path(plan.project_root) / "source.xlsx"
    effective = {"file_path": str(source.resolve())}
    identity = {"dataset_id": "b" * 64, "source_sha256": "d" * 64}
    selection = {"mode": "original", "path": str(flow.resolve()), "sha256": _sha(flow)}

    with ExitStack() as stack:
        stack.enter_context(patch.object(manifest_api, "_validate_payload_provenance", return_value=(
            payload.resolve(), {"detector": [[1, 2, 3, 4]]}, [],
            {"dataset_id": "b" * 64}, effective, identity,
        )))
        validator = stack.enter_context(patch.object(manifest_api, "DatasetCompatibilityValidator"))
        validator.return_value.validate.return_value = {"can_proceed": True, "errors": []}
        stack.enter_context(patch.object(manifest_api, "_validate_geneva_configuration"))
        stack.enter_context(patch.object(manifest_api, "_validate_demand_selection", return_value=(selection, flow.resolve())))
        stack.enter_context(patch.object(manifest_api, "_sumocfg_input_provenance", return_value=[]))
        stack.enter_context(patch.object(manifest_api, "_selected_dqn_spec", side_effect=lambda *, strategy_id, checkpoint_path, expected_checkpoint_sha256, **kw: {
            "checkpoint_path": str(Path(checkpoint_path).resolve()),
            "checkpoint_sha256": expected_checkpoint_sha256,
            "architecture": {"input_size": 4, "hidden_layers": [64, 64], "output_size": 4},
        }))
        stack.enter_context(patch.object(manifest_api, "_validate_approval_metadata"))
        yield


class ManifestLifecycleTests(unittest.TestCase):
    def test_initial_manifest_is_unenriched_then_preflight_adds_required_provenance(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _approved_plan(root)
            store = manifest_api.SuiteManifestStore.create(plan)
            self.assertNotIn("configuration_hashes", store.manifest)
            self.assertNotIn("dataset_source_identity", store.manifest)
            self.assertNotIn("effective_dataset_config", store.manifest)
            with self.assertRaises(manifest_api.SuiteManifestError):
                manifest_api.evaluation_suite_plan_from_manifest(store.manifest)

            _successful_preflight(plan, store)
            serialized = json.loads(store.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(serialized["suite_status"], "preflight_passed")
            self.assertEqual(set(serialized["configuration_hashes"]), {
                "dataset_config_sha256", "simulation_config_sha256"
            })
            self.assertTrue(serialized["dataset_source_identity"])
            self.assertTrue(serialized["effective_dataset_config"])
            parsed = manifest_api.evaluation_suite_plan_from_manifest(serialized)
            self.assertEqual(parsed.expected_payload_sha256, serialized["payload"]["sha256"])
            self.assertEqual(dict(parsed.expected_configuration_hashes), serialized["configuration_hashes"])
            self.assertEqual(dict(parsed.expected_dataset_source_identity), serialized["dataset_source_identity"])

    def test_enriched_approval_manifest_prepares_fresh_runtime_root_and_preserves_pins(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_plan = _approved_plan(root)
            source_store = manifest_api.SuiteManifestStore.create(source_plan)
            _successful_preflight(source_plan, source_store)
            approved_input = json.loads(source_store.manifest_path.read_text(encoding="utf-8"))
            suite_root, session_base, output_roots, run_ids = _fresh_destinations(root)

            with (
                patch.object(orchestration, "preflight_suite", side_effect=_fake_preflight),
                patch.object(orchestration, "build_prepared_shared_evaluation", side_effect=lambda **kw: _fake_handoff(kw["strategy_id"], source_plan)),
                patch.object(SumoSession, "start") as start,
            ):
                prepared = orchestration.prepare_evaluation_suite_from_manifest(
                    approved_input,
                    suite_id="fresh_runtime_suite",
                    suite_root=suite_root,
                    session_output_base=session_base,
                    strategy_output_roots=output_roots,
                    run_ids=run_ids,
                    traffic_group_calculator=SimpleNamespace(calculate=lambda *_: None),
                )

            runtime = prepared.manifest_store.manifest
            self.assertNotEqual(runtime["suite_root"], approved_input["suite_root"])
            self.assertEqual(runtime["approval_metadata"], approved_input["approval_metadata"])
            self.assertEqual(runtime["payload"]["sha256"], approved_input["payload"]["sha256"])
            self.assertEqual(runtime["configuration_hashes"], approved_input["configuration_hashes"])
            self.assertEqual(runtime["dataset_source_identity"], approved_input["dataset_source_identity"])
            self.assertEqual(runtime["effective_dataset_config"], approved_input["effective_dataset_config"])
            self.assertEqual(runtime["suite_status"], "preflight_passed")
            self.assertEqual(len(prepared.handoffs), 8)
            start.assert_not_called()

    def test_pending_approvals_still_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = _plan(root)
            store = manifest_api.SuiteManifestStore.create(plan)
            with self.assertRaises(manifest_api.SuitePreflightError) as caught:
                manifest_api.preflight_suite(plan, store)
            self.assertEqual(store.manifest["suite_status"], "blocked")
            self.assertTrue(any(error["scope"] == "approval" for error in caught.exception.errors))

    def test_existing_runtime_root_collision_is_not_reused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_plan = _approved_plan(root)
            source_store = manifest_api.SuiteManifestStore.create(source_plan)
            _successful_preflight(source_plan, source_store)
            approved_input = json.loads(source_store.manifest_path.read_text(encoding="utf-8"))
            suite_root, session_base, output_roots, run_ids = _fresh_destinations(root)
            suite_root.mkdir()
            with self.assertRaises(FileExistsError):
                orchestration.prepare_evaluation_suite_from_manifest(
                    approved_input,
                    suite_id="fresh_runtime_suite",
                    suite_root=suite_root,
                    session_output_base=session_base,
                    strategy_output_roots=output_roots,
                    run_ids=run_ids,
                    traffic_group_calculator=SimpleNamespace(calculate=lambda *_: None),
                )

    def test_rebased_preflight_rejects_changed_payload_and_configuration_hashes(self):
        for changed_field in ("payload", "configuration"):
            with self.subTest(changed_field=changed_field), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source_plan = _approved_plan(root)
                source_store = manifest_api.SuiteManifestStore.create(source_plan)
                _successful_preflight(source_plan, source_store)
                approved = json.loads(source_store.manifest_path.read_text(encoding="utf-8"))
                if changed_field == "payload":
                    Path(approved["payload"]["path"]).write_text("changed", encoding="utf-8")
                else:
                    approved["configuration_hashes"]["dataset_config_sha256"] = "e" * 64
                parsed = manifest_api.evaluation_suite_plan_from_manifest(approved)
                runtime_plan = _rebased_plan(parsed, root)
                runtime_store = manifest_api.SuiteManifestStore.create(runtime_plan)
                with _preflight_patches(runtime_plan):
                    with self.assertRaises(manifest_api.SuitePreflightError) as caught:
                        manifest_api.preflight_suite(runtime_plan, runtime_store)
                self.assertEqual(runtime_store.manifest["suite_status"], "blocked")
                self.assertTrue(any(error["scope"] == "payload" for error in caught.exception.errors))

    def test_execution_remains_disabled_by_default(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_plan = _approved_plan(root)
            source_store = manifest_api.SuiteManifestStore.create(source_plan)
            _successful_preflight(source_plan, source_store)
            approved_input = json.loads(source_store.manifest_path.read_text(encoding="utf-8"))
            suite_root, session_base, output_roots, run_ids = _fresh_destinations(root)
            with (
                patch.object(orchestration, "preflight_suite", side_effect=_fake_preflight),
                patch.object(orchestration, "build_prepared_shared_evaluation", side_effect=lambda **kw: _fake_handoff(kw["strategy_id"], source_plan)),
            ):
                prepared = orchestration.prepare_evaluation_suite_from_manifest(
                    approved_input,
                    suite_id="fresh_runtime_suite",
                    suite_root=suite_root,
                    session_output_base=session_base,
                    strategy_output_roots=output_roots,
                    run_ids=run_ids,
                    traffic_group_calculator=SimpleNamespace(calculate=lambda *_: None),
                )
            with self.assertRaises(orchestration.SuiteExecutionDisabled):
                orchestration.execute_evaluation_suite(prepared)


if __name__ == "__main__":
    unittest.main()
