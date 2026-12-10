from pathlib import Path

p = Path("DT_GM_fixed_VSL_baseline.py")
s = p.read_text(encoding="utf-8-sig")

# 1. Remove the DQN training and checkpoint-saving block.
start_marker = "                    # ================= DQN TRAINING ================="
end_marker = '                    print(\n                        "DQN STATE | Time:",'

start = s.find(start_marker)
end = s.find(end_marker, start)

if start == -1 or end == -1:
    raise RuntimeError("Training block markers not found. File unchanged.")

s = s[:start] + (
    "                    # DQN training and checkpoint saving disabled "
    "for fixed-speed baseline.\n\n"
) + s[end:]

# 2. Disable DQN model and checkpoint loading.
start_marker = "if resume_training and os.path.exists(checkpoint_path):"
end_marker = "previous_state = None"

start = s.find(start_marker)
end = s.find(end_marker, start)

if start == -1 or end == -1:
    raise RuntimeError("Model-loading block markers not found.")

s = s[:start] + (
    "# Fixed-speed baseline: no DQN model loading.\n"
    "EVALUATION_MODE = True\n"
    "agent.epsilon = 0.0\n"
    'print("FIXED VSL BASELINE MODE: 60 km/h")\n\n'
) + s[end:]

# 3. Do not ask the DQN to select an action.
s = s.replace(
    "vsl_action = agent.choose_action(vsl_state)",
    "vsl_action = 0"
)

# 4. Start a fresh CSV log on every run.
s = s.replace(
    'log_mode = "a" if resume_training and log_exists else "w"',
    'log_mode = "w"'
)

p.write_text(s, encoding="utf-8")
print("Fixed-speed baseline configured successfully.")
