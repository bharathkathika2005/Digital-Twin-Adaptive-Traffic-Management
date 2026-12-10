from traci import connection

print("START:", connection._connections.keys())

import numpy as np
print("After numpy:", connection._connections.keys())

import pandas as pd
print("After pandas:", connection._connections.keys())

import traci
print("After traci:", connection._connections.keys())

import traci.constants as tc
print("After traci.constants:", connection._connections.keys())

import functions_DT_GE_live24h as fn
print("After functions_DT_GE_live24h:", connection._connections.keys())

import pyodbc
print("After pyodbc:", connection._connections.keys())

from dqn_agent import DQNAgent
print("After dqn_agent import:", connection._connections.keys())

agent = DQNAgent(state_size=2, action_size=4)
print("After DQNAgent creation:", connection._connections.keys())