from pathlib import Path

p = Path("DT_GM_fixed_VSL_baseline.py")
s = p.read_text(encoding="utf-8-sig")

s = s.replace(
    'log_file = "dqn_evaluation_reward_v2_log.csv"',
    'log_file = "dqn_fixed_vsl_60_log.csv"'
)

s = s.replace(
    "selected_vsl = vsl_actions[vsl_action]",
    "selected_vsl = 60"
)

p.write_text(s, encoding="utf-8")
print("Fixed 60 km/h baseline script prepared")
