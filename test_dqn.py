from dqn_agent import DQNAgent


agent = DQNAgent(
    state_size=2,
    action_size=4
)


state = [
    1.5,
    95.0
]


print("State:", state)

print(
    "Number of actions:",
    agent.action_size
)

print(
    "Initial epsilon:",
    agent.epsilon
)


for i in range(10):

    action = agent.choose_action(
        state
    )

    speed_limits = [
        60,
        80,
        100,
        120
    ]

    print(
        "Test",
        i + 1,
        "→ Action:",
        action,
        "→ VSL:",
        speed_limits[action],
        "km/h"
    )


print("\nDQN test completed")