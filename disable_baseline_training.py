from pathlib import Path

p = Path("DT_GM_fixed_VSL_baseline.py")
s = p.read_text(encoding="utf-8-sig")

# Disable the DQN training block while retaining the evaluation logging.
start_marker = "                    if not EVALUATION_MODE:"
end_marker = "                    # ================= DQN DECISION ================="

start = s.find(start_marker)
end = s.find(end_marker)

if start == -1 or end == -1 or end <= start:
    print("Training block markers not found. No changes made.")
else:
    s = s[:start] + "                    # DQN training disabled for fixed-speed baseline.\n" + s[end:]
    p.write_text(s, encoding="utf-8")
    print("DQN training block disabled.")
