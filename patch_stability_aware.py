from pathlib import Path
import re
import shutil

training = Path("DT_GM_DQN_stability_aware_training_seed42.py")
evaluation = Path("DT_GM_DQN_stability_aware_evaluation_seed42.py")
agent_file = Path("dqn_agent_stability_aware.py")


def replace_exact(content, old, new, expected, label):
    count = content.count(old)

    if count != expected:
        raise RuntimeError(
            f"{label}: expected {expected}, found {count}. "
            "No project files have been modified."
        )

    return content.replace(old, new)


def replace_regex(content, pattern, replacement, expected, label):
    updated, count = re.subn(pattern, replacement, content)

    if count != expected:
        raise RuntimeError(
            f"{label}: expected {expected}, found {count}. "
            "No project files have been modified."
        )

    return updated


# Read all files first
for path in (training, evaluation, agent_file):
    if not path.is_file():
        raise FileNotFoundError(path)

t = training.read_text(encoding="utf-8-sig")
e = evaluation.read_text(encoding="utf-8-sig")
a = agent_file.read_text(encoding="utf-8-sig")


# ==================================================
# TRAINING SCRIPT
# ==================================================

t = replace_exact(
    t,
    "from dqn_agent_improved import DQNAgent",
    "from dqn_agent_stability_aware import DQNAgent",
    1,
    "Training agent import"
)

t = replace_exact(
    t,
    "dqn_vsl_stable_checkpoint_seed42.pth",
    "dqn_vsl_stability_aware_checkpoint_seed42.pth",
    2,
    "Training checkpoint filename"
)

t = replace_exact(
    t,
    "dqn_training_log_stable_seed42.csv",
    "dqn_training_log_stability_aware_seed42.csv",
    1,
    "Training log filename"
)

# Model filename occurs in both torch.save and print()
t = replace_exact(
    t,
    "dqn_vsl_stable_model_seed42.pth",
    "dqn_vsl_stability_aware_model_seed42.pth",
    2,
    "Training model filename"
)

# Initialize tracking separately at file level and session level
t = replace_regex(
    t,
    r"(?m)^previous_state = None\n^previous_action = None$",
    "previous_state = None\nprevious_action = None\nprevious_selected_vsl = None",
    1,
    "Training global initialization"
)

t = replace_regex(
    t,
    r"(?m)^    previous_state = None\n^    previous_action = None$",
    "    previous_state = None\n    previous_action = None\n    previous_selected_vsl = None",
    1,
    "Training session initialization"
)


# ==================================================
# NEW REWARD FUNCTION
# ==================================================

old_training_reward = (
    "                    if previous_state is not None:\n"
    "                        target_speed = 90.0\n"
    "                        speed_error = abs(vsl_avg_speed - target_speed) / target_speed\n"
    "                        congestion_penalty = min(vsl_avg_vehicles / 10.0, 1.0)\n"
    "\n"
    "                        reward = 1.0 - speed_error - 0.7 * congestion_penalty"
)

