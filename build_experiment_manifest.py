
from pathlib import Path
import re
import pandas as pd
from collections import Counter

rows = []

for script in sorted(Path(".").glob("DT_GM*evaluation*.py")):
    source = script.read_text(encoding="utf-8", errors="ignore")

    model_match = re.search(
        r'^\s*EVALUATION_MODEL\s*=\s*["\']([^"\']+)',
        source, re.MULTILINE
    )

    log_match = re.search(
        r'log_file\s*=\s*(?:os\.environ\.get\(\s*["\']DTGM_LOG_FILE["\']\s*,\s*)?["\']([^"\']+\.csv)',
        source
    )

    if not log_match:
        continue

    model = model_match.group(1) if model_match else ""
    log = log_match.group(1)

    datasets = set(re.findall(
        r'read_excel\(\s*["\']([^"\']+\.xlsx)',
        source
    ))

    if "workday_traffic_new.xlsx" in datasets:
        dataset = "FEDRO"
    elif "workday_traffic.xlsx" in datasets:
        dataset = "Original"
    elif "GenericDatasetManager" in source:
        dataset = "Configurable"
    else:
        dataset = "Unknown"

    name = script.name.lower()

    if "adaptive_congestion" in name:
        variant = "Adaptive Congestion"
    elif "stability_aware" in name:
        variant = "Stability-Aware"
    elif "improved" in name:
        variant = "Improved"
    elif "stable" in name:
        variant = "Stable"
    elif "batch" in name:
        variant = "Batch"
    elif "fixed_vsl" in name:
        variant = "Fixed VSL"
    elif "reward_v2" in name:
        variant = "Reward V2"
    elif "fresh" in name:
        variant = "Reward V3 Fresh"
    elif "dqn_evaluation.py" in name:
        variant = "Original DQN / Reward V3"
    else:
        variant = "Other DQN"

    seed_match = re.search(r"seed(21|42|123)\b", name + " " + log)
    seed = seed_match.group(1) if seed_match else "Unknown"

    sumo_seed = "28816" if "sumo28816" in name else "Default"

    model_exists = Path(model).is_file() if model else True
    log_exists = Path(log).is_file()

    try:
        records = len(pd.read_csv(log)) if log_exists else 0
    except Exception:
        records = -1

    rows.append({
        "script": script.name,
        "variant": variant,
        "dataset": dataset,
        "training_seed": seed,
        "sumo_seed": sumo_seed,
        "model": model,
        "model_exists": model_exists,
        "log": log,
        "log_exists": log_exists,
        "records": records,
        "backup": "backup" in name
    })

counts = Counter(row["log"] for row in rows)

for row in rows:
    row["duplicate_log_reference"] = counts[row["log"]] > 1

result = pd.DataFrame(rows)
result.to_csv("experiment_manifest.csv", index=False)

print("Manifest created successfully.")
print("Scripts inventoried:", len(result))
print("Unique result logs:", result["log"].nunique())
print("Missing models:", sum(~result["model_exists"]))
print("Missing logs:", sum(~result["log_exists"]))
print("Duplicate log references:", sum(result["duplicate_log_reference"]))
print("Manifest: experiment_manifest.csv")
