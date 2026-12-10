import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run_pipeline as rp


def test_cli_junction_csv_routing_and_caching(tmp_path):
    csv_file = tmp_path / "junction.csv"
    csv_file.write_text(
        "DateTime,Junction,Vehicles,ID\n"
        "2015-11-01 00:00:00,1,15,20151101001\n"
        "2015-11-01 01:00:00,1,20,20151101011\n",
        encoding="utf-8",
    )
    args = rp.parse_arguments(["--dataset", str(csv_file)])
    res1 = rp.run_generic_cli(args, base_dir=tmp_path)
    assert res1["status"] == "COMPLETED_VOLUME_ANALYSIS_DQN_SKIPPED"
    assert res1["adapter"] == "junction_csv_adapter"
    assert res1["cached"] is False
    assert os.path.isfile(res1["outputs"]["summary_csv"])

    res2 = rp.run_generic_cli(args, base_dir=tmp_path)
    assert res2["cached"] is True


def test_cli_geneva_dry_run(tmp_path):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    d1 = os.path.join(root, "workday_traffic.xlsx")
    args = rp.parse_arguments(["--dataset", d1, "--dry-run"])
    res = rp.run_generic_cli(args, base_dir=tmp_path)
    assert res["status"] == "DRY_RUN_VALIDATED"


def test_cli_incompatible_format(tmp_path):
    bad = tmp_path / "bad.txt"
    bad.write_text("hello", encoding="utf-8")
    args = rp.parse_arguments(["--dataset", str(bad)])
    with pytest.raises(ValueError, match="Unsupported dataset format"):
        rp.run_generic_cli(args, base_dir=tmp_path)
