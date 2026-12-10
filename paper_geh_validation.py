import pandas as pd
import glob
import os
import numpy as np

files = sorted(glob.glob("Results/cF*.xlsx"))

signals = [
    ("East", "f_E_out_ref", "f_E_out"),
    ("North", "f_N_out_ref", "f_N_out"),
    ("South", "f_S_out_ref", "f_S_out")
]

results = []

print("\nDT-GM PAPER-STYLE HOURLY GEH VALIDATION")
print("=" * 70)

for file in files:

    df = pd.read_excel(file)

    filename = os.path.basename(file)

    hour = int(
        filename
        .replace("cF2022-03-24-", "")
        .replace(".xlsx", "")
        .split("-")[0]
    )

    print(f"\nHour: {hour:02d}")

    for name, ref_col, sim_col in signals:

        observed = df[ref_col].mean()
        simulated = df[sim_col].mean()

        if observed + simulated == 0:
            geh = 0.0
        else:
            geh = np.sqrt(
                2 * (simulated - observed) ** 2
                / (simulated + observed)
            )

        results.append({
            "Hour": hour,
            "Direction": name,
            "Observed_veh_h": observed,
            "Simulated_veh_h": simulated,
            "GEH": geh
        })

        print(
            f"{name:8s} "
            f"Observed={observed:8.2f} "
            f"Simulated={simulated:8.2f} "
            f"GEH={geh:.2f}"
        )


result_df = pd.DataFrame(results)

result_df = result_df.sort_values(
    ["Direction", "Hour"]
)

result_df.to_csv(
    "Results/paper_hourly_geh_corrected.csv",
    index=False
)

print("\n" + "=" * 70)

for name in ["East", "North", "South"]:

    temp = result_df[
        result_df["Direction"] == name
    ].sort_values("Hour")

    print(f"\n{name} Outflow")
    print("-" * 40)

    for _, row in temp.iterrows():

        print(
            f"Hour {int(row['Hour']):02d}: "
            f"GEH = {row['GEH']:.2f}"
        )

    print(
        "GEH < 5:",
        f"{(temp['GEH'] < 5).mean() * 100:.2f}%"
    )

print("\nSaved:")
print("Results/paper_hourly_geh_corrected.csv")