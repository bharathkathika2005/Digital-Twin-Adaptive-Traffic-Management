
import pandas as pd

df = pd.read_csv("experiment_manifest.csv")

preferred = {
    "dqn_evaluation_batch_seed42_log.csv":
        "DT_GM_DQN_evaluation_batch_seed42.py",

    "dqn_evaluation_dataset2_seed42_log.csv":
        "DT_GM_DQN_evaluation_dataset2.py",

    "dqn_evaluation_fresh_seed42_log.csv":
        "DT_GM_DQN_evaluation_fresh_seed42.py",

    "dqn_evaluation_improved_seed42_log.csv":
        "DT_GM_DQN_improved_evaluation_seed42.py",

    "fixed_vsl_60_seed42_log.csv":
        "DT_GM_fixed_VSL_60_evaluation_seed42.py"
}

df["manifest_role"] = "DUPLICATE"
df["execution_action"] = "DO_NOT_RUN"

for log, group in df.groupby("log"):

    preferred_script = preferred.get(log)

    if preferred_script and preferred_script in group["script"].values:
        selected = group[group["script"] == preferred_script].index[0]
    else:
        candidates = group[~group["backup"]]

        if candidates.empty:
            candidates = group

        selected = candidates.index[0]

    df.loc[selected, "manifest_role"] = "CANONICAL"

    if df.loc[selected, "log_exists"]:
        df.loc[selected, "execution_action"] = "REUSE_EXISTING_RESULT"
    else:
        df.loc[selected, "execution_action"] = "EVALUATION_REQUIRED"

df.to_csv("experiment_manifest_reviewed.csv", index=False)

print("Reviewed manifest created.")
print("Canonical experiments:", (df["manifest_role"] == "CANONICAL").sum())
print("Duplicate scripts excluded:", (df["manifest_role"] == "DUPLICATE").sum())
print("\nExecution plan:")
print(df[df["manifest_role"] == "CANONICAL"]
      [["variant", "dataset", "training_seed", "log", "execution_action"]]
      .to_string(index=False))
