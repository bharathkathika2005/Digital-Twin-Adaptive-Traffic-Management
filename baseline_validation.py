import pandas as pd
import numpy as np
import glob
import os
import matplotlib.pyplot as plt

from sklearn.metrics import mean_absolute_error
from sklearn.metrics import mean_squared_error
from sklearn.metrics import r2_score


files = sorted(glob.glob("Results/cF*.xlsx"))

all_data = []

for file in files:
    df = pd.read_excel(file)

    hour = os.path.basename(file).replace("cF", "").replace(".xlsx", "")
    df["source_file"] = hour

    all_data.append(df)

data = pd.concat(all_data, ignore_index=True)

print("Total hourly files:", len(files))
print("Total records:", len(data))
print()


pairs = []

for col in data.columns:
    if col.endswith("_ref"):
        sim_col = col.replace("_ref", "")

        if sim_col in data.columns:
            pairs.append((col, sim_col))


results = []

for ref_col, sim_col in pairs:

    ref = data[ref_col]
    sim = data[sim_col]

    mae = mean_absolute_error(ref, sim)

    rmse = np.sqrt(
        mean_squared_error(ref, sim)
    )

    nonzero = ref != 0

    if nonzero.sum() > 0:
        mape = np.mean(
            np.abs(
                (ref[nonzero] - sim[nonzero])
                / ref[nonzero]
            )
        ) * 100
    else:
        mape = np.nan

    r2 = r2_score(ref, sim)

    results.append({
        "Signal": sim_col,
        "MAE": mae,
        "RMSE": rmse,
        "MAPE (%)": mape,
        "R2": r2
    })


metrics = pd.DataFrame(results)

print(metrics.to_string(index=False))

metrics.to_csv(
    "Results/baseline_metrics.csv",
    index=False
)

data.to_csv(
    "Results/baseline_all_24h.csv",
    index=False
)


for ref_col, sim_col in pairs:

    plt.figure(figsize=(12, 5))

    plt.plot(
        data[ref_col],
        label="Reference"
    )

    plt.plot(
        data[sim_col],
        label="Simulation"
    )

    plt.title(
        sim_col + " - Reference vs Simulation"
    )

    plt.xlabel("Minute")

    plt.ylabel("Traffic Flow")

    plt.legend()

    plt.tight_layout()

    filename = (
        "Results/"
        + sim_col
        + "_comparison.png"
    )

    plt.savefig(filename)

    plt.close()


print()
print("Baseline validation completed.")
print("Files created:")
print("Results/baseline_metrics.csv")
print("Results/baseline_all_24h.csv")
print("Results/*_comparison.png")