"""
Safe 60-Second Live SUMO-GUI Demonstration for DT-GM Scenario-II.

Runs a 60-simulated-second (240 steps at 0.25s) live SUMO-GUI playback on the
Geneva Motorway Scenario-II network with the pre-trained Stability-Aware DQN
controller in inference-only mode (no training, no 24-hour run).
All outputs are written strictly inside DEMO_60SEC/output/.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch

DEMO_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DEMO_DIR.parent
OUTPUT_DIR = DEMO_DIR / "output"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if "SUMO_HOME" not in os.environ:
    os.environ["SUMO_HOME"] = r"C:\Program Files (x86)\Eclipse\Sumo"

SUMO_TOOLS = Path(os.environ["SUMO_HOME"]) / "tools"
if str(SUMO_TOOLS) not in sys.path:
    sys.path.append(str(SUMO_TOOLS))

import traci  # noqa: E402
from dqn_agent_stability_aware import DQNAgent  # noqa: E402

SUMO_GUI_EXE = Path(r"C:\Program Files (x86)\Eclipse\Sumo\bin\sumo-gui.exe")
SUMOCFG_PATH = PROJECT_ROOT / "DT_GM_workday_dynamic_flow.sumocfg"
VIEW_SETTINGS_PATH = PROJECT_ROOT / "in" / "gui" / "view_relative_speed.view.xml"
CHECKPOINT_PATH = PROJECT_ROOT / "dqn_vsl_stability_aware_model_seed42.pth"

CONTROLLED_EDGE = "N_ES149"
ACTION_MAP_KMH = [60, 80, 100, 120]
STEP_LENGTH = 0.25
MAX_SIM_SECONDS = 60.0
GUI_DELAY_MS = 30


def compute_common_reward(speed_kmh: float, vehicles: float) -> float:
    return 1.0 - abs(speed_kmh - 90.0) / 90.0 - 0.7 * min(vehicles / 10.0, 1.0)


def build_sumo_gui_cmd(duration_s: float = MAX_SIM_SECONDS) -> list[str]:
    cmd = [
        str(SUMO_GUI_EXE),
        "-c", str(SUMOCFG_PATH),
        "--step-length", str(STEP_LENGTH),
        "--end", str(int(duration_s)),
        "--delay", str(GUI_DELAY_MS),
        "--start",
        "--quit-on-end",
    ]
    if VIEW_SETTINGS_PATH.is_file():
        cmd.extend(["--gui-settings-file", str(VIEW_SETTINGS_PATH)])
    return cmd


def select_vsl_action(policy, state_vec: np.ndarray) -> int:
    with torch.no_grad():
        tensor_state = torch.tensor(state_vec, dtype=torch.float32).unsqueeze(0)
        q_values = policy(tensor_state)
        action_idx = int(torch.argmax(q_values, dim=1).item())
    return ACTION_MAP_KMH[action_idx]


def save_outputs(timeseries: list[dict], actions: list[dict]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    ts_csv = OUTPUT_DIR / "demo_60sec_timeseries.csv"
    with open(ts_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["sim_time_s", "speed_kmh", "vehicles", "occupancy", "halting", "vsl_kmh", "common_reward"],
        )
        writer.writeheader()
        writer.writerows(timeseries)

    act_csv = OUTPUT_DIR / "demo_60sec_vsl_actions.csv"
    with open(act_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["sim_time_s", "vehicles", "speed_kmh", "occupancy", "halting", "chosen_vsl_kmh"],
        )
        writer.writeheader()
        writer.writerows(actions)

    avg_speed = float(np.mean([r["speed_kmh"] for r in timeseries])) if timeseries else 0.0
    avg_veh = float(np.mean([r["vehicles"] for r in timeseries])) if timeseries else 0.0
    avg_occ = float(np.mean([r["occupancy"] for r in timeseries])) if timeseries else 0.0
    avg_halt = float(np.mean([r["halting"] for r in timeseries])) if timeseries else 0.0
    mean_rew = float(np.mean([r["common_reward"] for r in timeseries])) if timeseries else 0.0
    applied_vsl = actions[0]["chosen_vsl_kmh"] if actions else 100

    sum_csv = OUTPUT_DIR / "demo_60sec_summary.csv"
    with open(sum_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "duration_sim_s",
                "controlled_edge",
                "controller",
                "applied_vsl_kmh",
                "avg_speed_kmh",
                "avg_vehicles",
                "avg_occupancy",
                "avg_halting",
                "mean_common_reward",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "duration_sim_s": MAX_SIM_SECONDS,
            "controlled_edge": CONTROLLED_EDGE,
            "controller": "Stability-Aware DQN (seed42, inference-only)",
            "applied_vsl_kmh": applied_vsl,
            "avg_speed_kmh": round(avg_speed, 2),
            "avg_vehicles": round(avg_veh, 2),
            "avg_occupancy": round(avg_occ, 4),
            "avg_halting": round(avg_halt, 2),
            "mean_common_reward": round(mean_rew, 4),
        })

    # Plot
    times = [r["sim_time_s"] for r in timeseries]
    speeds = [r["speed_kmh"] for r in timeseries]
    rewards = [r["common_reward"] for r in timeseries]
    vsls = [r["vsl_kmh"] for r in timeseries]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    ax1.plot(times, speeds, label="Mean Speed (km/h)", color="#1f77b4", linewidth=2)
    ax1.plot(times, vsls, label="Applied VSL (km/h)", color="#d62728", linestyle="--", linewidth=1.8)
    ax1.set_ylabel("Speed (km/h)")
    ax1.set_title("60-Second Live SUMO-GUI Demo (Edge N_ES149 — Stability-Aware DQN)")
    ax1.legend(loc="best")
    ax1.grid(True, alpha=0.3)

    ax2.plot(times, rewards, label="Common Reward", color="#2ca02c", linewidth=2)
    ax2.set_xlabel("Simulation Time (s)")
    ax2.set_ylabel("Common Reward")
    ax2.legend(loc="best")
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "demo_60sec_plot.png", dpi=150)
    plt.close(fig)


def run_demo(dry_run: bool = False, duration_s: float = MAX_SIM_SECONDS) -> None:
    print("=== DT-GM Live SUMO-GUI Demo ===")
    print(f"Project Root : {PROJECT_ROOT}")
    print(f"Output Dir   : {OUTPUT_DIR}")
    print(f"Checkpoint   : {CHECKPOINT_PATH.name}")
    print(f"SUMO Config  : {SUMOCFG_PATH.name}")
    print(f"Max Sim Time : {duration_s} s (inference-only, no training)")

    for req in (SUMOCFG_PATH, CHECKPOINT_PATH, SUMO_GUI_EXE):
        if not req.is_file():
            raise FileNotFoundError(f"Required file not found: {req}")

    agent = DQNAgent(state_size=4, action_size=len(ACTION_MAP_KMH))
    state_dict = torch.load(CHECKPOINT_PATH, map_location="cpu", weights_only=False)
    if isinstance(state_dict, dict) and "model_state_dict" in state_dict:
        state_dict = state_dict["model_state_dict"]
    agent.model.load_state_dict(state_dict)
    agent.model.eval()
    policy = agent.model
    sumo_cmd = build_sumo_gui_cmd(duration_s=duration_s)
    print(f"SUMO-GUI Cmd : {' '.join(sumo_cmd)}")

    if dry_run:
        print("[DRY RUN] Preflight, model loading, and command construction succeeded.")
        return

    timeseries: list[dict] = []
    actions: list[dict] = []
    current_vsl_kmh = 100
    decision_interval_steps = int(60.0 / STEP_LENGTH)

    try:
        traci.start(sumo_cmd)
        step = 0
        max_steps = int(duration_s / STEP_LENGTH)
        while step < max_steps and traci.simulation.getMinExpectedNumber() > 0:
            traci.simulationStep()
            sim_time = traci.simulation.getTime()

            veh_count = float(traci.edge.getLastStepVehicleNumber(CONTROLLED_EDGE))
            speed_ms = float(traci.edge.getLastStepMeanSpeed(CONTROLLED_EDGE))
            speed_kmh = speed_ms * 3.6
            occupancy = float(traci.edge.getLastStepOccupancy(CONTROLLED_EDGE))
            halting = float(traci.edge.getLastStepHaltingNumber(CONTROLLED_EDGE))

            if step % decision_interval_steps == 0:
                state_vec = np.array([veh_count, speed_kmh, occupancy, halting], dtype=np.float32)
                current_vsl_kmh = select_vsl_action(policy, state_vec)
                traci.edge.setMaxSpeed(CONTROLLED_EDGE, current_vsl_kmh / 3.6)
                actions.append({
                    "sim_time_s": round(sim_time, 2),
                    "vehicles": round(veh_count, 2),
                    "speed_kmh": round(speed_kmh, 2),
                    "occupancy": round(occupancy, 4),
                    "halting": round(halting, 2),
                    "chosen_vsl_kmh": current_vsl_kmh,
                })
                print(f"[t={sim_time:.2f}s] Applied VSL = {current_vsl_kmh} km/h on {CONTROLLED_EDGE}")

            reward = compute_common_reward(speed_kmh, veh_count)
            timeseries.append({
                "sim_time_s": round(sim_time, 2),
                "speed_kmh": round(speed_kmh, 2),
                "vehicles": round(veh_count, 2),
                "occupancy": round(occupancy, 4),
                "halting": round(halting, 2),
                "vsl_kmh": current_vsl_kmh,
                "common_reward": round(reward, 4),
            })
            step += 1
    finally:
        try:
            traci.close()
        except Exception:
            pass

    save_outputs(timeseries, actions)
    print(f"Demo complete! Outputs saved to: {OUTPUT_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Safe live SUMO-GUI demo (60s or 5-minute).")
    parser.add_argument("--dry-run", action="store_true", help="Verify setup without launching SUMO-GUI.")
    parser.add_argument("--duration", type=float, default=MAX_SIM_SECONDS, help="Simulated duration in seconds (default: 60; use 300 for 5 minutes).")
    args = parser.parse_args()
    run_demo(dry_run=args.dry_run, duration_s=args.duration)
