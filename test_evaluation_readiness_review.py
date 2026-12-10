"""Synthetic-only tests for the read-only F11 readiness review helpers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from evaluation_readiness_review import (
    EXPECTED_STRATEGY_IDS,
    ReadinessReviewError,
    assess_readiness,
    validate_checkpoint,
    validate_controller_ids,
    validate_demand_selection,
    validate_output_roots,
    validate_payload_evidence,
    validate_schedule,
    validate_sumo_inputs,
)


class EvaluationReadinessReviewTests(unittest.TestCase):
    def test_missing_dqn_checkpoint_blocks(self):
        result = validate_checkpoint(None, None, base_dir=".")
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["configured"])

    def test_checkpoint_hash_mismatch_blocks_without_loading(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "synthetic.pth"
            path.write_bytes(b"fixture bytes; never deserialized")
            result = validate_checkpoint(path, "0" * 64, base_dir=temporary)
        self.assertTrue(result["exists"])
        self.assertFalse(result["hash_matches"])
        self.assertEqual(result["status"], "BLOCKED")

    def test_invalid_prepared_payload_provenance_blocks(self):
        result = validate_payload_evidence(schema_valid=True, provenance_matches=False,
                                           detector_count=14, records_per_detector=[1441],
                                           reporting_label_count=24)
        self.assertEqual(result["status"], "BLOCKED")

    def test_missing_and_ambiguous_demand_selection_block(self):
        self.assertEqual(validate_demand_selection(None, 1)["status"], "NOT VERIFIED")
        self.assertEqual(validate_demand_selection({"mode": "original", "path": "flow.xml"}, 2)["status"], "BLOCKED")

    def test_missing_sumo_input_blocks(self):
        with tempfile.TemporaryDirectory() as temporary:
            missing = Path(temporary) / "absent.net.xml"
            result = validate_sumo_inputs([missing])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["missing"], [str(missing)])

    def test_duplicate_and_missing_controller_ids_block(self):
        with self.assertRaises(ReadinessReviewError):
            validate_controller_ids(list(EXPECTED_STRATEGY_IDS[:-1]) + ["fixed_vsl_100"])
        with self.assertRaises(ReadinessReviewError):
            validate_controller_ids(list(EXPECTED_STRATEGY_IDS[:-1]))

    def test_incorrect_production_schedule_blocks(self):
        wrong = {"hours": 1, "decision_interval_seconds": 60, "step_length_seconds": 0.25,
                 "demand_interval_count": 3, "steps_per_interval": 240,
                 "total_steps": 720, "duration_seconds": 180}
        self.assertEqual(validate_schedule(wrong)["status"], "BLOCKED")

    def test_existing_output_root_collision_blocks(self):
        with tempfile.TemporaryDirectory() as temporary:
            suite = Path(temporary) / "suite"
            suite.mkdir()
            existing = suite / "fixed_vsl_60"
            existing.mkdir()
            result = validate_output_roots([existing], suite)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(result["existing_paths"])

    def test_disabled_execution_gate_is_not_ready_for_execution(self):
        result = assess_readiness({"controllers_status": "READY", "dataset_status": "READY",
                                   "demand_status": "READY", "suite_status": "READY",
                                   "execution_gate_status": "BLOCKED"})
        self.assertEqual(result["verdict"], "NOT READY FOR EVALUATION")
        self.assertTrue(any("execution authorization" in item.lower() for item in result["blockers"]))

    def test_overall_readiness_blocked_when_critical_prerequisite_missing(self):
        result = assess_readiness({"controllers_status": "BLOCKED", "dataset_status": "READY",
                                   "demand_status": "READY", "suite_status": "READY",
                                   "execution_gate_status": "READY"})
        self.assertEqual(result["verdict"], "NOT READY FOR EVALUATION")


if __name__ == "__main__":
    unittest.main()
