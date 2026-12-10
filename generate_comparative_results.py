"""
Consolidate 8-strategy 24-hour evaluation results, calculate common reward metrics,
generate comparative tables and high-resolution publication graphs.
"""

import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['font.size'] = 11
plt.rcParams['axes.titlesize'] = 13
plt.rcParams['axes.labelsize'] = 12
plt.rcParams['figure.dpi'] = 300

SUITE_ROOT = Path(r"C:\Users\bhara\AppData\Local\Temp\f51_preflight_00fa9dd91e1d")
DELIVERABLES_DIR = Path(r"C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\final_deliverables")
DELIVERABLES_DIR.mkdir(parents=True, exist_ok=True)
GRAPHS_DIR = DELIVERABLES_DIR / "graphs"
GRAPHS_DIR.mkdir(parents=True, exist_ok=True)

CANONICAL_ORDER = [
    "original",
    "improved",
    "stability_aware",
    "adaptive_congestion",
    "fixed_vsl_60",
    "fixed_vsl_80",
    "fixed_vsl_100",
    "fixed_vsl_120",
]

STRATEGY_DISPLAY_NAMES = {
    "original": "Original DQN (Reward v2)",
    "improved": "Improved Double-DQN",
    "stability_aware": "Stability-Aware DQN",
    "adaptive_congestion": "Adaptive-Congestion DQN",
    "fixed_vsl_60": "Fixed VSL 60 km/h",
    "fixed_vsl_80": "Fixed VSL 80 km/h",
    "fixed_vsl_100": "Fixed VSL 100 km/h",
    "fixed_vsl_120": "Fixed VSL 120 km/h (No Control)",
}

STRATEGY_COLORS = {
    "original": "#1f77b4",          # blue
    "improved": "#2ca02c",          # green
    "stability_aware": "#ff7f0e",   # orange
    "adaptive_congestion": "#9467bd", # purple
    "fixed_vsl_60": "#8c564b",      # brown
    "fixed_vsl_80": "#e377c2",      # pink
    "fixed_vsl_100": "#7f7f7f",     # gray
    "fixed_vsl_120": "#d62728",     # red
}

# The established common reward function (reward_v2 contract from simulation_config.json):
# r = 1.0 - abs(speed_kmh - 90.0) / 90.0 - 0.7 * min(vehicle_count / 10.0, 1.0)
def calculate_common_reward(speed_kmh, vehicle_count):
    speed_penalty = np.abs(speed_kmh - 90.0) / 90.0
    congestion_penalty = 0.7 * np.minimum(vehicle_count / 10.0, 1.0)
    return 1.0 - speed_penalty - congestion_penalty


