import pandas as pd
from pathlib import Path

suite_root = Path(r"C:\Users\bhara\AppData\Local\Temp\f51_preflight_00fa9dd91e1d\session_outputs")
for p in sorted(suite_root.glob("**/decision_events.csv")):
    df = pd.read_csv(p)
    strat = p.parent.parent.name
    reward_series = df["transition_reward"].dropna()
    print(f"{strat}:")
    print(f"  total rows: {len(df)}")
    print(f"  non-null rewards: {len(reward_series)}")
    if len(reward_series) > 0:
        print(f"  reward_contract_id: {df['reward_contract_id'].iloc[0]}")
        print(f"  mean: {reward_series.mean():.4f}")
        print(f"  sum:  {reward_series.sum():.4f}")
        print(f"  min:  {reward_series.min():.4f}")
        print(f"  max:  {reward_series.max():.4f}")
        # print first transition row
        first_valid = df[df["transition_reward"].notna()].iloc[0]
        print(f"  sample row: speed={first_valid['mean_speed_kmh']}, veh={first_valid['vehicle_count']}, reward={first_valid['transition_reward']}")
    else:
        print(f"  reward_contract_id: {df['reward_contract_id'].iloc[0] if 'reward_contract_id' in df else 'none'}")
        print("  reward is null (fixed-vsl baseline)")
