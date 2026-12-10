"""Mock-only tests for validated eight-controller Markdown reports."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import evaluation_suite_report as report_api
from evaluation_suite_aggregator import aggregate_evaluation_suite
from test_evaluation_suite_aggregator import _fixture, _read_csv_rows, _write_csv
from evaluation_event_sinks import HOURLY_COLUMNS, INTERVAL_COLUMNS


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _prepared_complete_suite(root: Path):
    manifest_path, manifest, source_paths = _fixture(root)
    network_file_path = root / "network.xml"
    network_file_path.write_text("mock network provenance input", encoding="utf-8")
    manifest["network_config"]["network_file"] = str(network_file_path.resolve())
    manifest["simulation_input_provenance"].append({
        "path": str(network_file_path.resolve()),
        "sha256": _sha(network_file_path),
    })
    source_paths.append(network_file_path)
    manifest["dataset_source_identity"] = {
        "source_files": [{"path": str(root / "source.csv"), "sha256": "c" * 64}],
        "identity_algorithm": "DatasetRegistry.identify_dataset",
    }
    scores = {
        "original": 100.0,
        "improved": 99.0,
        "stability_aware": 98.0,
        "adaptive_congestion": 97.0,
        "fixed_vsl_60": 101.0,
        "fixed_vsl_80": 96.0,
        "fixed_vsl_100": 95.0,
        "fixed_vsl_120": 94.0,
    }
    for record in manifest["strategies"]:
        sid = record["strategy_id"]
        result_dir = Path(record["output_root"]) / "evaluation_results_v1"
        interval_path = result_dir / "interval_observations.csv"
        intervals = _read_csv_rows(interval_path)
        for row in intervals:
            row["completed_mean_speed_kmh"] = scores[sid]
        _write_csv(interval_path, INTERVAL_COLUMNS, intervals)

        hourly_path = result_dir / "hourly_summary.csv"
        hourly = _read_csv_rows(hourly_path)
        for row in hourly:
            row["mean_speed_kmh"] = scores[sid]
        _write_csv(hourly_path, HOURLY_COLUMNS, hourly)

        summary_path = result_dir / "strategy_summary.json"
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        summary["mean_speed_kmh"] = scores[sid]
        summary_path.write_text(json.dumps(summary, sort_keys=True), encoding="utf-8")
        record["result_summary"] = summary
    manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    output_dir = aggregate_evaluation_suite(manifest_path)
    source_paths.extend(output_dir / name for name in (
        "comparison.csv", "metrics.csv", "action_distribution.csv"
    ))
    return manifest_path, output_dir, source_paths


class EvaluationSuiteReportTests(unittest.TestCase):
    def test_report_has_dqn_and_overall_speed_leaders_and_all_sections(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, output_dir, _ = _prepared_complete_suite(Path(temp))
            report_path = report_api.generate_evaluation_suite_report(manifest_path)
            content = report_path.read_text(encoding="utf-8")
            self.assertEqual(report_path, output_dir / "final_report.md")
            self.assertIn("Original DQN** at 100.000 km/h", content)
            self.assertIn("Fixed VSL 60** at 101.000 km/h", content)
            self.assertIn("## Experiment overview", content)
            self.assertIn("## Eight-controller comparison", content)
            self.assertIn("## Traffic-performance results", content)
            self.assertIn("## DQN comparison", content)
            self.assertIn("## Fixed-VSL comparison", content)
            self.assertIn("## VSL action distributions", content)
            self.assertIn("## Completeness and limitations", content)
            self.assertIn("## Conclusion", content)
            self.assertIn("28815", content)
            self.assertIn("86400 seconds", content)

    def test_incomplete_suite_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, output_dir, _ = _prepared_complete_suite(Path(temp))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["suite_status"] = "failed"
            manifest["suite_complete"] = False
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaises(report_api.EvaluationSuiteReportError):
                report_api.generate_evaluation_suite_report(manifest_path)
            self.assertFalse((output_dir / "final_report.md").exists())

    def test_suite_with_missing_controller_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, output_dir, _ = _prepared_complete_suite(Path(temp))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["strategies"] = manifest["strategies"][:-1]
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(report_api.EvaluationSuiteReportError, "exactly once"):
                report_api.generate_evaluation_suite_report(manifest_path)
            self.assertFalse((output_dir / "final_report.md").exists())

    def test_invalid_comparison_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, output_dir, _ = _prepared_complete_suite(Path(temp))
            (output_dir / "comparison.csv").write_text("strategy_id,wrong\n", encoding="utf-8")
            with self.assertRaisesRegex(report_api.EvaluationSuiteReportError, "comparison.csv"):
                report_api.generate_evaluation_suite_report(manifest_path)
            self.assertFalse((output_dir / "final_report.md").exists())

    def test_missing_action_distribution_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, output_dir, _ = _prepared_complete_suite(Path(temp))
            (output_dir / "action_distribution.csv").unlink()
            with self.assertRaisesRegex(report_api.EvaluationSuiteReportError, "action_distribution.csv"):
                report_api.generate_evaluation_suite_report(manifest_path)

    def test_reward_is_not_used_for_cross_family_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, _, _ = _prepared_complete_suite(Path(temp))
            content = report_api.generate_evaluation_suite_report(manifest_path).read_text(encoding="utf-8")
            dqn_section = content.split("## DQN comparison", 1)[1].split("## Fixed-VSL comparison", 1)[0]
            self.assertIn("highest mean vehicle speed", dqn_section)
            self.assertIn("rewards are not used for cross-family ranking", dqn_section)

    def test_unavailable_metrics_are_explicit_and_no_safety_or_significance_claims(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, _, _ = _prepared_complete_suite(Path(temp))
            content = report_api.generate_evaluation_suite_report(manifest_path).read_text(encoding="utf-8")
            self.assertIn("scalar total/average traffic-flow metric is unavailable", content)
            self.assertIn("Safety outcomes", content)
            self.assertIn("Statistical significance is not assessed", content)
            self.assertIn("No controller is described as safer", content)

    def test_existing_report_collision_is_rejected_without_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, output_dir, _ = _prepared_complete_suite(Path(temp))
            report_path = output_dir / "final_report.md"
            report_path.write_text("preserve", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                report_api.generate_evaluation_suite_report(manifest_path)
            self.assertEqual(report_path.read_text(encoding="utf-8"), "preserve")

    def test_report_publication_does_not_modify_source_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest_path, _, source_paths = _prepared_complete_suite(Path(temp))
            before = {path: _sha(path) for path in source_paths}
            report_api.generate_evaluation_suite_report(manifest_path)
            self.assertEqual(before, {path: _sha(path) for path in source_paths})
            self.assertEqual(len({Path(p).name for p in source_paths if Path(p).name == "suite_manifest.json"}), 1)


if __name__ == "__main__":
    unittest.main()
