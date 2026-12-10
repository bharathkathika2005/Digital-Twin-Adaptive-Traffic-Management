import torch

from dtgm_vsl_env import DTGMVSLEnv
from dqn_agent import DQNAgent


EPISODES = 3
BATCH_SIZE = 32

env = DTGMVSLEnv()

agent = DQNAgent(
    state_size=2,
    action_size=4
)


for episode in range(EPISODES):

    print("\n============================")
    print("Episode:", episode + 1)
    print("============================")

    state = env.reset()

    total_reward = 0
    decision = 0
    done = False


    while not done:

        action = agent.choose_action(state)

        (
            next_state,
            reward,
            speed_limit,
            flow,
            done
        ) = env.step(action)


        agent.remember(
            state,
            action,
            reward,
            next_state,
            done
        )


        agent.train(
            BATCH_SIZE
        )


        state = next_state

        total_reward += reward

        decision += 1


        print(
            "Decision:", decision,
            "| VSL:", speed_limit,
            "| Vehicles:", round(state[0], 2),
            "| Speed:", round(state[1], 2),
            "| Flow:", flow,
            "| Reward:", round(reward, 4)
        )


    env.close()


    print("\nEpisode completed")

    print(
        "Total reward:",
        round(total_reward, 4)
    )

    print(
        "Epsilon:",
        round(agent.epsilon, 4)
    )


torch.save(
    agent.model.state_dict(),
    "dqn_vsl_model.pth"
)


print("\n============================")
print("Training completed")
print("Model saved: dqn_vsl_model.pth")
print("============================")