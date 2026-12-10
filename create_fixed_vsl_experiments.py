source_file = "DT_GM_DQN_evaluation.py"

with open(source_file, "r") as f:
    original = f.read()

speeds = [60, 80, 100, 120]

for speed in speeds:
    s = original

    old = """                    vsl_action = agent.choose_action(vsl_state)
                    selected_vsl = vsl_actions[vsl_action]
                    previous_state = list(vsl_state)
                    previous_action = vsl_action
"""

    action_index = [60, 80, 100, 120].index(speed)

    new = f"""                    # FIXED VSL COMPARISON
                    vsl_action = {action_index}
                    selected_vsl = {speed}
                    previous_state = list(vsl_state)
                    previous_action = vsl_action
"""

    if old not in s:
        raise RuntimeError("DQN action block not found")

    s = s.replace(old, new, 1)

    s = s.replace(
        'dqn_evaluation_seed42_log.csv',
        f'fixed_vsl_{speed}_seed42_log.csv'
    )

    output_file = f"DT_GM_fixed_vsl_{speed}.py"

    with open(output_file, "w") as f:
        f.write(s)

    print("Created:", output_file)

print("All fixed VSL experiment scripts created successfully")