def main():
    print("=== CONSOLIDATING 8-STRATEGY 24-HOUR EVALUATION RESULTS ===")
    manifest_path = SUITE_ROOT / "suite_manifest.json"
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    session_outputs = SUITE_ROOT / "session_outputs"

    strategy_data = {}
    time_series_data = {}

    for strat_id in CANONICAL_ORDER:
        res_dirs = list(session_outputs.glob(f"*{strat_id}*/{manifest['suite_id']}_{strat_id}/evaluation_results_v1"))
        if not res_dirs:
            res_dirs = list(session_outputs.glob(f"**/{manifest['suite_id']}_{strat_id}/evaluation_results_v1"))
        res_dir = res_dirs[0]

        df_h = pd.read_csv(res_dir / "hourly_summary.csv")
        df_d = pd.read_csv(res_dir / "decision_events.csv")
        df_i = pd.read_csv(res_dir / "interval_observations.csv")
        with open(res_dir / "strategy_summary.json", "r", encoding="utf-8") as jf:
            sj = json.load(jf)

        # Compute common reward on every 60s interval
        df_i["common_reward"] = calculate_common_reward(
            df_i["completed_mean_speed_kmh"], df_i["completed_vehicle_count"]
        )
        df_i["cumulative_common_reward"] = df_i["common_reward"].cumsum()

        # Action distribution
        actions = df_i["applied_vsl_kmh"].value_counts().to_dict()
        action_dist = {str(k): int(v) for k, v in actions.items()}

        mean_speed = float(df_i["completed_mean_speed_kmh"].mean())
        std_speed = float(df_i["completed_mean_speed_kmh"].std())
        mean_veh = float(df_i["completed_vehicle_count"].mean())
        std_veh = float(df_i["completed_vehicle_count"].std())
        mean_occ = float(df_i["completed_occupancy_raw"].mean())
        mean_halt = float(df_i["interval_average_halting"].mean())
        max_halt = float(df_i["interval_maximum_halting"].max())
        mean_rew = float(df_i["common_reward"].mean())
        total_rew = float(df_i["common_reward"].sum())
        action_changes = int(sj.get("action_change_count", 0))

        strategy_data[strat_id] = {
            "strategy_id": strat_id,
            "display_name": STRATEGY_DISPLAY_NAMES[strat_id],
            "type": "DQN Variant" if "fixed" not in strat_id else "Fixed Baseline",
            "completed_hours": len(df_h),
            "completed_intervals": len(df_i),
            "completed_steps": int(df_h["completed_simulation_steps"].sum()),
            "mean_speed_kmh": round(mean_speed, 2),
            "std_speed_kmh": round(std_speed, 2),
            "mean_vehicles": round(mean_veh, 2),
            "std_vehicles": round(std_veh, 2),
            "mean_occupancy": round(mean_occ, 4),
            "mean_halting": round(mean_halt, 2),
            "max_halting": round(max_halt, 2),
            "mean_common_reward": round(mean_rew, 4),
            "total_common_reward": round(total_rew, 2),
            "vsl_action_switches": action_changes,
            "vsl_action_distribution": action_dist,
        }

        time_series_data[strat_id] = {
            "minute": df_i["minute_index"] + df_i["hour_index"] * 60,
            "speed": df_i["completed_mean_speed_kmh"],
            "vehicles": df_i["completed_vehicle_count"],
            "occupancy": df_i["completed_occupancy_raw"],
            "halting": df_i["interval_average_halting"],
            "common_reward": df_i["common_reward"],
            "cumulative_reward": df_i["cumulative_common_reward"],
            "applied_vsl": df_i["applied_vsl_kmh"],
        }

    # Generate ranking dataframe
    df_metrics = pd.DataFrame(list(strategy_data.values()))

    # Ranking logic:
    # Use min method for tied ranks so the top tier is Rank 1
    df_metrics["rank_by_reward"] = df_metrics["mean_common_reward"].rank(ascending=False, method="min").astype(int)
    df_metrics["rank_by_speed"] = df_metrics["mean_speed_kmh"].rank(ascending=False, method="min").astype(int)
    df_metrics["rank_by_density"] = df_metrics["mean_vehicles"].rank(ascending=True, method="min").astype(int)
    df_metrics["overall_rank"] = df_metrics["mean_common_reward"].rank(ascending=False, method="min").astype(int)

    # Save CSVs
    comparative_csv_path = DELIVERABLES_DIR / "comparative_evaluation_results.csv"
    df_metrics.to_csv(comparative_csv_path, index=False)
    print(f"Saved: {comparative_csv_path}")

    ranking_df = df_metrics.sort_values("overall_rank")[
        ["overall_rank", "display_name", "type", "mean_speed_kmh", "mean_vehicles", "mean_occupancy", "mean_common_reward", "total_common_reward", "vsl_action_switches"]
    ]
    ranking_csv_path = DELIVERABLES_DIR / "controller_ranking.csv"
    ranking_df.to_csv(ranking_csv_path, index=False)
    print(f"Saved: {ranking_csv_path}")

    # Generate Publication Graphs
    print("\n=== GENERATING PUBLICATION COMPARISON GRAPHS ===")
    
    # Graph 1: Average Speed Comparison
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.bar(
        [STRATEGY_DISPLAY_NAMES[s] for s in CANONICAL_ORDER],
        [strategy_data[s]["mean_speed_kmh"] for s in CANONICAL_ORDER],
        color=[STRATEGY_COLORS[s] for s in CANONICAL_ORDER],
        yerr=[strategy_data[s]["std_speed_kmh"] for s in CANONICAL_ORDER],
        capsize=5,
        alpha=0.88,
        edgecolor="black",
        linewidth=1,
    )
    ax.set_ylabel("Mean Speed (km/h)")
    ax.set_title("24-Hour Mean Vehicle Speed Comparison Across Strategies", pad=15, fontweight="bold")
    ax.set_xticklabels([STRATEGY_DISPLAY_NAMES[s] for s in CANONICAL_ORDER], rotation=35, ha="right")
    for bar in bars:
        height = bar.get_height()
        ax.annotate(f"{height:.1f}",
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 4), textcoords="offset points",
                    ha="center", va="bottom", fontsize=10, fontweight="bold")
    plt.tight_layout()
    graph1_path = GRAPHS_DIR / "graph_mean_speed_comparison.png"
    fig.savefig(graph1_path)
    plt.close(fig)
    print(f"Saved: {graph1_path}")

    # Graph 2: Vehicle Density Comparison
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.bar(
        [STRATEGY_DISPLAY_NAMES[s] for s in CANONICAL_ORDER],
        [strategy_data[s]["mean_vehicles"] for s in CANONICAL_ORDER],
        color=[STRATEGY_COLORS[s] for s in CANONICAL_ORDER],
        yerr=[strategy_data[s]["std_vehicles"] for s in CANONICAL_ORDER],
        capsize=5,
        alpha=0.88,
        edgecolor="black",
        linewidth=1,
    )
    ax.set_ylabel("Mean Vehicle Count (Edge N_ES149)")
    ax.set_title("24-Hour Mean Vehicle Accumulation (Density) Comparison", pad=15, fontweight="bold")
    ax.set_xticklabels([STRATEGY_DISPLAY_NAMES[s] for s in CANONICAL_ORDER], rotation=35, ha="right")
    for bar in bars:
        height = bar.get_height()
        ax.annotate(f"{height:.2f}",
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 4), textcoords="offset points",
                    ha="center", va="bottom", fontsize=10, fontweight="bold")
    plt.tight_layout()
    graph2_path = GRAPHS_DIR / "graph_mean_vehicles_comparison.png"
    fig.savefig(graph2_path)
    plt.close(fig)
    print(f"Saved: {graph2_path}")

    # Graph 3: Occupancy & Halting Comparison
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
    ax1.bar(
        [s.replace("fixed_vsl_", "VSL-").replace("adaptive_congestion", "Adaptive").replace("stability_aware", "Stability") for s in CANONICAL_ORDER],
        [strategy_data[s]["mean_occupancy"] * 100 for s in CANONICAL_ORDER],
        color=[STRATEGY_COLORS[s] for s in CANONICAL_ORDER],
        alpha=0.88, edgecolor="black"
    )
    ax1.set_ylabel("Mean Occupancy (%)")
    ax1.set_title("Mean Occupancy on Control Edge", fontweight="bold")
    ax1.tick_params(axis="x", rotation=45)

    ax2.bar(
        [s.replace("fixed_vsl_", "VSL-").replace("adaptive_congestion", "Adaptive").replace("stability_aware", "Stability") for s in CANONICAL_ORDER],
        [strategy_data[s]["mean_halting"] for s in CANONICAL_ORDER],
        color=[STRATEGY_COLORS[s] for s in CANONICAL_ORDER],
        alpha=0.88, edgecolor="black"
    )
    ax2.set_ylabel("Mean Halting Vehicles")
    ax2.set_title("Mean Halting Vehicles on Control Edge", fontweight="bold")
    ax2.tick_params(axis="x", rotation=45)
    plt.tight_layout()
    graph3_path = GRAPHS_DIR / "graph_occupancy_halting_comparison.png"
    fig.savefig(graph3_path)
    plt.close(fig)
    print(f"Saved: {graph3_path}")

    # Graph 4: Common Reward Comparison
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.bar(
        [STRATEGY_DISPLAY_NAMES[s] for s in CANONICAL_ORDER],
        [strategy_data[s]["mean_common_reward"] for s in CANONICAL_ORDER],
        color=[STRATEGY_COLORS[s] for s in CANONICAL_ORDER],
        alpha=0.88,
        edgecolor="black",
        linewidth=1,
    )
    ax.axhline(0, color="gray", linestyle="--", linewidth=0.8)
    ax.set_ylabel("Mean Common Reward (r = 1 - |v-90|/90 - 0.7*min(N/10, 1))")
    ax.set_title("Common Reward Comparison Across All 8 Strategies", pad=15, fontweight="bold")
    ax.set_xticklabels([STRATEGY_DISPLAY_NAMES[s] for s in CANONICAL_ORDER], rotation=35, ha="right")
    for bar in bars:
        height = bar.get_height()
        va = "bottom" if height >= 0 else "top"
        ax.annotate(f"{height:.3f}",
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 4 if height >= 0 else -12), textcoords="offset points",
                    ha="center", va=va, fontsize=10, fontweight="bold")
    plt.tight_layout()
    graph4_path = GRAPHS_DIR / "graph_common_reward_comparison.png"
    fig.savefig(graph4_path)
    plt.close(fig)
    print(f"Saved: {graph4_path}")

    # Graph 5: Cumulative Reward Over 24 Hours Time Series
    fig, ax = plt.subplots(figsize=(12, 6))
    for s in CANONICAL_ORDER:
        hours = np.array(time_series_data[s]["minute"]) / 60.0
        ax.plot(
            hours,
            time_series_data[s]["cumulative_reward"],
            label=STRATEGY_DISPLAY_NAMES[s],
            color=STRATEGY_COLORS[s],
            linewidth=2 if "improved" in s or "120" in s else 1.5,
            linestyle="--" if "fixed" in s else "-",
            alpha=0.9
        )
    ax.set_xlabel("Simulation Time (Hours)")
    ax.set_ylabel("Cumulative Common Reward")
    ax.set_title("24-Hour Cumulative Reward Trajectory", pad=15, fontweight="bold")
    ax.set_xlim(0, 24)
    ax.legend(loc="upper left", frameon=True, fontsize=9)
    plt.tight_layout()
    graph5_path = GRAPHS_DIR / "graph_cumulative_reward_trajectory.png"
    fig.savefig(graph5_path)
    plt.close(fig)
    print(f"Saved: {graph5_path}")

    # Graph 6: 24-Hour Speed Time Series (Smoothed 1-Hour Rolling Mean)
    fig, ax = plt.subplots(figsize=(12, 6))
    for s in ["improved", "stability_aware", "original", "fixed_vsl_120", "fixed_vsl_60"]:
        hours = np.array(time_series_data[s]["minute"]) / 60.0
        smooth_speed = pd.Series(time_series_data[s]["speed"]).rolling(30, min_periods=1).mean()
        ax.plot(
            hours,
            smooth_speed,
            label=STRATEGY_DISPLAY_NAMES[s],
            color=STRATEGY_COLORS[s],
            linewidth=2 if s == "improved" else 1.5,
            linestyle="--" if "fixed" in s else "-",
            alpha=0.9
        )
    ax.set_xlabel("Simulation Time (Hours)")
    ax.set_ylabel("Vehicle Speed (km/h) [30-min Rolling Mean]")
    ax.set_title("Speed Profile Across 24 Simulated Hours on Control Edge N_ES149", pad=15, fontweight="bold")
    ax.set_xlim(0, 24)
    ax.legend(loc="lower right", frameon=True, fontsize=10)
    plt.tight_layout()
    graph6_path = GRAPHS_DIR / "graph_speed_profile_time_series.png"
    fig.savefig(graph6_path)
    plt.close(fig)
    print(f"Saved: {graph6_path}")

    # Graph 7: VSL Action Distribution for DQN Controllers
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    axes = axes.flatten()
    dqn_strats = ["original", "improved", "stability_aware", "adaptive_congestion"]
    vsl_labels = ["60 km/h", "80 km/h", "100 km/h", "120 km/h"]
    vsl_keys = [60, 80, 100, 120]
    
    for idx, s in enumerate(dqn_strats):
        ax = axes[idx]
        counts = [strategy_data[s]["vsl_action_distribution"].get(str(k), strategy_data[s]["vsl_action_distribution"].get(k, 0)) for k in vsl_keys]
        bars = ax.bar(vsl_labels, counts, color="#2b5c8f", alpha=0.85, edgecolor="black")
        ax.set_title(f"{STRATEGY_DISPLAY_NAMES[s]}\nSwitches: {strategy_data[s]['vsl_action_switches']}", fontweight="bold")
        ax.set_ylabel("Interval Count (out of 1440)")
        ax.set_ylim(0, 1550)
        for bar in bars:
            h = bar.get_height()
            if h > 0:
                ax.annotate(f"{h}\n({h/1440*100:.1f}%)",
                            xy=(bar.get_x() + bar.get_width() / 2, h),
                            xytext=(0, 3), textcoords="offset points",
                            ha="center", va="bottom", fontsize=9)

    plt.suptitle("VSL Action Distributions for DQN Controller Variants", fontsize=15, fontweight="bold", y=0.98)
    plt.tight_layout()
    graph7_path = GRAPHS_DIR / "graph_vsl_action_distributions.png"
    fig.savefig(graph7_path)
    plt.close(fig)
    print(f"Saved: {graph7_path}")

    print("\nAll comparative data, tables, and 7 publication graphs successfully generated!")


if __name__ == "__main__":
    main()
