from pathlib import Path
import pandas as pd

REQUIRED_FIELDS = [
    "carFlows", "carSpeeds",
    "truckFlows", "truckSpeeds"
]

DETECTORS = [
    "X_0200_01", "X_0200_02", "X_0200_03",
    "X_0200_04", "X_0200_05", "X_0200_06",
    "X_0272_01", "X_0272_02", "X_0272_03",
    "X_0272_04", "X_0224_01", "X_0224_02",
    "X_0224_03", "X_0224_04"
]

DATASETS = [
    "workday_traffic.xlsx",
    "workday_traffic_new.xlsx"
]


def validate_dataset(file_path):

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(path)

    excel = pd.ExcelFile(path)
    report = {
        "Dataset": path.name,
        "Detectors": 0,
        "Missing detectors": [],
        "Rows correct": True,
        "Columns correct": True,
        "Blank cells": 0,
        "Invalid values": 0,
        "Negative values": 0,
        "Timestamps": 0
    }

    detector_sheets = [
        s for s in excel.sheet_names if s.startswith("X_")
    ]

    report["Detectors"] = len(detector_sheets)

    report["Missing detectors"] = [
        d for d in DETECTORS if d not in detector_sheets
    ]

    for detector in DETECTORS:

        if detector not in excel.sheet_names:
            continue

        df = pd.read_excel(path, sheet_name=detector)

        if len(df) != 1441:
            report["Rows correct"] = False

        if not all(field in df.columns for field in REQUIRED_FIELDS):
            report["Columns correct"] = False
            continue

        data = df[REQUIRED_FIELDS]

        report["Blank cells"] += int(data.isna().sum().sum())

        numeric = data.apply(pd.to_numeric, errors="coerce")

        report["Invalid values"] += int(
            numeric.isna().sum().sum()
            - data.isna().sum().sum()
        )

        report["Negative values"] += int(
            (numeric < 0).sum().sum()
        )

    if "timestamp" in excel.sheet_names:
        ts = pd.read_excel(path, sheet_name="timestamp")
        if "timestamp" in ts.columns:
            report["Timestamps"] = int(ts["timestamp"].count())

    report["Status"] = (
        "PASS"
        if report["Detectors"] == 14
        and not report["Missing detectors"]
        and report["Rows correct"]
        and report["Columns correct"]
        and report["Blank cells"] == 0
        and report["Invalid values"] == 0
        and report["Negative values"] == 0
        and report["Timestamps"] == 24
        else "FAIL"
    )

    return report


if __name__ == "__main__":

    results = []

    for dataset in DATASETS:
        results.append(validate_dataset(dataset))

    result_df = pd.DataFrame(results)

    print("\nDATASET VALIDATION RESULTS")
    print(result_df.to_string(index=False))

    result_df.to_csv(
        "dataset_validation_summary.csv",
        index=False
    )

    print("\nValidation summary saved.")