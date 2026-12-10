import torch

from dtgm_vsl_env import DTGMVSLEnv
from dqn_agent import DQNAgent


env = DTGMVSLEnv()

agent = DQNAgent(
    state_size=2,
    action_size=4
)

agent.model.load_state_dict(
    torch.load(
        "dqn_vsl_model.pth",
        map_location="cpu"
    )
)

agent.model.eval()

agent.epsilon = 0.0


state = env.reset()

total_reward = 0
decision = 0
done = False

action_counts = {
    60: 0,
    80: 0,
    100: 0,
    120: 0
}


print("\n============================")
print("DQN EVALUATION")
print("============================")


while not done:

    action = agent.choose_action(state)

    (
        next_state,
        reward,
        speed_limit,
        flow,
        done
    ) = env.step(action)

    action_counts[speed_limit] += 1

    total_reward += reward
    decision += 1

    print(
        "Decision:", decision,
        "| VSL:", speed_limit,
        "| Vehicles:", round(next_state[0], 2),
        "| Speed:", round(next_state[1], 2),
        "| Flow:", flow,
        "| Reward:", round(reward, 4)
    )

    state = next_state


env.close()


print("\n============================")
print("EVALUATION RESULTS")
print("============================")

print(
    "Total reward:",
    round(total_reward, 4)
)

print("\nVSL action counts:")

for speed, count in action_counts.items():

    print(
        speed,
        "km/h:",
        count,
        "times"
    )


print("\nEvaluation completed")