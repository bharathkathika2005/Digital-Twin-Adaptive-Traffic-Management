from pathlib import Path

speeds = [60, 80, 100, 120]

for speed in speeds:
    p = Path(f"DT_GM_fixed_VSL_{speed}_evaluation_seed42.py")

    if not p.exists():
        raise FileNotFoundError(p)

    text = p.read_text(encoding="utf-8-sig")

    old = 'print("Available VSL actions:", vsl_actions)'
    new = 'print("Fixed VSL controller:", FIXED_VSL, "km/h")'

    if text.count(old) != 1:
        raise RuntimeError(
            f"{p}: expected one leftover DQN print statement"
        )

    text = text.replace(old, new, 1)

    compile(text, str(p), "exec")
    p.write_text(text, encoding="utf-8")

    print("FIXED AND COMPILED:", p)

print("ALL FOUR BASELINE SCRIPTS CHECKED")
