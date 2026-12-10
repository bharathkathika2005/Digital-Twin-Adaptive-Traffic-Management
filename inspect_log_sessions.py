
import pandas as pd

FILES = [
    "dqn_evaluation_dataset2_seed42_log.csv",
    "dqn_evaluation_seed42_log.csv",
    "dqn_evaluation_reward_v2_log.csv",
    "dqn_evaluation_reward_v2_dataset2_log.csv",
    "dqn_training_seed42_log.csv",
]

for filename in FILES:
    df = pd.read_csv(filename)
    times = pd.to_numeric(df["time"], errors="coerce")
    session_ids = times.diff().lt(0).cumsum() + 1

    print("\n" + "=" * 65)
    print(filename)
    print("Total rows:", len(df))
    print("Total sessions:", session_ids.nunique())
    print("Total duplicate rows:", df.duplicated().sum())

    for session, part in df.groupby(session_ids):
        t = pd.to_numeric(part["time"], errors="coerce")

        print(
            f"Session {session:02d} | "
            f"Rows: {len(part)} | "
            f"Start: {t.min()} | "
            f"End: {t.max()} | "
            f"Unique times: {t.nunique()} | "
            f"Duplicate rows: {part.duplicated().sum()}"
        )

    print("\nFirst 5 records:")
    print(df.head().to_string(index=False))
