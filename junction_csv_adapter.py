"""Adapter for junction-based hourly traffic CSV datasets (e.g., DateTime, Junction, Vehicles, ID)."""

import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REQUIRED_COLUMNS = {"DateTime", "Junction", "Vehicles", "ID"}
DQN_REQUIRED_FEATURES = ("carFlows", "carSpeeds", "truckFlows", "truckSpeeds", "occupancy", "halting")


def is_junction_csv(df: pd.DataFrame) -> bool:
    """Return True if DataFrame matches the junction-based traffic CSV schema."""
    return REQUIRED_COLUMNS.issubset(set(df.columns))


def is_junction_csv_file(csv_path: str) -> bool:
    """Return True if the CSV file header matches the junction-based traffic CSV schema."""
    if not os.path.isfile(csv_path) or not csv_path.lower().endswith(".csv"):
        return False
    header = pd.read_csv(csv_path, nrows=0)
    return is_junction_csv(header)


def load_and_adapt_junction_csv(csv_path: str) -> pd.DataFrame:
    """Load junction CSV, map DateTime/Junction/Vehicles, and preserve hourly sampling."""
    df = pd.read_csv(csv_path)
    if not is_junction_csv(df):
        missing = sorted(REQUIRED_COLUMNS - set(df.columns))
        raise ValueError(f"Incompatible junction CSV; missing columns: {missing}")

    adapted = pd.DataFrame({
        "timestamp": pd.to_datetime(df["DateTime"]),
        "location": df["Junction"],
        "vehicle_count": pd.to_numeric(df["Vehicles"], errors="coerce"),
        "record_id": df["ID"],
    })
    adapted["hour_of_day"] = adapted["timestamp"].dt.hour
    return adapted


def check_dqn_compatibility(adapted_df: pd.DataFrame) -> tuple[bool, str]:
    """Safely reject Stability-Aware DQN evaluation when required state features are absent."""
    missing = [col for col in DQN_REQUIRED_FEATURES if col not in adapted_df.columns]
    if missing:
        reason = (
            "Stability-Aware DQN evaluation rejected safely: required state features "
            f"unavailable ({', '.join(missing)}). Missing features are not fabricated."
        )
        return False, reason
    return True, "Compatible"


def analyze_hourly_traffic_volume(adapted_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute hourly traffic-volume statistics grouped by junction and by junction+hour."""
    by_junction = (
        adapted_df.groupby("location", as_index=False)["vehicle_count"]
        .agg(records="count", total_vehicles="sum", mean_vehicles="mean", max_vehicles="max", min_vehicles="min")
        .sort_values("location")
    )
    by_junction_hour = (
        adapted_df.groupby(["location", "hour_of_day"], as_index=False)["vehicle_count"]
        .agg(records="count", mean_vehicles="mean", max_vehicles="max")
        .sort_values(["location", "hour_of_day"])
    )
    return by_junction, by_junction_hour


def run_junction_csv_pipeline(csv_path: str, output_dir: str) -> dict:
    """Run traffic-volume analysis, generate CSV summaries & graph, and safely reject DQN."""
    os.makedirs(output_dir, exist_ok=True)
    adapted = load_and_adapt_junction_csv(csv_path)
    dqn_ok, dqn_reason = check_dqn_compatibility(adapted)
    by_junction, by_junction_hour = analyze_hourly_traffic_volume(adapted)

    j_csv = os.path.join(output_dir, "junction_volume_summary.csv")
    jh_csv = os.path.join(output_dir, "junction_hourly_volume_profile.csv")
    plot_png = os.path.join(output_dir, "junction_hourly_volume_profile.png")

    by_junction.to_csv(j_csv, index=False)
    by_junction_hour.to_csv(jh_csv, index=False)

    fig, ax = plt.subplots(figsize=(9, 4.5))
    for loc, grp in by_junction_hour.groupby("location"):
        ax.plot(grp["hour_of_day"], grp["mean_vehicles"], marker="o", label=f"Junction {loc}")
    ax.set_title("Mean Hourly Vehicle Volume by Junction")
    ax.set_xlabel("Hour of Day")
    ax.set_ylabel("Mean Vehicles")
    ax.set_xticks(range(0, 24, 2))
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(plot_png, dpi=150)
    plt.close(fig)

    return {
        "rows": len(adapted),
        "dqn_compatible": dqn_ok,
        "dqn_rejection_reason": dqn_reason,
        "summary_csv": j_csv,
        "hourly_csv": jh_csv,
        "plot_png": plot_png,
        "by_junction": by_junction,
    }
