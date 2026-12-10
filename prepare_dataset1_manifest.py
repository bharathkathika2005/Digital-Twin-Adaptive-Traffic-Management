
import pandas as pd
from pathlib import Path

df = pd.read_csv("dataset1_manifest.csv")

# Correct model names affected by manifest parsing
model_fixes = {
    "DT_GM_DQN_improved_evaluation_seed21.py":
        "dqn_vsl_improved_model_seed21.pth",

    "DT_GM_DQN_improved_evaluation_seed42.py":
        "dqn_vsl_improved_model_seed42.pth"
}

df["model"] = df.apply(
    lambda r: model_fixes.get(r["script"], r["model"]),
    axis=1
)

df["pipeline_role"] = "EVALUATION"
df["result_status"] = "READY_TO_REUSE"
df["execution_action"] = "REUSE_EXISTING_RESULT"

# Training log is retained separately, not treated as evaluation
training = df["log"].eq("dqn_training_seed42_log.csv")
df.loc[training, "pipeline_role"] = "TRAINING_REFERENCE"
df.loc[training, "result_status"] = "TRAINING_LOG_ONLY"
df.loc[training, "execution_action"] = "KEEP_EXISTING"

# Accumulated evaluation log must not enter the main comparison
mixed = df["log"].eq("dqn_evaluation_seed42_log.csv")
df.loc[mixed, "result_status"] = "MIXED_MULTI_RUN_LOG"
df.loc[mixed, "execution_action"] = "REVIEW_BEFORE_USE"

# Reward V2 has an incomplete-looking final session
reward_v2 = df["log"].eq("dqn_evaluation_reward_v2_log.csv")
df.loc[reward_v2, "result_status"] = "SHORT_FINAL_SESSION"
df.loc[reward_v2, "execution_action"] = "REVIEW_BEFORE_USE"

# Check required files
df["script_exists"] = df["script"].apply(
    lambda x: Path(str(x)).is_file()
)

df["log_exists"] = df["log"].apply(
    lambda x: Path(str(x)).is_file()
)

def check_model(value):
    if pd.isna(value) or str(value).strip() == "":
        return "NOT_REQUIRED"
    return "EXISTS" if Path(str(value)).is_file() else "MISSING"

df["model_status"] = df["model"].apply(check_model)

df.to_csv("dataset1_manifest_final.csv", index=False)

print("Final Dataset-1 manifest created.")
print("\nClassification:")
print(df["result_status"].value_counts().to_string())

print("\nMissing scripts:")
print(df.loc[~df["script_exists"], "script"].to_list())

print("\nMissing models:")
print(df.loc[df["model_status"] == "MISSING", "model"].to_list())

print("\nSaved: dataset1_manifest_final.csv")