new_reward = (
    "                    if previous_state is not None:\n"
    "                        congestion_level = (\n"
    "                            0.45 * normalized_vehicles\n"
    "                            + 0.35 * normalized_occupancy\n"
    "                            + 0.20 * normalized_halting\n"
    "                        )\n"
    "\n"
    "                        target_speed = 90.0\n"
    "                        speed_error = min(\n"
    "                            abs(vsl_avg_speed - target_speed) / target_speed,\n"
    "                            1.0\n"
    "                        )\n"
    "\n"
    "                        previous_speed = previous_state[1] * 120.0\n"
    "                        speed_stability_penalty = min(\n"
    "                            abs(vsl_avg_speed - previous_speed) / 120.0,\n"
    "                            1.0\n"
    "                        )\n"
    "\n"
    "                        applied_vsl = vsl_actions[previous_action]\n"
    "\n"
    "                        if previous_selected_vsl is None:\n"
    "                            vsl_change_penalty = 0.0\n"
    "                        else:\n"
    "                            vsl_change_penalty = min(\n"
    "                                abs(applied_vsl - previous_selected_vsl) / 60.0,\n"
    "                                1.0\n"
    "                            )\n"
    "\n"
    "                        vsl_congestion_penalty = (\n"
    "                            congestion_level * (applied_vsl - 60.0) / 60.0\n"
    "                        )\n"
    "\n"
    "                        reward = (\n"
    "                            1.0\n"
    "                            - 0.35 * speed_error\n"
    "                            - 0.45 * congestion_level\n"
    "                            - 0.15 * speed_stability_penalty\n"
    "                            - 0.15 * vsl_change_penalty\n"
    "                            - 0.20 * vsl_congestion_penalty\n"
    "                        )\n"
    "\n"
    "                        previous_selected_vsl = applied_vsl"
)

t = replace_exact(
    t,
    old_training_reward,
    new_reward,
    1,
    "Training reward function"
)


# ==================================================
# EVALUATION SCRIPT
# ==================================================

e = replace_exact(
    e,
    "from dqn_agent_improved import DQNAgent",
    "from dqn_agent_stability_aware import DQNAgent",
    1,
    "Evaluation agent import"
)

e = replace_exact(
    e,
    "dqn_vsl_stable_model_seed42.pth",
    "dqn_vsl_stability_aware_model_seed42.pth",
    1,
    "Evaluation model filename"
)

e = replace_exact(
    e,
    "dqn_evaluation_stable_seed42_log.csv",
    "dqn_evaluation_stability_aware_seed42_log.csv",
    1,
    "Evaluation log filename"
)

e = replace_exact(
    e,
    'print("Improved DQN evaluation model loaded:", EVALUATION_MODEL)',
    'print("Stability-Aware DQN model loaded:", EVALUATION_MODEL)',
    1,
    "Evaluation model message"
)

e = replace_regex(
    e,
    r"(?m)^previous_state = None\n^previous_action = None$",
    "previous_state = None\nprevious_action = None\nprevious_selected_vsl = None",
    1,
    "Evaluation global initialization"
)

e = replace_regex(
    e,
    r"(?m)^    previous_state = None\n^    previous_action = None$",
    "    previous_state = None\n    previous_action = None\n    previous_selected_vsl = None",
    1,
    "Evaluation session initialization"
)

old_evaluation_reward = (
    "                    if previous_state is not None:\n"
    "\n"
    "                        target_speed = 90.0\n"
    "                        speed_error = abs(vsl_avg_speed - target_speed) / target_speed\n"
    "                        congestion_penalty = min(vsl_avg_vehicles / 10.0, 1.0)\n"
    "\n"
    "                        reward = 1.0 - speed_error - 0.7 * congestion_penalty"
)

e = replace_exact(
    e,
    old_evaluation_reward,
    new_reward,
    1,
    "Evaluation reward function"
)


# ==================================================
# AGENT FILE
# ==================================================

a = replace_exact(
    a,
    'print("Improved DQN model loaded:", path)',
    'print("Stability-Aware DQN model loaded:", path)',
    1,
    "Agent load message"
)


# ==================================================
# ALL CHECKS PASSED - NOW BACKUP AND SAVE
# ==================================================

updates = {
    training: t,
    evaluation: e,
    agent_file: a
}

for path in updates:
    backup = Path(str(path) + ".before_stability_aware.bak")

    if not backup.exists():
        shutil.copy2(path, backup)

for path, content in updates.items():
    path.write_text(content, encoding="utf-8")

print("\nSTABILITY-AWARE PATCH COMPLETED")
print("Training script updated")
print("Evaluation script updated")
print("Independent DQN agent connected")
print("New reward installed in training and evaluation")
print("Separate model, checkpoint and log filenames configured")
print("Backup files created")
