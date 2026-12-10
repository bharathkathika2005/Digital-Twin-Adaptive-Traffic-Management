from pathlib import Path
import re

source_training = Path("DT_GM_DQN_stability_aware_training_seed42.py")
source_evaluation = Path("DT_GM_DQN_stability_aware_evaluation_seed42.py")
source_agent = Path("dqn_agent_stability_aware.py")

training_path = Path("DT_GM_DQN_adaptive_congestion_training_seed42.py")
evaluation_path = Path("DT_GM_DQN_adaptive_congestion_evaluation_seed42.py")
agent_path = Path("dqn_agent_adaptive_congestion.py")

sources = [source_training, source_evaluation, source_agent]
outputs = [training_path, evaluation_path, agent_path]

for path in sources:
    if not path.exists():
        raise FileNotFoundError(f"Missing source: {path}")

for path in outputs:
    if path.exists():
        raise FileExistsError(
            f"Output already exists: {path}. "
            "Existing files will not be overwritten."
        )

def replace_exact(text, old, new, expected, label):
    count = text.count(old)
    if count != expected:
        raise RuntimeError(
            f"{label}: expected {expected} occurrences, found {count}"
        )
    return text.replace(old, new)

def add_peak_halting(text, label):
    # Initialize/reset the maximum halting count at each interval.
    text, count = re.subn(
        r"(?m)^([ \t]*)vsl_halting_sum = 0(?:\.0)?[ \t]*$",
        lambda m: (
            m.group(1) + "vsl_halting_sum = 0\n"
            + m.group(1) + "vsl_max_halting = 0"
        ),
        text
    )

    if count != 2:
        raise RuntimeError(
            f"{label}: expected 2 halting initializations/resets, found {count}"
        )

    # Track the maximum instantaneous halting count within each interval.
    text, count = re.subn(
        r"(?m)^([ \t]*)vsl_halting_sum \+= current_vsl_halting[ \t]*$",
        lambda m: (
            m.group(1) + "vsl_halting_sum += current_vsl_halting\n"
            + m.group(1)
            + "vsl_max_halting = max(vsl_max_halting, current_vsl_halting)"
        ),
        text
    )

    if count != 1:
        raise RuntimeError(
            f"{label}: expected one halting accumulation, found {count}"
        )

    # Normalize the peak rather than the interval average.
    text = replace_exact(
        text,
        "normalized_halting = min(vsl_avg_halting / 10.0, 1.0)",
        "normalized_halting = min(vsl_max_halting / 10.0, 1.0)",
        1,
        f"{label} peak-halting feature"
    )

    # Add the raw maximum to the separate experiment CSV.
    text, count = re.subn(
        r'(?m)^([ \t]*)"avg_halting",[ \t]*$',
        lambda m: (
            m.group(1) + '"avg_halting",\n'
            + m.group(1) + '"max_halting_interval",'
        ),
        text
    )

    if count != 1:
        raise RuntimeError(
            f"{label}: could not update CSV header; found {count} matches"
        )

    text, count = re.subn(
        r"(?m)^([ \t]*)round\(vsl_avg_halting, 4\),[ \t]*$",
        lambda m: (
            m.group(1) + "round(vsl_avg_halting, 4),\n"
            + m.group(1) + "vsl_max_halting,"
        ),
        text
    )

    if count != 1:
        raise RuntimeError(
            f"{label}: could not update CSV data row; found {count} matches"
        )

    return text


# Read and prepare all contents before writing anything.
t = source_training.read_text(encoding="utf-8-sig")
e = source_evaluation.read_text(encoding="utf-8-sig")
a = source_agent.read_text(encoding="utf-8-sig")

# ---------------- TRAINING ----------------

t = replace_exact(
    t,
    "from dqn_agent_stability_aware import DQNAgent",
    "from dqn_agent_adaptive_congestion import DQNAgent",
    1,
    "Training agent import"
)

t = replace_exact(
    t,
    "dqn_vsl_stability_aware_checkpoint_seed42.pth",
    "dqn_vsl_adaptive_congestion_checkpoint_seed42.pth",
    2,
    "Training checkpoint filename"
)

t = replace_exact(
    t,
    "dqn_training_log_stability_aware_seed42.csv",
    "dqn_training_log_adaptive_congestion_seed42.csv",
    1,
    "Training log filename"
)

t = replace_exact(
    t,
    "dqn_vsl_stability_aware_model_seed42.pth",
    "dqn_vsl_adaptive_congestion_model_seed42.pth",
    2,
    "Training model filename"
)

t = replace_exact(
    t,
    "normalized_vehicles = min(vsl_avg_vehicles / 10.0, 1.0)",
    "normalized_vehicles = min(vsl_avg_vehicles / 23.0, 1.0)",
    1,
    "Training vehicle normalization"
)

t = replace_exact(
    t,
    "normalized_occupancy = min(vsl_avg_occupancy / 100.0, 1.0)",
    "normalized_occupancy = min(vsl_avg_occupancy / 0.1391, 1.0)",
    1,
    "Training occupancy normalization"
)

t = add_peak_halting(t, "Training")

# ---------------- EVALUATION ----------------

e = replace_exact(
    e,
    "from dqn_agent_stability_aware import DQNAgent",
    "from dqn_agent_adaptive_congestion import DQNAgent",
    1,
    "Evaluation agent import"
)

e = replace_exact(
    e,
    "dqn_vsl_stability_aware_model_seed42.pth",
    "dqn_vsl_adaptive_congestion_model_seed42.pth",
    1,
    "Evaluation model filename"
)

e = replace_exact(
    e,
    "dqn_evaluation_stability_aware_seed42_log.csv",
    "dqn_evaluation_adaptive_congestion_seed42_log.csv",
    1,
    "Evaluation log filename"
)

e = replace_exact(
    e,
    "normalized_vehicles = min(vsl_avg_vehicles / 10.0, 1.0)",
    "normalized_vehicles = min(vsl_avg_vehicles / 23.0, 1.0)",
    1,
    "Evaluation vehicle normalization"
)

e = replace_exact(
    e,
    "normalized_occupancy = min(vsl_avg_occupancy / 100.0, 1.0)",
    "normalized_occupancy = min(vsl_avg_occupancy / 0.1391, 1.0)",
    1,
    "Evaluation occupancy normalization"
)

e = add_peak_halting(e, "Evaluation")

e = e.replace(
    "Stability-Aware DQN model loaded:",
    "Adaptive Congestion DQN model loaded:"
)

# ---------------- AGENT ----------------

a = a.replace(
    "Stability-Aware DQN model loaded:",
    "Adaptive Congestion DQN model loaded:"
)

# All validation is complete. Write only new independent files.
training_path.write_text(t, encoding="utf-8")
evaluation_path.write_text(e, encoding="utf-8")
agent_path.write_text(a, encoding="utf-8")

print("\nADAPTIVE CONGESTION DQN CREATED SUCCESSFULLY")
print("Training:", training_path)
print("Evaluation:", evaluation_path)
print("Agent:", agent_path)
print("Vehicle normalization: /23.0")
print("Occupancy normalization: /0.1391")
print("Halting feature: maximum per 60-second interval")
print("Raw interval maximum halting is added to CSV")
print("Previous models and scripts were not modified")
