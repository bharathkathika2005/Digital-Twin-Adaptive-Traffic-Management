import random
from collections import deque

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim


class DQN(nn.Module):

    def __init__(self, state_size, action_size):
        super().__init__()

        self.network = nn.Sequential(
            nn.Linear(state_size, 32),
            nn.ReLU(),
            nn.Linear(32, 32),
            nn.ReLU(),
            nn.Linear(32, action_size)
        )

    def forward(self, x):
        return self.network(x)


class DQNAgent:

    def __init__(self, state_size, action_size):

        self.state_size = state_size
        self.action_size = action_size

        self.memory = deque(maxlen=5000)

        self.gamma = 0.95

        self.epsilon = 1.0
        self.epsilon_min = 0.05
        self.epsilon_decay = 0.995

        self.learning_rate = 0.001

        self.model = DQN(
            state_size,
            action_size
        )

        self.target_model = DQN(
            state_size,
            action_size
        )

        self.target_model.load_state_dict(
            self.model.state_dict()
        )

        self.target_model.eval()

        self.optimizer = optim.Adam(
            self.model.parameters(),
            lr=self.learning_rate
        )

        self.loss_function = nn.MSELoss()
        self.train_steps = 0
        self.target_update_frequency = 50

    def choose_action(self, state):
        if random.random() < self.epsilon:
            action = random.randrange(self.action_size)
            print("DQN EXPLORATION | Random action:", action)
            return action

        state = torch.FloatTensor(state).unsqueeze(0)

        with torch.no_grad():
            q_values = self.model(state)

        action = torch.argmax(q_values, dim=1).item()

        print("DQN EXPLOITATION | State:", state.tolist())
        print("DQN Q-values:", q_values.tolist())
        print("DQN selected action:", action)

        return action


    def remember(
        self,
        state,
        action,
        reward,
        next_state,
        done
    ):

        self.memory.append(
            (
                state,
                action,
                reward,
                next_state,
                done
            )
        )


    def train(self, batch_size=32):

        if len(self.memory) < batch_size:
            return

        batch = random.sample(self.memory, batch_size)

        states = torch.FloatTensor(
            np.array([experience[0] for experience in batch])
        )

        actions = torch.LongTensor(
            [experience[1] for experience in batch]
        )

        rewards = torch.FloatTensor(
            [experience[2] for experience in batch]
        )

        next_states = torch.FloatTensor(
            np.array([experience[3] for experience in batch])
        )

        dones = torch.FloatTensor(
            [experience[4] for experience in batch]
        )

        current_q_values = self.model(states).gather(
            1, actions.unsqueeze(1)
        ).squeeze(1)

        with torch.no_grad():
            next_q_values = self.target_model(next_states).max(
                dim=1
            )[0]

            target_q_values = rewards + (
                self.gamma * next_q_values * (1 - dones)
            )

        loss = self.loss_function(
            current_q_values,
            target_q_values
        )

        self.optimizer.zero_grad()
        loss.backward()
        self.optimizer.step()

        if self.epsilon > self.epsilon_min:
            self.epsilon = max(
                self.epsilon_min,
                self.epsilon * self.epsilon_decay
            )

        self.train_steps += 1

        if self.train_steps % self.target_update_frequency == 0:
            self.target_model.load_state_dict(
                self.model.state_dict()
            )
    def load_model(self, path):
        checkpoint = torch.load(path, map_location="cpu")

        self.model.load_state_dict(checkpoint["model_state_dict"])
        self.target_model.load_state_dict(checkpoint["target_model_state_dict"])
        self.optimizer.load_state_dict(checkpoint["optimizer_state_dict"])

        self.epsilon = checkpoint.get("epsilon", 1.0)
        self.train_steps = checkpoint.get("train_steps", 0)

        print("DQN model loaded:", path)