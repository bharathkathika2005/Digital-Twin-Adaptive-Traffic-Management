p = "DT_GM_DQN_evaluation.py"

with open(p, "r") as f:
    s = f.read()

start = s.find("# ================= SAVE DQN MODEL =================")

if start == -1:
    raise RuntimeError("Final DQN save block not found")

s = s[:start] + """# ================= EVALUATION COMPLETE =================
print("DQN evaluation completed - trained model was not modified")
# =========================================================
"""

with open(p, "w") as f:
    f.write(s)

print("Evaluation final model saving disabled successfully")