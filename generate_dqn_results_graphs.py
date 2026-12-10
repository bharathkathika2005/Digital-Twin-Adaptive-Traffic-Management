import pandas as pd
import matplotlib.pyplot as plt

files = {
    "DQN Seed 42": "dqn_evaluation_batch_seed42_log.csv",
    "DQN Seed 21": "dqn_evaluation_batch_seed21_log.csv",
    "DQN Seed 123": "dqn_evaluation_batch_seed123_log.csv",
    "Fixed 60": "fixed_vsl_60_seed42_log.csv",
    "Fixed 80": "fixed_vsl_80_seed42_log.csv",
    "Fixed 100": "fixed_vsl_100_seed42_log.csv",
    "Fixed 120": "fixed_vsl_120_seed42_log.csv"
}

data = {}

for name, filename in files.items():
    df = pd.read_csv(filename)
    df["run_id"] = (df["time"].diff() < 0).cumsum()
    data[name] = [group.reset_index(drop=True)
                  for _, group in df.groupby("run_id")]

common_runs = min(len(groups) for groups in data.values())

matched_counts = []

for hour in range(common_runs):
    matched_counts.append(
        min(len(data[name][hour]) for name in files)
    )

results = []

for name in files:
    matched = pd.concat([
        data[name][hour].iloc[:matched_counts[hour]]
        for hour in range(common_runs)
    ], ignore_index=True)

    reward = (
        1
        - (matched["avg_speed"] - 90).abs() / 90
        - 0.7 * (matched["avg_vehicles"] / 10).clip(upper=1)
    )

    results.append({
        "Controller": name,
        "Average Speed": matched["avg_speed"].mean(),
        "Average Vehicles": matched["avg_vehicles"].mean(),
        "Average Reward": reward.mean()
    })

summary = pd.DataFrame(results)

print("\nMatched-record results:")
print(summary.round(4).to_string(index=False))

metrics = [
    ("Average Reward", "Average Reward", "graph_average_reward.png"),
    ("Average Speed", "Average Speed (km/h)", "graph_average_speed.png"),
    ("Average Vehicles", "Average Vehicles", "graph_average_vehicles.png")
]

for column, ylabel, filename in metrics:
    plt.figure(figsize=(10, 6))
    plt.bar(summary["Controller"], summary[column])
    plt.xlabel("Controller")
    plt.ylabel(ylabel)
    plt.title(ylabel + " Comparison")
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.savefig(filename, dpi=300)
    plt.close()

seeds = {
    "Seed 42": "dqn_evaluation_batch_seed42_log.csv",
    "Seed 21": "dqn_evaluation_batch_seed21_log.csv",
    "Seed 123": "dqn_evaluation_batch_seed123_log.csv"
}

actions = [60, 80, 100, 120]
action_data = {}

for seed, filename in seeds.items():
    df = pd.read_csv(filename)
    counts = pd.to_numeric(df["vsl"]).value_counts()
    percentages = counts.reindex(actions, fill_value=0) / len(df) * 100
    action_data[seed] = percentages

action_summary = pd.DataFrame(action_data, index=actions)

plt.figure(figsize=(9, 6))
action_summary.plot(kind="bar", figsize=(9, 6))
plt.xlabel("VSL Action (km/h)")
plt.ylabel("Percentage of Decisions (%)")
plt.title("DQN VSL Action Distribution Across Seeds")
plt.xticks(rotation=0)
plt.legend(title="Training Seed")
plt.tight_layout()
plt.savefig("graph_vsl_action_distribution.png", dpi=300)
plt.close()

print("\nAll four graphs generated successfully.")
print("1. graph_average_reward.png")
print("2. graph_average_speed.png")
print("3. graph_average_vehicles.png")
print("4. graph_vsl_action_distribution.png")
