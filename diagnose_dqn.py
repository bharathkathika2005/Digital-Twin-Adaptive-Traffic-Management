import torch
from dqn_agent import DQNAgent

MODEL_PATH = "dqn_vsl_reward_v3_model.pth"

agent = DQNAgent(state_size=2, action_size=4)
agent.load_model(MODEL_PATH)
agent.model.eval()

test_states = [
    [0.0, 0.0],
    [2.0, 0.5],
    [5.0, 0.75],
    [8.0, 0.9],
    [10.0, 1.0],
]

actions = [60, 80, 100, 120]

print("\n===== TRAINED DQN Q-VALUE DIAGNOSTIC =====")

with torch.no_grad():
    for state in test_states:
        state_tensor = torch.tensor(state, dtype=torch.float32).unsqueeze(0)
        q_values = agent.model(state_tensor).squeeze(0).tolist()
        best_index = max(range(len(q_values)), key=lambda i: q_values[i])

        print(f"\nState: {state}")
        print("Q-values:", [round(q, 6) for q in q_values])
        print("Selected speed:", actions[best_index], "km/h")

print("\nDiagnostic complete. No training performed.")
