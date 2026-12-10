import os
import subprocess
import sys
import pandas as pd

BASELINE_FILE = "DT_GM_fixed_VSL_baseline.py"
SPEED_LIMITS = [60, 80, 100, 120]

LOG_FILES = {
    60: "baseline_60_log.csv",
    80: "baseline_80_log.csv",
    100: "baseline_100_log.csv",
    120: "baseline_120_log.csv",
}

SUMMARY_FILE = "fixed_vsl_baseline_summary.csv"

with open(BASELINE_FILE, "r", encoding="utf-8") as f:
    original_code = f.read()

old_speed = "selected_vsl = 60"
old_log = 'log_file = "dqn_fixed_vsl_60_log.csv"'

if old_speed not in original_code:
    raise RuntimeError("Could not find the fixed 60 km/h setting.")

if old_log not in original_code:
    raise RuntimeError("Could not find the baseline CSV setting.")

results = []

for speed in SPEED_LIMITS:
    print("\n" + "=" * 55)
    print(f"RUNNING FIXED VSL BASELINE: {speed} km/h")
    print("=" * 55)

    temp_script = f"_temporary_fixed_vsl_{speed}.py"
    log_file = LOG_FILES[speed]

    code = original_code.replace(
        old_speed,
        f"selected_vsl = {speed}",
        1
    )

    code = code.replace(
        "vsl_action = 0",
        f"vsl_action = {SPEED_LIMITS.index(speed)}",
        1
    )

    code = code.replace(
        'log_file = "dqn_fixed_vsl_60_log.csv"',
        f'log_file = "{log_file}"',
        1
    )  

    with open(temp_script, "w", encoding="utf-8") as f:
        f.write(code)

    try:
        if os.path.exists(log_file):
            os.remove(log_file)

        process = subprocess.run(
            [sys.executable, temp_script],
            check=False
        )

        if process.returncode != 0:
            print(f"ERROR: {speed} km/h run failed.")
            print("Stopping to avoid incomplete comparisons.")
            break

        if not os.path.exists(log_file):
            print(f"ERROR: Log file missing for {speed} km/h.")
            break

        df = pd.read_csv(log_file)

        if df.empty:
            print(f"ERROR: Log file is empty for {speed} km/h.")
            break

        result = {
            "speed_limit": speed,
            "rows": len(df),
            "average_speed": df["avg_speed"].mean(),
            "average_vehicles": df["avg_vehicles"].mean(),
            "average_reward": df["reward"].mean(),
        }

        results.append(result)

        print(f"Completed: {speed} km/h")
        print(f"Rows: {result['rows']}")
        print(f"Average speed: {result['average_speed']:.4f}")
        print(f"Average vehicles: {result['average_vehicles']:.4f}")
        print(f"Average reward: {result['average_reward']:.4f}")

    finally:
        if os.path.exists(temp_script):
            os.remove(temp_script)

if results:
    summary = pd.DataFrame(results)
    summary.to_csv(SUMMARY_FILE, index=False)

    print("\n" + "=" * 55)
    print("FIXED VSL BASELINE SUMMARY")
    print("=" * 55)
    print(summary.to_string(index=False))
    print(f"\nSaved summary: {SUMMARY_FILE}")

if len(results) != len(SPEED_LIMITS):
    print("\nWARNING: Not all speed-limit experiments completed.")
else:
    print("\nAll four fixed-speed experiments completed.")