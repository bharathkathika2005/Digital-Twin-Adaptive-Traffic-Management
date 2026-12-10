import pandas as pd
import shutil
import os

RAW_FILE = r"C:\Users\bhara\DTGM_Project\New_Traffic_Data\New_Traffic_Data\fedro_new_traffic_raw.csv"

ORIGINAL_EXCEL = "workday_traffic.xlsx"
NEW_EXCEL = "workday_traffic_new.xlsx"

SITE_MAP = {
    "CH:0200.01": "X_0200_01",
    "CH:0200.02": "X_0200_02",
    "CH:0200.03": "X_0200_03",
    "CH:0200.04": "X_0200_04",
    "CH:0200.05": "X_0200_05",
    "CH:0200.06": "X_0200_06",

    "CH:0224.01": "X_0224_01",
    "CH:0224.02": "X_0224_02",
    "CH:0224.03": "X_0224_03",
    "CH:0224.04": "X_0224_04",

    "CH:0272.01": "X_0272_01",
    "CH:0272.02": "X_0272_02",
    "CH:0272.03": "X_0272_03",
    "CH:0272.04": "X_0272_04"
}

print("Reading FEDRO raw data...")

df = pd.read_csv(RAW_FILE)

df["timestamp"] = pd.to_datetime(
    df["timestamp"],
    utc=True,
    errors="coerce"
)

numeric_columns = [
    "car_flow",
    "car_speed",
    "lorry_flow",
    "lorry_speed"
]

for column in numeric_columns:
    df[column] = pd.to_numeric(
        df[column],
        errors="coerce"
    )

df = df[
    df["site_id"].isin(SITE_MAP.keys())
].copy()

df = df.dropna(subset=["timestamp"])

df = df.sort_values([
    "timestamp",
    "site_id"
])

df = df.drop_duplicates(
    subset=["timestamp", "site_id"],
    keep="last"
)

# Start from first available measurement
start_time = df["timestamp"].min().floor("min")

# Original DT-GM workbook contains 1441 minute rows.
# Therefore create 00 ... 1440 inclusive.
full_times = pd.date_range(
    start=start_time,
    periods=1441,
    freq="1min",
    tz="UTC"
)

print("Start time :", start_time)
print("End time   :", full_times[-1])
print("Minutes    :", len(full_times))

# Copy the original workbook first.
# This preserves README, timestamp and workbook structure.
shutil.copyfile(
    ORIGINAL_EXCEL,
    NEW_EXCEL
)

with pd.ExcelWriter(
    NEW_EXCEL,
    engine="openpyxl",
    mode="a",
    if_sheet_exists="replace"
) as writer:

    for site_id, sheet_name in SITE_MAP.items():

        print(
            "Creating",
            sheet_name,
            "from",
            site_id
        )

        site = df[
            df["site_id"] == site_id
        ].copy()

        site = site.set_index("timestamp")

        site = site.reindex(full_times)

        # -------- FLOWS --------

        site["car_flow"] = (
            site["car_flow"]
            .interpolate(
                method="linear",
                limit_direction="both"
            )
            .fillna(0)
        )

        site["lorry_flow"] = (
            site["lorry_flow"]
            .interpolate(
                method="linear",
                limit_direction="both"
            )
            .fillna(0)
        )

        # -------- SPEEDS --------

        site["car_speed"] = (
            site["car_speed"]
            .interpolate(
                method="linear",
                limit_direction="both"
            )
        )

        site["lorry_speed"] = (
            site["lorry_speed"]
            .interpolate(
                method="linear",
                limit_direction="both"
            )
        )

        # Original workbook uses speed = 0
        # when corresponding flow = 0.
        site.loc[
            site["car_flow"] <= 0,
            "car_speed"
        ] = 0

        site.loc[
            site["lorry_flow"] <= 0,
            "lorry_speed"
        ] = 0

        # Remaining missing speeds
        site["car_speed"] = (
            site["car_speed"].fillna(0)
        )

        site["lorry_speed"] = (
            site["lorry_speed"].fillna(0)
        )

        output = pd.DataFrame({
            "carFlows": site["car_flow"].values,
            "carSpeeds": site["car_speed"].values,
            "truckFlows": site["lorry_flow"].values,
            "truckSpeeds": site["lorry_speed"].values
        })

        output.to_excel(
            writer,
            sheet_name=sheet_name,
            index=False
        )

print()
print("================================")
print("NEW DT-GM DATASET CREATED")
print("================================")
print("File:", NEW_EXCEL)
print("Rows per counter: 1441")
print("Counters:", len(SITE_MAP))
print("Data start:", start_time)
print("Data end:", full_times[-1])