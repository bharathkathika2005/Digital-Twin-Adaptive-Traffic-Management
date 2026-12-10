"""Synthetic-only tests for strict operational manifest conversion."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import evaluation_suite_manifest as suite
from test_evaluation_suite_manifest import _plan


def _approved_manifest(root: Path):
    demand = {"mode": "original", "path": str(root / "flow.xml"), "sha256": "a" * 64}
    plan = _plan(root, demand=demand)
    doc = suite._manifest_from_plan(plan, Path(plan.suite_root))
    # SuiteManifestStore.create() serializes the plan fields; a successful
    # preflight then adds these provenance/hash records before the manifest is
    # eligible for operational conversion.
    doc["configuration_hashes"] = {
        "dataset_config_sha256": "1" * 64,
        "simulation_config_sha256": "2" * 64,
    }
    # Model the post-preflight payload record: hashes are lowercase SHA-256
    # values, and the duplicated config hashes agree with the top-level pins.
    doc["payload"].update({
        "sha256": "4" * 64,
        "dataset_id": "synthetic-test-dataset",
        "dataset_config_sha256": doc["configuration_hashes"]["dataset_config_sha256"],
        "simulation_config_sha256": doc["configuration_hashes"]["simulation_config_sha256"],
    })
    doc["dataset_source_identity"] = {"dataset_id": "synthetic-test-dataset", "source_sha256": "3" * 64}
    doc["effective_dataset_config"] = {"file_path": str(root / "synthetic_source.xlsx")}
    common = {"decision_status": "approved", "approver": "synthetic-test-only", "approval_date": "2026-01-01", "reference": "synthetic-fixture"}
    doc["approval_metadata"] = {
        "demand": {**common, "approved_configuration_sha256": demand["sha256"]},
        "checkpoints": {**common, "approved_assignments": {}},
        "seed_policy": {**common, "sumo_seed": 28815, "ramp_flow_solver_seed": 991,
                        "sumo_seed_reset_each_hour": True,
                        "ramp_flow_rng_independence_policy": suite.RAMP_FLOW_RNG_POLICY,
                        "replication_policy": {"mode": "single_paired_seed", "replication_count": 1}},
    }
    doc["seed_policy"] = {"sumo_seed_reset_each_hour": True,
                          "ramp_flow_rng_independence_policy": suite.RAMP_FLOW_RNG_POLICY,
                          "replication_policy": {"mode": "single_paired_seed", "replication_count": 1}}
    for item in doc["strategies"]:
        if item["strategy_id"] in suite.DQN_STRATEGY_IDS:
            item["checkpoint_path"] = str(plan.project_root / "fake" / f"{item['strategy_id']}.pth")
            item["checkpoint_sha256"] = ("b" if item["strategy_id"] == "original" else "c") * 64
            item["checkpoint_seed"] = 42
            doc["approval_metadata"]["checkpoints"]["approved_assignments"][item["strategy_id"]] = {
                "checkpoint_path": item["checkpoint_path"],
                "checkpoint_sha256": item["checkpoint_sha256"],
                "checkpoint_seed": item["checkpoint_seed"],
            }
    return doc


class OperationalManifestParserTests(unittest.TestCase):
    def test_converts_fully_approved_synthetic_manifest_without_side_effects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = _approved_manifest(root)
            plan = suite.evaluation_suite_plan_from_manifest(doc)
            self.assertIsInstance(plan, suite.EvaluationSuitePlan)
            self.assertEqual(tuple(x.strategy_id for x in plan.strategies), suite.EXPECTED_STRATEGY_IDS)
            self.assertEqual(plan.strategies[0].checkpoint_seed, 42)
            self.assertFalse((root / "suite").exists())

    def test_rejects_f51_candidate_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = {"schema_version": 1, "operational_manifest": False, "candidate": {}}
            with self.assertRaisesRegex(suite.SuiteManifestError, "Candidate-only"):
                suite.evaluation_suite_plan_from_manifest(candidate)

    def test_rejects_pending_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = _approved_manifest(Path(tmp))
            doc["approval_metadata"]["demand"]["decision_status"] = "pending"
            with self.assertRaisesRegex(suite.SuiteManifestError, "pending or not approved"):
                suite.evaluation_suite_plan_from_manifest(doc)

    def test_rejects_null_active_checkpoint_assignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = _approved_manifest(Path(tmp))
            doc["strategies"][0]["checkpoint_path"] = None
            with self.assertRaises(suite.SuiteManifestError):
                suite.evaluation_suite_plan_from_manifest(doc)

    def test_rejects_assignment_path_hash_or_seed_mismatch(self):
        for field, value in (("checkpoint_path", "wrong.pth"), ("checkpoint_sha256", "d" * 64), ("checkpoint_seed", 123)):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                doc = _approved_manifest(Path(tmp))
                doc["approval_metadata"]["checkpoints"]["approved_assignments"]["original"][field] = value
                with self.assertRaises(suite.SuiteManifestError):
                    suite.evaluation_suite_plan_from_manifest(doc)

    def test_rejects_demand_approval_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = _approved_manifest(Path(tmp))
            doc["approval_metadata"]["demand"]["approved_configuration_sha256"] = "d" * 64
            with self.assertRaisesRegex(suite.SuiteManifestError, "demand hash"):
                suite.evaluation_suite_plan_from_manifest(doc)

    def test_rejects_missing_or_duplicate_strategies(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = _approved_manifest(Path(tmp))
            doc["strategies"].pop()
            with self.assertRaises(suite.SuiteManifestError):
                suite.evaluation_suite_plan_from_manifest(doc)
        with tempfile.TemporaryDirectory() as tmp:
            doc = _approved_manifest(Path(tmp))
            doc["strategies"][1]["strategy_id"] = "original"
            with self.assertRaises(suite.SuiteManifestError):
                suite.evaluation_suite_plan_from_manifest(doc)

    def test_rejects_unsupported_version_and_unknown_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = _approved_manifest(Path(tmp))
            doc["schema_version"] = 2
            with self.assertRaisesRegex(suite.SuiteManifestError, "Unsupported"):
                suite.evaluation_suite_plan_from_manifest(doc)
        with tempfile.TemporaryDirectory() as tmp:
            doc = _approved_manifest(Path(tmp))
            doc["surprise"] = True
            with self.assertRaisesRegex(suite.SuiteManifestError, "unsupported fields"):
                suite.evaluation_suite_plan_from_manifest(doc)

    def test_rejects_invalid_reproducibility_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = _approved_manifest(Path(tmp))
            doc["seed_policy"]["sumo_seed_reset_each_hour"] = False
            with self.assertRaises(suite.SuiteManifestError):
                suite.evaluation_suite_plan_from_manifest(doc)

    def test_direct_plan_construction_remains_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = _plan(Path(tmp))
            self.assertIsInstance(plan, suite.EvaluationSuitePlan)


if __name__ == "__main__":
    unittest.main()
