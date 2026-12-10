p = "DT_GM_DQN_evaluation.py"

with open(p, "r") as f:
    s = f.read()

old = "                    previous_action = vsl_action\n"

new = """                    previous_action = vsl_action

                    # ================= DQN EVALUATION LOG =================
                    if EVALUATION_MODE:
                        eval_speed_reward = min(vsl_avg_speed / 120.0, 1.0)
                        eval_congestion_penalty = min(vsl_avg_vehicles / 10.0, 1.0)
                        eval_reward = eval_speed_reward - 0.5 * eval_congestion_penalty

                        with open("dqn_evaluation_seed42_log.csv", "a", newline="") as f:
                            writer = csv.writer(f)
                            writer.writerow([
                                round(traci.simulation.getTime(), 2),
                                round(vsl_avg_vehicles, 4),
                                round(vsl_avg_speed, 4),
                                round(vsl_state[0], 4),
                                round(vsl_state[1], 4),
                                vsl_action,
                                selected_vsl,
                                round(eval_reward, 4),
                                0,
                                round(agent.epsilon, 4)
                            ])

                        print("DQN EVAL - Reward:", round(eval_reward, 3),
                              "VSL:", selected_vsl,
                              "Epsilon:", agent.epsilon)
                    # =======================================================
"""

if old not in s:
    raise RuntimeError("Insertion point not found")

s = s.replace(old, new, 1)

with open(p, "w") as f:
    f.write(s)

print("Evaluation logging added successfully")