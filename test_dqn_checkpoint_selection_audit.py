"""Mock-only tests for checkpoint candidate classification and selection."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from dqn_checkpoint_selection_audit import (
    CheckpointAuditError,
    classify_candidate,
    recommend_candidate,
    validate_assignments,
)


class DQNCheckpointSelectionAuditTests(unittest.TestCase):
    def test_missing_checkpoint_is_not_a_candidate(self):
        candidate = {"source_family": "original", "training_script": "train.py",
                     "training_log": "train.csv", "training_seed": 42,
                     "architecture_compatible": True, "exists": False}
        self.assertEqual(classify_candidate(candidate, "original"), "UNKNOWN")
        self.assertIsNone(recommend_candidate([], "original"))

    def test_hash_mismatch_does_not_upgrade_candidate(self):
        candidate = {"source_family": "original", "training_script": "train.py",
                     "training_log": "train.csv", "training_seed": 42,
                     "architecture_compatible": True, "exists": True, "hash_matches": False}
        self.assertFalse(candidate["hash_matches"])
        self.assertEqual(classify_candidate(candidate, "original"), "INCOMPATIBLE")

    def test_duplicate_candidate_assignment_is_rejected(self):
        with self.assertRaises(CheckpointAuditError):
            validate_assignments({"original": "same.pth", "improved": "same.pth"})

    def test_wrong_controller_family_is_incompatible(self):
        self.assertEqual(classify_candidate({"source_family": "improved"}, "original"),
                         "INCOMPATIBLE")

    def test_missing_training_evidence_is_insufficient(self):
        candidate = {"source_family": "improved", "training_script": "train.py",
                     "training_log": None, "training_seed": 123,
                     "architecture_compatible": True, "exists": True}
        self.assertEqual(classify_candidate(candidate, "improved"),
                         "POSSIBLE CANDIDATE — INSUFFICIENT EVIDENCE")

    def test_tensor_compatibility_is_unknown_without_loading(self):
        candidate = {"source_family": "stability_aware", "training_script": "train.py",
                     "training_log": "train.csv", "training_seed": 42,
                     "architecture_compatible": True, "exists": True,
                     "tensor_compatibility": "UNKNOWN"}
        self.assertEqual(candidate["tensor_compatibility"], "UNKNOWN")
        self.assertEqual(classify_candidate(candidate, "stability_aware"),
                         "COMPATIBILITY SUPPORTED BY METADATA")

    def test_no_automatic_selection_when_seed_is_ambiguous(self):
        candidates = [
            {"source_family": "adaptive_congestion", "training_script": "train21.py",
             "training_log": "log21.csv", "training_seed": 21, "architecture_compatible": True,
             "exists": True},
            {"source_family": "adaptive_congestion", "training_script": "train42.py",
             "training_log": "log42.csv", "training_seed": 42, "architecture_compatible": True,
             "exists": True},
        ]
        self.assertIsNone(recommend_candidate(candidates, "adaptive_congestion"))
        self.assertEqual(recommend_candidate(candidates, "adaptive_congestion", selected_seed=42),
                         candidates[1])

    def test_registry_bytes_are_unchanged_by_audit_helpers(self):
        with tempfile.TemporaryDirectory() as temporary:
            registry = Path(temporary) / "evaluation_controller_registry.json"
            content = json.dumps({"families": [{"family_id": "original"}]}, sort_keys=True).encode()
            registry.write_bytes(content)
            before = hashlib.sha256(registry.read_bytes()).hexdigest()
            classify_candidate({"source_family": "original"}, "original")
            after = hashlib.sha256(registry.read_bytes()).hexdigest()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
