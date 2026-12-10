import os
import pandas as pd
import matplotlib.pyplot as plt

files = {
    "Fixed 60": "fixed_vsl_60_seed42_log.csv",
    "Fixed 80": "fixed_vsl_80_seed42_log.csv",
    "Fixed 100": "fixed_vsl_100_seed42_log.csv",
    "Fixed 120": "fixed_vsl_120_seed42_log.csv",
    "DQN": "dqn_evaluation_seed42_log.csv"
}

data = {}

for name, file in files.items():
    data[name] = pd.read_csv(file)

os.makedirs("results_graphs", exist_ok=True)

summary = []

for name, df in data.items():
    summary.append([
        name,
        len(df),
        df["avg_speed"].mean(),
        df["avg_vehicles"].mean(),
        df["reward"].mean()
    ])

summary_df = pd.DataFrame(
    summary,
    columns=[
        "Controller",
        "Rows",
        "Average Speed",
        "Average Vehicles",
        "Average Reward"
    ]
)

summary_df.to_csv(
    "results_graphs/controller_comparison_summary.csv",
    index=False
)

print("\nFINAL CONTROLLER COMPARISON")
print(summary_df.to_string(index=False))


# =========================================================
# GRAPH 1 - Average Speed
# =========================================================

plt.figure(figsize=(9, 6))

plt.bar(
    summary_df["Controller"],
    summary_df["Average Speed"]
)

plt.xlabel("Controller")
plt.ylabel("Average Speed (km/h)")
plt.title("Average Speed Comparison")
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()

plt.savefig(
    "results_graphs/01_average_speed_comparison.png",
    dpi=300
)

plt.close()


# =========================================================
# GRAPH 2 - Average Vehicles
# =========================================================

plt.figure(figsize=(9, 6))

plt.bar(
    summary_df["Controller"],
    summary_df["Average Vehicles"]
)

plt.xlabel("Controller")
plt.ylabel("Average Vehicles")
plt.title("Average Vehicle Count Comparison")
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()

plt.savefig(
    "results_graphs/02_average_vehicles_comparison.png",
    dpi=300
)

plt.close()


# =========================================================
# GRAPH 3 - Average Reward
# =========================================================

plt.figure(figsize=(9, 6))

plt.bar(
    summary_df["Controller"],
    summary_df["Average Reward"]
)

plt.xlabel("Controller")
plt.ylabel("Average Reward")
plt.title("Average Reward Comparison")
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()

plt.savefig(
    "results_graphs/03_average_reward_comparison.png",
    dpi=300
)

plt.close()


# =========================================================
# GRAPH 4 - Speed Over Time
# =========================================================

plt.figure(figsize=(12, 6))

for name, df in data.items():
    plt.plot(
        range(len(df)),
        df["avg_speed"],
        label=name,
        linewidth=1
    )

plt.xlabel("Decision Interval")
plt.ylabel("Average Speed (km/h)")
plt.title("Average Speed Over Simulation")
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()

plt.savefig(
    "results_graphs/04_speed_over_time.png",
    dpi=300
)

plt.close()


# =========================================================
# GRAPH 5 - Vehicle Count Over Time
# =========================================================

plt.figure(figsize=(12, 6))

for name, df in data.items():
    plt.plot(
        range(len(df)),
        df["avg_vehicles"],
        label=name,
        linewidth=1
    )

plt.xlabel("Decision Interval")
plt.ylabel("Average Vehicles")
plt.title("Average Vehicle Count Over Simulation")
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()

plt.savefig(
    "results_graphs/05_vehicles_over_time.png",
    dpi=300
)

plt.close()


# =========================================================
# GRAPH 6 - Reward Over Time
# =========================================================

plt.figure(figsize=(12, 6))

for name, df in data.items():
    plt.plot(
        range(len(df)),
        df["reward"],
        label=name,
        linewidth=1
    )

plt.xlabel("Decision Interval")
plt.ylabel("Reward")
plt.title("Reward Over Simulation")
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()

plt.savefig(
    "results_graphs/06_reward_over_time.png",
    dpi=300
)

plt.close()


# =========================================================
# GRAPH 7 - DQN Action Distribution
# =========================================================

dqn = data["DQN"]

action_counts = (
    dqn["vsl"]
    .value_counts()
    .reindex([60, 80, 100, 120], fill_value=0)
)

plt.figure(figsize=(8, 6))

plt.bar(
    action_counts.index.astype(str),
    action_counts.values
)

plt.xlabel("Selected VSL (km/h)")
plt.ylabel("Number of Decisions")
plt.title("DQN Action Distribution")
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()

plt.savefig(
    "results_graphs/07_dqn_action_distribution.png",
    dpi=300
)

plt.close()


# =========================================================
# CHECK DQN VS FIXED 120
# =========================================================

fixed120 = data["Fixed 120"]

speed_difference = (
    dqn["avg_speed"].reset_index(drop=True)
    - fixed120["avg_speed"].reset_index(drop=True)
).abs().max()

vehicle_difference = (
    dqn["avg_vehicles"].reset_index(drop=True)
    - fixed120["avg_vehicles"].reset_index(drop=True)
).abs().max()

reward_difference = (
    dqn["reward"].reset_index(drop=True)
    - fixed120["reward"].reset_index(drop=True)
).abs().max()

print("\nDQN VS FIXED 120")
print("Maximum speed difference:", speed_difference)
print("Maximum vehicle difference:", vehicle_difference)
print("Maximum reward difference:", reward_difference)

print("\nGraphs saved in results_graphs folder.")