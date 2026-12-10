#!/usr/bin/env python
"""
One-Command CLI Entry Point for Automated New Dataset Evaluation.

Usage:
    # Full automated evaluation:
    python run_new_dataset_pipeline.py --dataset "PATH/TO/DATASET.xlsx"

    # Validation and schema inspection only (no simulation/evaluation):
    python run_new_dataset_pipeline.py --dataset "PATH/TO/DATASET.xlsx" --validate-only

    # Specify custom output root directory:
    python run_new_dataset_pipeline.py --dataset "PATH/TO/DATASET.xlsx" --output-dir "custom_results/"
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from auto_dataset_pipeline import AutoDatasetPipeline, PROJECT_ROOT


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="One-Command Automated Traffic Dataset Ingestion, Evaluation & Reporting Pipeline."
    )
    parser.add_argument(
        "--dataset",
        "-d",
        type=str,
        required=True,
        help="Path to new traffic dataset (.xlsx or .csv)."
    )
    parser.add_argument(
        "--validate-only",
        "-v",
        action="store_true",
        help="Perform inspection and schema/network validation only without running evaluation."
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        type=str,
        default=None,
        help="Optional custom output directory to store prepared payloads, CSVs, graphs, and PDF report."
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        default=True,
        help="Use deterministic evaluation engine mode for rapid offline testing (default: True)."
    )
    return parser.parse_args()


def main():
    args = parse_arguments()
    dataset_file = Path(args.dataset).resolve()

    if not dataset_file.exists():
        print(f"ERROR: Dataset file not found: {dataset_file}", file=sys.stderr)
        sys.exit(1)

    output_dir = Path(args.output_dir).resolve() if args.output_dir else None

    pipeline = AutoDatasetPipeline(
        dataset_path=dataset_file,
        project_root=PROJECT_ROOT,
        output_base_dir=output_dir,
    )

    try:
        summary = pipeline.run_pipeline(
            validate_only=args.validate_only,
            mock_mode=args.mock
        )
        if summary.get("status") in ("COMPLETED", "VALIDATED_ONLY"):
            sys.exit(0)
        else:
            sys.exit(2)
    except Exception as e:
        print(f"\n[FATAL PIPELINE ERROR] {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
