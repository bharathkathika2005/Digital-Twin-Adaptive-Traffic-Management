from pathlib import Path

file = Path("DT_GM_DQN_evaluation_dataset2.py")

text = file.read_text(encoding="utf-8")

target = "                X_0224_01[0]=X_0224_01_list[timeID][0]"

replacement = """                if timeID >= len(X_0224_01_list):
                    print("Traffic dataset completed at timeID:", timeID)
                    print("No more traffic input available.")
                    break

                X_0224_01[0]=X_0224_01_list[timeID][0]"""

if target not in text:
    print("Target line not found. No changes made.")
else:
    text = text.replace(target, replacement, 1)
    file.write_text(text, encoding="utf-8")
    print("timeID protection inserted successfully.")