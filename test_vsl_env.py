from dtgm_vsl_env import DTGMVSLEnv


env = DTGMVSLEnv()

state = env.reset()

print("Initial state:", state)


actions = [3, 2, 1, 2, 3]


for action in actions:

    print("\n-----------------------")

    new_state, reward, speed_limit, flow, done = env.step(
        action
    )

    print(
        "Selected VSL:",
        speed_limit,
        "km/h"
    )

    print(
        "Average vehicles:",
        round(new_state[0], 2)
    )

    print(
        "Average speed:",
        round(new_state[1], 2),
        "km/h"
    )

    print(
        "Vehicles entered:",
        flow
    )

    print(
        "Reward:",
        round(reward, 4)
    )

    state = new_state

    if done:
        break


env.close()

print("\nEnvironment test completed")