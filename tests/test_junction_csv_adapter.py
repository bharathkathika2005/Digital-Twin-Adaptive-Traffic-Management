import os
import sys
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import junction_csv_adapter as jca


def test_junction_csv_detection_and_adaptation(tmp_path):
    csv_file = tmp_path / "sample_traffic.csv"
    csv_file.write_text(
        "DateTime,Junction,Vehicles,ID\n"
        "2015-11-01 00:00:00,1,15,20151101001\n"
        "2015-11-01 01:00:00,1,13,20151101011\n"
        "2015-11-01 00:00:00,2,8,20151101002\n",
        encoding="utf-8",
    )
    assert jca.is_junction_csv_file(str(csv_file)) is True

    adapted = jca.load_and_adapt_junction_csv(str(csv_file))
    assert list(adapted.columns) == ["timestamp", "location", "vehicle_count", "record_id", "hour_of_day"]
    assert len(adapted) == 3

    ok, reason = jca.check_dqn_compatibility(adapted)
    assert ok is False
    assert "carFlows" in reason and "occupancy" in reason


def test_junction_csv_pipeline_outputs(tmp_path):
    csv_file = tmp_path / "sample_traffic.csv"
    csv_file.write_text(
        "DateTime,Junction,Vehicles,ID\n"
        "2015-11-01 00:00:00,1,15,20151101001\n"
        "2015-11-01 01:00:00,1,25,20151101011\n"
        "2015-11-01 00:00:00,2,10,20151101002\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    res = jca.run_junction_csv_pipeline(str(csv_file), str(out_dir))
    assert res["dqn_compatible"] is False
    assert os.path.isfile(res["summary_csv"])
    assert os.path.isfile(res["hourly_csv"])
    assert os.path.isfile(res["plot_png"])
