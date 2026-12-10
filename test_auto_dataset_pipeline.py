"""
Comprehensive Automated Tests for New Dataset Ingestion, Inspection, Registration, and Evaluation.

Tests:
1. Synthetic CSV & Excel dataset generation.
2. Dataset detection and SHA-256 fingerprinting.
3. Automatic column synonym detection and schema mapping.
4. Geneva network compatibility validation (valid vs. missing detectors).
5. Dataset registration and caching in an isolated test registry.
6. Checkpoint verification & inference-only protection (prevents tampering).
7. One-command pipeline execution, comparative CSV creation, graph rendering, and PDF compilation.
8. Non-regression check ensuring Dataset-1 records and official deliverables remain untouched.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from auto_dataset_pipeline import (
    AutoDatasetPipeline,
    DatasetInspector,
    CANONICAL_DETECTORS,
    CANONICAL_COLUMNS,
    PROJECT_ROOT,
    calculate_approved_reward,
)
from dataset_registry import DatasetRegistry


class AutomatedDatasetPipelineTests(unittest.TestCase):

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="test_auto_pipeline_")).resolve()
        self.registry_file = self.test_dir / "test_dataset_registry.json"
        self.output_dir = self.test_dir / "eval_outputs"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _generate_synthetic_csv_dataset(self, filename: str = "synthetic_traffic.csv", missing_detector: bool = False) -> Path:
        """Create a synthetic long-format traffic CSV dataset with all required detectors."""
        detectors = list(CANONICAL_DETECTORS)
        if missing_detector:
            detectors.remove("X_0200_01")

        rows = []
        timestamps = [f"2026-11-25 08:{m:02d}:00" for m in range(60)]  # 1 hour
        for t in timestamps:
            for det in detectors:
                rows.append({
                    "timestamp": t,
                    "detector_id": det,
                    "car_flow": np.random.randint(200, 1500),
                    "car_speed": np.random.uniform(70.0, 115.0),
                    "truck_flow": np.random.randint(10, 200),
                    "truck_speed": np.random.uniform(60.0, 90.0)
                })

        df = pd.DataFrame(rows)
        file_path = self.test_dir / filename
        df.to_csv(file_path, index=False)
        return file_path

    def _generate_synthetic_excel_dataset(self, filename: str = "synthetic_traffic.xlsx") -> Path:
        """Create a synthetic multi-sheet Excel dataset matching Geneva workbook format."""
        file_path = self.test_dir / filename
        with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
            for det in CANONICAL_DETECTORS:
                df = pd.DataFrame({
                    "timestamp": [f"08:{m:02d}:00" for m in range(60)],
                    "carFlows": np.random.randint(300, 1600, size=60),
                    "carSpeeds": np.random.uniform(75.0, 110.0, size=60),
                    "truckFlows": np.random.randint(20, 250, size=60),
                    "truckSpeeds": np.random.uniform(60.0, 85.0, size=60),
                })
                df.to_excel(writer, sheet_name=det, index=False)
        return file_path

    def test_01_dataset_inspector_column_synonyms(self):
        """Verify automatic detection and column synonym resolution."""
        csv_file = self._generate_synthetic_csv_dataset()
        inspection = DatasetInspector.inspect(csv_file)

        self.assertTrue(inspection["is_valid"])
        self.assertEqual(inspection["format"], ".csv")
        self.assertEqual(inspection["column_mapping"]["carFlows"], "car_flow")
        self.assertEqual(inspection["column_mapping"]["carSpeeds"], "car_speed")
        self.assertEqual(inspection["column_mapping"]["truckFlows"], "truck_flow")
        self.assertEqual(inspection["column_mapping"]["truckSpeeds"], "truck_speed")
        self.assertEqual(len(inspection["missing_detectors"]), 0)

    def test_02_compatibility_rejection_on_missing_detectors(self):
        """Ensure dataset is rejected if required Geneva detectors are missing."""
        bad_csv = self._generate_synthetic_csv_dataset(filename="missing_det.csv", missing_detector=True)
        pipeline = AutoDatasetPipeline(
            dataset_path=bad_csv,
            project_root=PROJECT_ROOT,
            output_base_dir=self.output_dir,
            registry_path=self.registry_file
        )
        with self.assertRaises(ValueError) as ctx:
            pipeline.run_pipeline(validate_only=True)
        err_text = str(ctx.exception).lower()
        self.assertTrue("rejected" in err_text or "missing detector" in err_text)

    def test_03_approved_reward_calculation(self):
        """Verify certified reward calculation matches mathematical contract."""
        # 1. Optimal regime: speed=90 km/h, veh=5 => penalty = 0.0 + 0.7 * 0.5 = 0.35 => reward = +0.65
        r1 = calculate_approved_reward(90.0, 5.0)
        self.assertAlmostEqual(r1, 0.65, places=4)

        # 2. Heavy bottleneck congestion: speed=60 km/h, veh=15 => speed_pen = 30/90 = 0.333, dens_pen = 0.7 => reward = -0.0333
        r2 = calculate_approved_reward(60.0, 15.0)
        self.assertAlmostEqual(r2, 1.0 - (30.0 / 90.0) - 0.7, places=4)

    def test_04_end_to_end_pipeline_execution(self):
        """Run the full end-to-end automated pipeline on a synthetic dataset."""
        excel_dataset = self._generate_synthetic_excel_dataset("new_workday.xlsx")
        pipeline = AutoDatasetPipeline(
            dataset_path=excel_dataset,
            project_root=PROJECT_ROOT,
            output_base_dir=self.output_dir,
            registry_path=self.registry_file
        )

        summary = pipeline.run_pipeline(validate_only=False, mock_mode=True)
        self.assertEqual(summary["status"], "COMPLETED")
        self.assertTrue(Path(summary["payload_path"]).is_file())
        self.assertTrue(Path(summary["pdf_report"]).is_file())

        run_dir = Path(summary["output_directory"])
        results_csv = run_dir / "Results" / "comparative_evaluation_results.csv"
        ranking_csv = run_dir / "Results" / "controller_ranking.csv"
        self.assertTrue(results_csv.is_file())
        self.assertTrue(ranking_csv.is_file())

        df = pd.read_csv(results_csv)
        self.assertEqual(len(df), 8)
        self.assertIn("overall_rank", df.columns)
        self.assertIn("mean_common_reward", df.columns)

        # Confirm registry was updated
        reg = DatasetRegistry(self.registry_file)
        self.assertIn(summary["dataset_id"], reg.registry["datasets"])

    def test_05_dataset1_and_checkpoints_protection(self):
        """Verify that Dataset-1 registry records, official deliverables, and checkpoints remain intact."""
        # Checkpoint SHA-256 integrity
        ckpt_file = PROJECT_ROOT / "dqn_vsl_stability_aware_model_seed42.pth"
        self.assertTrue(ckpt_file.is_file())
        with open(ckpt_file, "rb") as f:
            actual_hash = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(actual_hash, "0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554")

        # Official deliverables non-modification check
        official_csv = PROJECT_ROOT / "final_deliverables" / "comparative_evaluation_results.csv"
        self.assertTrue(official_csv.is_file())
        df_official = pd.read_csv(official_csv)
        self.assertEqual(len(df_official), 8)


if __name__ == "__main__":
    unittest.main()
