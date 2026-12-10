from pathlib import Path
import re

source_path = Path("DT_GM_DQN_adaptive_congestion_evaluation_seed42.py")

if not source_path.exists():
    raise FileNotFoundError(source_path)

source = source_path.read_text(encoding="utf-8-sig")

speeds = [60, 80, 100, 120]
generated = {}

def replace_exact(text, old, new, expected, label):
    count = text.count(old)
    if count != expected:
        raise RuntimeError(
            f"{label}: expected {expected}, found {count}"
        )
    return text.replace(old, new)

def replace_pattern(text, pattern, replacement, label):
    result, count = re.subn(pattern, replacement, text)
    if count != 1:
        raise RuntimeError(
            f"{label}: expected one match, found {count}"
        )
    return result

for speed in speeds:

    script_name = f"DT_GM_fixed_VSL_{speed}_evaluation_seed42.py"
    log_name = f"fixed_vsl_{speed}_seed42_log.csv"

    output_path = Path(script_name)

    if output_path.exists():
        raise FileExistsError(
            f"{script_name} already exists. Nothing was overwritten."
        )

    text = source

    # Remove the DQN agent import.
    text = replace_exact(
        text,
        "from dqn_agent_adaptive_congestion import DQNAgent",
        "",
        1,
        "DQN import"
    )

    # Replace the DQN setup with a fixed speed controller.
    pattern = (
        r"(?ms)^# ================= IMPROVED DQN EVALUATION =================\n"
        r".*?^previous_selected_vsl = None\n"
    )

    replacement = f'''# ================= FIXED VSL BASELINE =================
vsl_edge = "N_ES149"
FIXED_VSL = {speed}

baseline_session_number = 0

def apply_fixed_vsl():
    vsl_speed_ms = FIXED_VSL / 3.6
    vsl_lane_count = traci.edge.getLaneNumber(vsl_edge)

    for lane_index in range(vsl_lane_count):
        lane_id = vsl_edge + "_" + str(lane_index)
        traci.lane.setMaxSpeed(lane_id, vsl_speed_ms)

print("FIXED VSL BASELINE:", FIXED_VSL, "km/h")
print("Control edge:", vsl_edge)
# ======================================================
'''

    text = replace_pattern(
        text, pattern, replacement, "DQN setup replacement"
    )

    # Assign an independent CSV filename.
    text = replace_exact(
        text,
        'log_file = "dqn_evaluation_adaptive_congestion_seed42_log.csv"',
        f'log_file = "{log_name}"',
        1,
        "Baseline log filename"
    )

    # Replace the DQN CSV header.
    header_pattern = (
        r'(?ms)(with open\(log_file, "w", newline=""\) as f:\n'
        r'    writer = csv.writer\(f\)\n'
        r'    )writer\.writerow\(\[\n.*?\n    \]\)'
    )

    header_replacement = '''writer.writerow([
        "session",
        "time",
        "avg_vehicles",
        "avg_speed",
        "avg_occupancy",
        "avg_halting",
        "fixed_vsl",
        "common_reward_original"
    ])'''

    text = replace_pattern(
        text,
        header_pattern,
        lambda m: m.group(1) + header_replacement,
        "Baseline CSV header"
    )

    # Remove DQN state, reward and action selection.
    # Record only completed intervals after the initial 60-second interval.
    control_pattern = (
        r'(?ms)^([ \t]*)normalized_vehicles = '
        r'min\(vsl_avg_vehicles / 23\.0, 1\.0\)\n'
        r'.*?^([ \t]*)# Reset interval data for next 60 seconds'
    )

    def baseline_control(m):
        indent = m.group(1)
        reset_indent = m.group(2)

        lines = [
            indent + "# ============== FIXED VSL MEASUREMENT ==============",
            indent + "baseline_interval_count += 1",
            indent + "",
            indent + "if baseline_interval_count > 1:",
            indent + "    target_speed = 90.0",
            indent + "    speed_error = abs(vsl_avg_speed - target_speed) / target_speed",
            indent + "    congestion_penalty = min(vsl_avg_vehicles / 10.0, 1.0)",
            indent + "    common_reward = 1.0 - speed_error - 0.7 * congestion_penalty",
            indent + "",
            indent + '    with open(log_file, "a", newline="") as f:',
            indent + "        writer = csv.writer(f)",
            indent + "        writer.writerow([",
            indent + "            baseline_session_number,",
            indent + "            round(traci.simulation.getTime(), 2),",
            indent + "            round(vsl_avg_vehicles, 4),",
            indent + "            round(vsl_avg_speed, 4),",
            indent + "            round(vsl_avg_occupancy, 4),",
            indent + "            round(vsl_avg_halting, 4),",
            indent + "            FIXED_VSL,",
            indent + "            round(common_reward, 4)",
            indent + "        ])",
            indent + "",
            indent + '    print("FIXED VSL | Speed:", FIXED_VSL,',
            indent + '          "| Reward:", round(common_reward, 4))',
            indent + "",
            indent + "# Reapply the same speed limit for the next interval.",
            indent + "apply_fixed_vsl()",
            indent + "",
            reset_indent + "# Reset interval data for next 60 seconds"
        ]

        return "\n".join(lines)

    text = replace_pattern(
        text,
        control_pattern,
        baseline_control,
        "DQN control block"
    )

    # Remove the old DQN hourly-session state reset.
    text = replace_exact(
        text,
        "    previous_state = None\n"
        "    previous_action = None\n"
        "    previous_selected_vsl = None\n",
        "",
        1,
        "Hourly DQN state reset"
    )

    # Apply the fixed limit immediately after every SUMO restart.
    text = replace_exact(
        text,
        "    traci.start(sumoCmd)\n",
        "    traci.start(sumoCmd)\n"
        "    baseline_session_number += 1\n"
        "    baseline_interval_count = 0\n"
        "    apply_fixed_vsl()\n",
        1,
        "SUMO session-start VSL application"
    )

    # Verify that no DQN control operations remain.
    if "DQNAgent" in text or "agent." in text:
        raise RuntimeError(
            f"Unexpected DQN operation remains in {script_name}"
        )

    # Compile in memory before saving.
    compile(text, script_name, "exec")

    generated[output_path] = text


# Write files only after all four scripts pass validation.
for path, text in generated.items():
    path.write_text(text, encoding="utf-8")
    print("CREATED:", path)

print("\nALL FOUR FIXED VSL SCRIPTS CREATED")
print("All four scripts passed Python compilation.")
print("Original DQN files were not modified.")
