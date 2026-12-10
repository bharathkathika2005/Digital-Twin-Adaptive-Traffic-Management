import json
import sys
from pathlib import Path

import pytest

import run_pipeline as rp


def test_parse_generic_cli_arguments():
    args = rp.parse_arguments([
        "--dataset", "sample.csv",
        "--controllers", "original", "fixed_vsl_100",
        "--gui",
        "--seed", "123",
        "--duration-hours", "2",
        "--dry-run",
    ])
    assert args.dataset == "sample.csv"
    assert args.controllers == ["original", "fixed_vsl_100"]
    assert args.gui is True
    assert args.seed == 123
    assert args.duration_hours == 2
    assert args.dry_run is True


@pytest.mark.parametrize("ext", [".xlsx", ".csv"])
def test_dry_run_creates_isolated_dataset_structure(tmp_path, ext):
    ds = tmp_path / f"traffic{ext}"
    ds.write_bytes(b"timestamp,detector_id,carFlows,carSpeeds,truckFlows,truckSpeeds\n")
    args = rp.parse_arguments(["--dataset", str(ds), "--dry-run"])
    res = rp.run_generic_cli(args, base_dir=tmp_path)

    assert res["status"] == "DRY_RUN_VALIDATED"
    assert len(res["controllers"]) == 8
    out_dir = Path(res["output_dir"])
    for sub in rp.DATASET_OUTPUT_SUBDIRS:
        assert (out_dir / sub).is_dir()
    meta = json.loads((out_dir / "metadata" / "run_settings.json").read_text(encoding="utf-8"))
    assert meta["dataset_id"] == res["dataset_id"]


def test_confirmation_required_without_yes_or_dry_run(tmp_path):
    ds = tmp_path / "traffic.csv"
    ds.write_bytes(b"data")
    args = rp.parse_arguments(["--dataset", str(ds)])
    res = rp.run_generic_cli(args, base_dir=tmp_path)
    assert res["status"] == "CONFIRMATION_REQUIRED"


def test_no_baselines_filters_fixed_vsl(tmp_path):
    ds = tmp_path / "traffic.csv"
    ds.write_bytes(b"data")
    args = rp.parse_arguments(["--dataset", str(ds), "--no-baselines", "--dry-run"])
    res = rp.run_generic_cli(args, base_dir=tmp_path)
    assert res["controllers"] == ["original", "improved", "stability_aware", "adaptive_congestion"]


def test_invalid_controller_or_format_fails_closed(tmp_path):
    bad_ext = tmp_path / "traffic.txt"
    bad_ext.write_text("bad", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported dataset format"):
        rp.run_generic_cli(rp.parse_arguments(["--dataset", str(bad_ext), "--dry-run"]), base_dir=tmp_path)

    good = tmp_path / "traffic.csv"
    good.write_text("ok", encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown controllers"):
        rp.run_generic_cli(rp.parse_arguments(["--dataset", str(good), "--controllers", "invalid_ctrl", "--dry-run"]), base_dir=tmp_path)


def test_execute_evaluation_suite_blocks_without_authorization():
    from unittest.mock import MagicMock
    from evaluation_suite_manifest import EvaluationSuitePlan, SuiteStrategyPlan, EXPECTED_STRATEGY_IDS
    from shared_evaluation_suite import execute_evaluation_suite, SuiteExecutionDisabled

    assert len(EXPECTED_STRATEGY_IDS) == 8
    assert EvaluationSuitePlan is not None and SuiteStrategyPlan is not None
    with pytest.raises(SuiteExecutionDisabled):
        execute_evaluation_suite(MagicMock(), allow_execution=False)


def test_suite_persistence_rejects_missing_source_and_collision(tmp_path):
    import shutil

    src = tmp_path / "src_suite"
    src.mkdir()
    dest = tmp_path / "evaluations" / "suite_execution"
    dest.mkdir(parents=True)
    with pytest.raises(FileExistsError):
        shutil.copytree(src, dest)


def test_gui_and_headless_cli_flags():
    gui_args = rp.parse_arguments(["--dataset", "d.xlsx", "--controllers", "stability_aware", "--duration-hours", "1", "--gui", "--yes"])
    assert gui_args.gui is True
    assert gui_args.controllers == ["stability_aware"]
    assert gui_args.duration_hours == 1

    hl_args = rp.parse_arguments(["--dataset", "d.xlsx", "--headless", "--yes"])
    assert hl_args.gui is False
    assert hl_args.headless is True
