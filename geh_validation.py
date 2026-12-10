import pandas as pd
import numpy as np

data = pd.read_csv("Results/baseline_all_24h.csv")

pairs = []

for col in data.columns:
    if col.endswith("_ref"):
        sim_col = col.replace("_ref", "")

        if sim_col in data.columns:
            pairs.append((col, sim_col))

results = []

for ref_col, sim_col in pairs:

    ref = data[ref_col].astype(float)
    sim = data[sim_col].astype(float)

    denominator = ref + sim

    geh = np.where(
        denominator > 0,
        np.sqrt(2 * (sim - ref) ** 2 / denominator),
        0
    )

    below_5 = np.mean(geh < 5) * 100
    below_10 = np.mean(geh < 10) * 100
    mean_geh = np.mean(geh)
    max_geh = np.max(geh)

    results.append({
        "Signal": sim_col,
        "Mean_GEH": mean_geh,
        "Max_GEH": max_geh,
        "GEH_below_5_percent": below_5,
        "GEH_below_10_percent": below_10
    })

results_df = pd.DataFrame(results)

print(results_df.to_string(index=False))

results_df.to_csv(
    "Results/geh_validation.csv",
    index=False
)

print()
print("GEH validation completed.")
print("Saved: Results/geh_validation.csv")