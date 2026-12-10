import os
import csv
import torch
#    Digital Twin - Geneva Motorway (DT-GM) in SUMO
#    Author: KreÃ…Â¡imir KuÃ…Â¡iÃ„â€¡

#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.

#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.

#    You should have received a copy of the GNU General Public License
#    along with this program. If not, see <http://www.gnu.org/licenses/>



import os, sys
import xml.etree.ElementTree as ET
import traci
import traci.constants as tc
import shlex, subprocess
import random
import numpy as np

SEED = 123
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
import matplotlib.pyplot as plt
import itertools
from numpy import savetxt
import matplotlib.pyplot as plt
from xml.dom import minidom as mini
import time
import math
import datetime as dt
import pandas as pd
import functions_DT_GE_live24h as fn
import pyodbc
from dqn_agent_adaptive_congestion import DQNAgent
from traci import connection
print("DEBUG after imports:", connection._connections.keys())
#======= SUMO environment and path to the model and associated files
if 'SUMO_HOME' in os.environ:
    tools = os.path.join(os.environ['SUMO_HOME'], 'tools')
#     print(tools)
    sys.path.append(tools)
else:
    sys.exit("please declare environment variable 'SUMO_HOME'")

sumoBinary = "C:/Program Files (x86)/Eclipse/Sumo/bin/sumo-gui"


#=================================================
#=================================================
# UPDATE ROOT PATH !
root = "C:/Users/bhara/DTGM_Project/DTGM_Agent/SCENARIO-II/"
path_data = root+"Results/"


sumoCmd = [sumoBinary, "-c",\
           root+"DT_GM_workday_dynamic_flow.sumocfg", "--seed", str(28815),\
                "--start", "1", "--quit-on-end", "1"]

#=============== Run simulation    
hours = 24
run = 0
num_simplex_runs = 300
res_time = 1

TTS = 0
# ================= DQN VSL AGENT =================
vsl_edge = "N_ES149"
vsl_actions = [60, 80, 100, 120]

agent = DQNAgent(
    state_size=4,
    action_size=4
)

resume_training = False
checkpoint_path = "dqn_vsl_adaptive_congestion_checkpoint_seed123.pth"

if resume_training and os.path.exists(checkpoint_path):
    agent.load_model(checkpoint_path)
    print("Continuing DQN training from checkpoint")
else:
    print("Starting fresh DQN training")
previous_state = None
previous_action = None
previous_selected_vsl = None

# ================= DQN TRAINING LOG =================
log_file = "dqn_training_log_adaptive_congestion_seed123.csv"
log_exists = os.path.exists(log_file)
log_mode = "a" if resume_training and log_exists else "w"

with open(log_file, log_mode, newline="") as f:
    writer = csv.writer(f)
    if log_mode == "w":
        writer.writerow([
            "time",
            "avg_vehicles",
            "avg_speed",
            "avg_occupancy",
            "avg_halting",
            "max_halting_interval",
            "state_vehicles",
            "state_speed",
            "state_occupancy",
            "state_halting",
            "action",
            "vsl",
            "reward",
            "buffer",
            "epsilon"
        ])

# ====================================================

# Initial route distributions for step 0
r_dist1 = "routedist_E_NS_50_50"
r_dist2 = "routedist_ES_N_Router123toRouter3_50_50"
r_dist3 = "routedist_N_S_Router3toRouter123_50_50"
r_dist4 = "routedist_N_SE_50_50"
r_dist5 = "routedist_equal_EN_S_border"
r_dist6 = "routedist_S_NE_50_50"
edgeStart1 = "E_NS"
edgeStart2 = "ES_N_Router"
edgeStart3 = "N_S_Router"
edgeStart4 = "N_SE"
edgeStart5 = "EN_S"
edgeStart6 = "S_NE"
print("DEBUG after agent creation:", connection._connections.keys())

print("DQN VSL Agent initialized")
print("Control edge:", vsl_edge)
print("Available VSL actions:", vsl_actions)
# =================================================
# ================= VSL INTERVAL DATA =================
vsl_speed_sum = 0.0
vsl_vehicle_sum = 0
vsl_occupancy_sum = 0.0
vsl_halting_sum = 0
vsl_max_halting = 0
vsl_speed_samples = 0
vsl_interval_steps = 0
# =====================================================
# for routers
C = 2400 # sec to wait and than remove old vehicles from 'perm_obj_dist' list (routing control)
oldVehIDs_E_NS6 = []
oldVehIDs_ES_N6 = []
oldVehIDs_N_ES148 = []
oldVehIDs_N_ES158 = []
oldVehIDs_EN_S1 = []
oldVehIDs_S_NE12 = []
vehIDs_all = []


perm_r_dist1 = [[[],[],[0]]]
perm_r_dist2 = [[[],[],[0]]]
perm_r_dist3 = [[[],[],[0]]]
perm_r_dist4 = [[[],[],[0]]]
perm_r_dist5 = [[[],[],[0]]]
perm_r_dist6 = [[[],[],[0]]]
# temp_obj_dist = []

X_0224_01 = [0,0,0,0]
X_0224_02 = [0,0,0,0]
X_0224_01_old = [0,0,0,0]
X_0224_02_old = [0,0,0,0]
X_0224_03 = [0,0,0,0]
X_0224_04 = [0,0,0,0]
X_0224_03_old = [0,0,0,0]
X_0224_04_old = [0,0,0,0]


X_0200_01 = [0,0,0,0]
X_0200_02 = [0,0,0,0]
X_0200_03 = [0,0,0,0]
X_0200_01_old = [0,0,0,0]
X_0200_02_old = [0,0,0,0]
X_0200_03_old = [0,0,0,0]
X_0200_04 = [0,0,0,0]
X_0200_05 = [0,0,0,0]
X_0200_06 = [0,0,0,0]
X_0200_04_old = [0,0,0,0]
X_0200_05_old = [0,0,0,0]
X_0200_06_old = [0,0,0,0]


X_0272_03 = [0,0,0,0]
X_0272_04 = [0,0,0,0]
X_0272_03_old = [0,0,0,0]
X_0272_04_old = [0,0,0,0]
X_0272_01 = [0,0,0,0]
X_0272_02 = [0,0,0,0]
X_0272_01_old = [0,0,0,0]
X_0272_02_old = [0,0,0,0]

oldVehIDs_E_in = []
oldVehIDs_N_in = []
oldVehIDs_S_in = []
oldVehIDs_on_ramp_x12_N = []
oldVehIDs_on_ramp_x11_S = []
oldVehIDs_on_ramp_x15_E = []
oldVehIDs_on_ramp_x16_N = []
oldVehIDs_off_ramp_x13_S = []
oldVehIDs_off_ramp_x9_N = []
oldVehIDs_out_E = []
oldVehIDs_out_N = []
oldVehIDs_out_S = []

timeID=0

print("DEBUG before Excel loading:", connection._connections.keys())

# ========== load excel sheets to dataframes and convert it to lists
df_X_0200_01 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0200_01')
df_X_0200_02 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0200_02')
df_X_0200_03 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0200_03')
df_X_0200_04 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0200_04')
df_X_0200_05 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0200_05')
df_X_0200_06 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0200_06')
df_X_0272_03 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0272_03')
df_X_0272_04 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0272_04')
df_X_0272_01 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0272_01')
df_X_0272_02 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0272_02')
df_X_0224_01 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0224_01')
df_X_0224_02 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0224_02')
df_X_0224_03 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0224_03')
df_X_0224_04 = pd.read_excel('workday_traffic.xlsx', sheet_name='X_0224_04')
df_timestamp = pd.read_excel('workday_traffic.xlsx', sheet_name='timestamp')

X_0200_01_list=df_X_0200_01.values.tolist()
X_0200_02_list=df_X_0200_02.values.tolist()
X_0200_03_list=df_X_0200_03.values.tolist()
X_0200_04_list=df_X_0200_04.values.tolist()
X_0200_05_list=df_X_0200_05.values.tolist()
X_0200_06_list=df_X_0200_06.values.tolist()
X_0272_03_list=df_X_0272_03.values.tolist()
X_0272_04_list=df_X_0272_04.values.tolist()
X_0272_01_list=df_X_0272_01.values.tolist()
X_0272_02_list=df_X_0272_02.values.tolist()
X_0224_01_list=df_X_0224_01.values.tolist()
X_0224_02_list=df_X_0224_02.values.tolist()
X_0224_03_list=df_X_0224_03.values.tolist()
X_0224_04_list=df_X_0224_04.values.tolist()
timestamp=df_timestamp.values.tolist()
print("DEBUG after Excel loading:", connection._connections.keys())

step_length=0.25  # sim. step length tested for one of this values (0.1, 0.2, 0.25, 0.5). Must be equal to step length specified in .sumocfg file 
time_sleep = 0 # you can control simulation speed execution (only for SCENARIO-II), for live simulation (SCENARIO-I) it should be equal to simulation step length

while(run<hours):
    print(f"\n========== RUN {run + 1}/{hours} ==========")

    from traci import connection
    print("DEBUG before traci.start:", connection.has("default"), connection._connections.keys())

    traci.start(sumoCmd)
    error_flow_E = error_flow_N = error_flow_S = 0

    controlFile = np.zeros((1,25))
    # ==== FLOW IN
    # main sections
    flow_E_min_in = 0
    speedSum_E_min_in = 0 
    flow_N_min_in = 0
    speedSum_N_min_in = 0 
    flow_S_min_in = 0
    speedSum_S_min_in = 0
    # entry ramps
    flow_on_ramp_x12_N = 0
    flow_on_ramp_x12_N_min = 0
    speedSum_on_ramp_x12_N = 0
    flow_on_ramp_x11_S = 0
    flow_on_ramp_x11_S_min = 0
    speedSum_on_ramp_x11_S = 0
    flow_on_ramp_x15_E = 0
    flow_on_ramp_x15_E_min = 0
    speedSum_on_ramp_x15_E = 0
    flow_on_ramp_x16_N = 0
    flow_on_ramp_x16_N_min = 0
    speedSum_on_ramp_x16_N = 0

    # ==== FLOW OUT
    # main sections
    flow_E_min = 0
    speedSum_E_min = 0 
    flow_N_min = 0
    speedSum_N_min = 0
    flow_S_min = 0
    speedSum_S_min = 0 
    # exit ramps
    flow_off_ramp_x13_S = 0
    flow_off_ramp_x13_S_min = 0
    speedSum_off_ramp_x13_S = 0
    flow_off_ramp_x9_N = 0
    flow_off_ramp_x9_N_min = 0
    speedSum_off_ramp_x9_N = 0

    
#    if run>0:
#       loadState(run-1)
#             time.sleep(.05)
    step = 0
    previous_state = None
    previous_action = None
    previous_selected_vsl = None
    dataset_exhausted = False
    while(step < 3600*(1/step_length)):

        if timeID >= min(
            len(X_0224_01_list),
            len(X_0224_02_list),
            len(X_0224_03_list),
            len(X_0224_04_list),
            len(X_0200_01_list),
            len(X_0200_02_list),
            len(X_0200_03_list),
            len(X_0200_04_list),
            len(X_0200_05_list),
            len(X_0200_06_list),
            len(X_0272_01_list),
            len(X_0272_02_list),
            len(X_0272_03_list),
            len(X_0272_04_list)
        ):
            print("Traffic dataset exhausted. timeID:", timeID)
            dataset_exhausted = True
            break

        traci.simulationStep()

        # ========== COLLECT VSL INTERVAL DATA ==========
        current_vsl_vehicles = traci.edge.getLastStepVehicleNumber(vsl_edge)
        current_vsl_occupancy = traci.edge.getLastStepOccupancy(vsl_edge)
        current_vsl_halting = traci.edge.getLastStepHaltingNumber(vsl_edge)

        vsl_occupancy_sum += current_vsl_occupancy
        vsl_halting_sum += current_vsl_halting
        vsl_max_halting = max(vsl_max_halting, current_vsl_halting)
        vsl_vehicle_sum += current_vsl_vehicles
        vsl_interval_steps += 1

        if current_vsl_vehicles > 0:
            current_vsl_speed = traci.edge.getLastStepMeanSpeed(vsl_edge) * 3.6
            if current_vsl_speed >= 0:
                vsl_speed_sum += current_vsl_speed
                vsl_speed_samples += 1
        
        if step%(res_time*(1/step_length))==0:

            #=======================
            # FLOW IN (measurements from SUMO)
            flow_E_in, speed_E_in, oldVehIDs_E_in, newVehIDs_E_in =\
            fn.edgeVehParameters('E_NS5', 'E_NS6', oldVehIDs_E_in)
            flow_E_min_in = flow_E_min_in + flow_E_in
            speedSum_E_min_in = speedSum_E_min_in + speed_E_in

            flow_N_in, speed_N_in, oldVehIDs_N_in, newVehIDs_N_in =\
            fn.edgeVehParameters('N_ES148', 'N_ES149', oldVehIDs_N_in)
            flow_N_min_in = flow_N_min_in + flow_N_in
            speedSum_N_min_in = speedSum_N_min_in + speed_N_in

            flow_S_in, speed_S_in, oldVehIDs_S_in, newVehIDs_S_in =\
            fn.edgeVehParameters('S_NE12', 'S_NE13', oldVehIDs_S_in)
            flow_S_min_in = flow_S_min_in + flow_S_in
            speedSum_S_min_in = speedSum_S_min_in + speed_S_in
        
            # on_ramp_x12_N
            flow_on_ramp_x12_N, speed_on_ramp_x12_N, oldVehIDs_on_ramp_x12_N, newVehIDs_on_ramp_x12_N =\
            fn.edgeVehParameters('ES_N56_onramp1.90', 'ES_N57_onramp1', oldVehIDs_on_ramp_x12_N)
            flow_on_ramp_x12_N_min = flow_on_ramp_x12_N_min + flow_on_ramp_x12_N
            speedSum_on_ramp_x12_N = speedSum_on_ramp_x12_N + speed_on_ramp_x12_N
        
            # on_ramp_x11_S
            flow_on_ramp_x11_S, speed_on_ramp_x11_S, oldVehIDs_on_ramp_x11_S, newVehIDs_on_ramp_x11_S =\
            fn.edgeVehParameters('N_ES152_onramp1.89', 'N_ES152_onramp1.762', oldVehIDs_on_ramp_x11_S)
            flow_on_ramp_x11_S_min = flow_on_ramp_x11_S_min + flow_on_ramp_x11_S
            speedSum_on_ramp_x11_S = speedSum_on_ramp_x11_S + speed_on_ramp_x11_S
        
            # on_ramp_x15_E
            flow_on_ramp_x15_E, speed_on_ramp_x15_E, oldVehIDs_on_ramp_x15_E, newVehIDs_on_ramp_x15_E =\
            fn.edgeVehParameters('E11.196', 'E7', oldVehIDs_on_ramp_x15_E)
            flow_on_ramp_x15_E_min = flow_on_ramp_x15_E_min + flow_on_ramp_x15_E
            speedSum_on_ramp_x15_E = speedSum_on_ramp_x15_E + speed_on_ramp_x15_E
        
            # on_ramp_x16_N
            flow_on_ramp_x16_N, speed_on_ramp_x16_N, oldVehIDs_on_ramp_x16_N, newVehIDs_on_ramp_x16_N =\
            fn.edgeVehParameters('E10.25', 'E10.138', oldVehIDs_on_ramp_x16_N)
            flow_on_ramp_x16_N_min = flow_on_ramp_x16_N_min + flow_on_ramp_x16_N
            speedSum_on_ramp_x16_N = speedSum_on_ramp_x16_N + speed_on_ramp_x16_N

            #================================
            # FLOW OUT (measurements from SUMO)
            flow_E, speed_E, oldVehIDs_out_E, newVehIDs_out_E =\
            fn.edgeVehParameters('SN_E5', 'SN_E6', oldVehIDs_out_E)
            flow_E_min = flow_E_min + flow_E
            speedSum_E_min = speedSum_E_min + speed_E

            flow_N, speed_N, oldVehIDs_out_N, newVehIDs_out_N =\
            fn.edgeVehParameters('ES_N17', 'ES_N18', oldVehIDs_out_N)
            flow_N_min = flow_N_min + flow_N
            speedSum_N_min = speedSum_N_min + speed_N

            flow_S, speed_S, oldVehIDs_out_S, newVehIDs_out_S =\
            fn.edgeVehParameters('EN_S2', 'EN_S3', oldVehIDs_out_S)
            flow_S_min = flow_S_min + flow_S
            speedSum_S_min = speedSum_S_min + speed_S
        
            flow_off_ramp_x13_S, speed_off_ramp_x13_S, oldVehIDs_off_ramp_x13_S, newVehIDs_off_ramp_x13_S =\
            fn.edgeVehParameters('N_ES151_offramp1', 'N_ES151_offramp1.431', oldVehIDs_off_ramp_x13_S)
            flow_off_ramp_x13_S_min = flow_off_ramp_x13_S_min + flow_off_ramp_x13_S
            speedSum_off_ramp_x13_S = speedSum_off_ramp_x13_S + speed_off_ramp_x13_S
        
            flow_off_ramp_x9_N, speed_off_ramp_x9_N, oldVehIDs_off_ramp_x9_N, newVehIDs_off_ramp_x9_N =\
            fn.edgeVehParameters('ES_N11_offramp1', 'ES_N11_offramp1.206', oldVehIDs_off_ramp_x9_N)
            flow_off_ramp_x9_N_min = flow_off_ramp_x9_N_min + flow_off_ramp_x9_N
            speedSum_off_ramp_x9_N = speedSum_off_ramp_x9_N + speed_off_ramp_x9_N


            if step%(60*(1/step_length))==0:
                if step > 0:
                    # ================= DQN VSL STATE =================
                    if vsl_interval_steps > 0:
                        vsl_avg_vehicles = vsl_vehicle_sum / vsl_interval_steps
                        vsl_avg_occupancy = vsl_occupancy_sum / vsl_interval_steps
                        vsl_avg_halting = vsl_halting_sum / vsl_interval_steps
                    else:
                        vsl_avg_vehicles = 0.0
                        vsl_avg_occupancy = 0.0
                        vsl_avg_halting = 0.0

                    if vsl_speed_samples > 0:
                        vsl_avg_speed = vsl_speed_sum / vsl_speed_samples
                    else:
                        vsl_avg_speed = 0.0

                    normalized_vehicles = min(vsl_avg_vehicles / 23.0, 1.0)
                    normalized_speed = min(vsl_avg_speed / 120.0, 1.0)
                    normalized_occupancy = min(vsl_avg_occupancy / 0.1391, 1.0)
                    normalized_halting = min(vsl_max_halting / 10.0, 1.0)

                    vsl_state = [
                        float(normalized_vehicles),
                        float(normalized_speed),
                        float(normalized_occupancy),
                        float(normalized_halting)
                    ]

                    # ================= DQN TRAINING =================
                    if previous_state is not None:
                        congestion_level = (
                            0.45 * normalized_vehicles
                            + 0.35 * normalized_occupancy
                            + 0.20 * normalized_halting
                        )

                        target_speed = 90.0
                        speed_error = min(
                            abs(vsl_avg_speed - target_speed) / target_speed,
                            1.0
                        )

                        previous_speed = previous_state[1] * 120.0
                        speed_stability_penalty = min(
                            abs(vsl_avg_speed - previous_speed) / 120.0,
                            1.0
                        )

                        applied_vsl = vsl_actions[previous_action]

                        if previous_selected_vsl is None:
                            vsl_change_penalty = 0.0
                        else:
                            vsl_change_penalty = min(
                                abs(applied_vsl - previous_selected_vsl) / 60.0,
                                1.0
                            )

                        vsl_congestion_penalty = (
                            congestion_level * (applied_vsl - 60.0) / 60.0
                        )

                        reward = (
                            1.0
                            - 0.35 * speed_error
                            - 0.45 * congestion_level
                            - 0.15 * speed_stability_penalty
                            - 0.15 * vsl_change_penalty
                            - 0.20 * vsl_congestion_penalty
                        )

                        previous_selected_vsl = applied_vsl
                        agent.remember(previous_state, previous_action, reward, vsl_state, False)
                        agent.train(batch_size=32)
                        if len(agent.memory) >= 32 and len(agent.memory) % 30 == 0:
                            torch.save({
                                "model_state_dict": agent.model.state_dict(),
                                "target_model_state_dict": agent.target_model.state_dict(),
                                "optimizer_state_dict": agent.optimizer.state_dict(),
                                "epsilon": agent.epsilon,
                                "train_steps": agent.train_steps,
                                "buffer_size": len(agent.memory)
                            }, "dqn_vsl_adaptive_congestion_checkpoint_seed123.pth")
                            print("DQN CHECKPOINT SAVED | Buffer:", len(agent.memory))
                        with open(log_file, "a", newline="") as f:
                            writer = csv.writer(f)
                            writer.writerow([
                                round(traci.simulation.getTime(), 2),
                                round(vsl_avg_vehicles, 4),
                                round(vsl_avg_speed, 4),
                                round(vsl_avg_occupancy, 4),
                                round(vsl_avg_halting, 4),
                                vsl_max_halting,
                                round(vsl_state[0], 4),
                                round(vsl_state[1], 4),
                                round(vsl_state[2], 4),
                                round(vsl_state[3], 4),
                                previous_action,
                                vsl_actions[previous_action],
                                round(reward, 4),
                                len(agent.memory),
                                round(agent.epsilon, 4)
                            ])
                        print("DQN TRAIN Reward:", round(reward, 3), "Buffer:", len(agent.memory), "Epsilon:", round(agent.epsilon, 3))
                    # ================================================

                    print(
                        "DQN STATE | Time:",
                        round(traci.simulation.getTime()),
                        "| Edge:",
                        vsl_edge,
                        "| Avg Vehicles:",
                        round(vsl_avg_vehicles, 2),
                        "| Avg Speed:",
                        round(vsl_avg_speed, 2),
                        "km/h"
                    )
                    # =================================================
                    # ================= DQN DECISION =================
                    vsl_action = agent.choose_action(vsl_state)
                    selected_vsl = vsl_actions[vsl_action]
                    previous_state = list(vsl_state)
                    previous_action = vsl_action

                    print(
                        "DQN DECISION | Action:",
                        vsl_action,
                        "| Selected VSL:",
                        selected_vsl,
                        "km/h"
                    )
                    # Apply VSL to SUMO
                    vsl_speed_ms = selected_vsl / 3.6
                    vsl_lane_count = traci.edge.getLaneNumber(vsl_edge)

                    for lane_index in range(vsl_lane_count):
                        lane_id = vsl_edge + "_" + str(lane_index)
                        traci.lane.setMaxSpeed(lane_id, vsl_speed_ms)

                    print(
                        "VSL APPLIED | Edge:",
                        vsl_edge,
                        "| Speed limit:",
                        selected_vsl,
                        "km/h"
                    )
                    # Reset interval data for next 60 seconds
                    vsl_speed_sum = 0.0
                    vsl_vehicle_sum = 0
                    vsl_speed_samples = 0
                    vsl_interval_steps = 0
                    vsl_occupancy_sum = 0.0
                    vsl_halting_sum = 0
                    vsl_max_halting = 0
                    # =================================================
                # =================================================
                # store locally (in pandas dataframe) simulation data recorded during the last minute 
                if step>0:
                    q1=X_0224_03[0]+X_0224_03[2]+X_0224_04[0]+X_0224_04[2]
                    q3=X_0272_01[0]+X_0272_01[2]+X_0272_02[0]+X_0272_02[2]
                    q5=X_0200_04[0]+X_0200_04[2]+X_0200_05[0]+X_0200_05[2]+X_0200_06[0]+X_0200_06[2]
                    q2=X_0224_01[0]+X_0224_01[2]+X_0224_02[0]+X_0224_02[2]
                    #===== ok here are detectors named in reversed order (q4 - North in) 'same for q3 (North-out)'
                    q4=X_0272_03[0]+X_0272_03[2]+X_0272_04[0]+X_0272_04[2]
                    #=====
                    q6=X_0200_01[0]+X_0200_01[2]+X_0200_02[0]+X_0200_02[2]+X_0200_03[0]+X_0200_03[2]



                    v = [X_0224_01[1],X_0224_01[3],X_0224_02[1],X_0224_02[3]]
                    x =0.001 + sum(x > 0 for x in v)
                    v_E_ref_in = (X_0224_01[1]+X_0224_01[3]+X_0224_02[1]+X_0224_02[3])/x

                    v = [X_0272_03[1], X_0272_03[3], X_0272_04[1], X_0272_04[3]]
                    x =0.001 + sum(x > 0 for x in v)
                    v_N_ref_in = (X_0272_03[1]+X_0272_03[3]+X_0272_04[1]+X_0272_04[3])/x

                    v = [X_0200_01[1], X_0200_01[3], X_0200_02[1], X_0200_02[3], X_0200_03[1], X_0200_03[3]]
                    x =0.001 + sum(x > 0 for x in v)
                    v_S_ref_in = (X_0200_01[1]+X_0200_01[3]+X_0200_02[1]+X_0200_02[3]+X_0200_03[1]+X_0200_03[3])/x

                    v = [X_0224_03[1], X_0224_03[3], X_0224_04[1], X_0224_04[3]]
                    x =0.001 + sum(x > 0 for x in v)
                    v_E_ref = (X_0224_03[1]+X_0224_03[3]+X_0224_04[1]+X_0224_04[3])/x

                    v = [X_0272_01[1], X_0272_01[3], X_0272_02[1], X_0272_02[3]]
                    x =0.001 + sum(x > 0 for x in v)
                    v_N_ref = (X_0272_01[1]+X_0272_01[3]+X_0272_02[1]+X_0272_02[3])/x

                    v = [X_0200_04[1], X_0200_04[3], X_0200_05[1], X_0200_05[3], X_0200_06[1], X_0200_06[3]]
                    x =0.001 + sum(x > 0 for x in v)
                    v_S_ref = (X_0200_04[1]+X_0200_04[3]+X_0200_05[1]+X_0200_05[3]+X_0200_06[1]+X_0200_06[3])/x


                    controlFile = np.vstack([controlFile,[q2, flow_E_min_in*60,\
                                                          q4, flow_N_min_in*60,\
                                                          q6, flow_S_min_in*60,\
                                                          q1, flow_E_min*60,\
                                                          q3, flow_N_min*60,\
                                                          q5, flow_S_min*60,\
                                                          round(TTS),\
                                                          x12, flow_on_ramp_x12_N_min*60,\
                                                          x11, flow_on_ramp_x11_S_min*60,\
                                                          x15, flow_on_ramp_x15_E_min*60,\
                                                          x16, flow_on_ramp_x16_N_min*60,\
                                                          Xcomplete[12][0], flow_off_ramp_x13_S_min*60,\
                                                          Xcomplete[8][0], flow_off_ramp_x9_N_min*60]])

                
                    flow_E_min_in = 0
                    speedSum_E_min_in = 0
                    flow_N_min_in = 0
                    speedSum_N_min_in = 0
                    flow_S_min_in = 0
                    speedSum_S_min_in = 0
                    flow_E_min = 0
                    speedSum_E_min = 0
                    flow_N_min = 0
                    speedSum_N_min = 0
                    flow_S_min = 0
                    speedSum_S_min = 0
                
                    flow_on_ramp_x12_N_min = 0
                    speedSum_on_ramp_x12_N = 0
                    flow_on_ramp_x11_S_min = 0
                    speedSum_on_ramp_x11_S = 0
                    flow_on_ramp_x15_E_min = 0
                    speedSum_on_ramp_x15_E = 0
                    flow_on_ramp_x16_N_min = 0
                    speedSum_on_ramp_x16_N = 0                
                    flow_off_ramp_x13_S_min = 0
                    speedSum_off_ramp_x13_S = 0
                    flow_off_ramp_x9_N_min = 0
                    speedSum_off_ramp_x9_N = 0

                if timeID >= min(
                    len(X_0224_01_list),
                    len(X_0224_02_list),
                    len(X_0224_03_list),
                    len(X_0224_04_list),
                    len(X_0200_01_list),
                    len(X_0200_02_list),
                    len(X_0200_03_list),
                    len(X_0200_04_list),
                    len(X_0200_05_list),
                    len(X_0200_06_list),
                    len(X_0272_01_list),
                    len(X_0272_02_list),
                    len(X_0272_03_list),
                    len(X_0272_04_list)
                ):
                    print("Traffic dataset exhausted. timeID:", timeID)
                    dataset_exhausted = True
                    break

    #=========== Assigning traffic flow loaded from the external file to specific traffic counter ID, so they can be used by calibrators
                X_0224_01[0]=X_0224_01_list[timeID][0]
                X_0224_01[1]=X_0224_01_list[timeID][1]
                X_0224_01[2]=X_0224_01_list[timeID][2]
                X_0224_01[3]=X_0224_01_list[timeID][3]

                X_0224_02[0]=X_0224_02_list[timeID][0]
                X_0224_02[1]=X_0224_02_list[timeID][1]
                X_0224_02[2]=X_0224_02_list[timeID][2]
                X_0224_02[3]=X_0224_02_list[timeID][3]

                X_0224_03[0]=X_0224_03_list[timeID][0]
                X_0224_03[1]=X_0224_03_list[timeID][1]
                X_0224_03[2]=X_0224_03_list[timeID][2]
                X_0224_03[3]=X_0224_03_list[timeID][3]

                X_0224_04[0]=X_0224_04_list[timeID][0]
                X_0224_04[1]=X_0224_04_list[timeID][1]
                X_0224_04[2]=X_0224_04_list[timeID][2]
                X_0224_04[3]=X_0224_04_list[timeID][3]
    #==========================================================
                X_0200_01[0]=X_0200_01_list[timeID][0] # Flow cars
                X_0200_01[1]=X_0200_01_list[timeID][1] # Speed cars
                X_0200_01[2]=X_0200_01_list[timeID][2] # Flow trucks
                X_0200_01[3]=X_0200_01_list[timeID][3] # Speed Trucks

                X_0200_02[0]=X_0200_02_list[timeID][0]
                X_0200_02[1]=X_0200_02_list[timeID][1]
                X_0200_02[2]=X_0200_02_list[timeID][2]
                X_0200_02[3]=X_0200_02_list[timeID][3]

                X_0200_03[0]=X_0200_03_list[timeID][0]
                X_0200_03[1]=X_0200_03_list[timeID][1]
                X_0200_03[2]=X_0200_03_list[timeID][2]
                X_0200_03[3]=X_0200_03_list[timeID][3]
            
                X_0200_04[0]=X_0200_04_list[timeID][0]
                X_0200_04[1]=X_0200_04_list[timeID][1]
                X_0200_04[2]=X_0200_04_list[timeID][2]
                X_0200_04[3]=X_0200_04_list[timeID][3]
            
                X_0200_05[0]=X_0200_05_list[timeID][0]
                X_0200_05[1]=X_0200_05_list[timeID][1]
                X_0200_05[2]=X_0200_05_list[timeID][2]
                X_0200_05[3]=X_0200_05_list[timeID][3]
            
                X_0200_06[0]=X_0200_06_list[timeID][0]
                X_0200_06[1]=X_0200_06_list[timeID][1]
                X_0200_06[2]=X_0200_06_list[timeID][2]
                X_0200_06[3]=X_0200_06_list[timeID][3]            
    #====================================================================================

                X_0272_03[0]=X_0272_03_list[timeID][0]
                X_0272_03[1]=X_0272_03_list[timeID][1]
                X_0272_03[2]=X_0272_03_list[timeID][2]
                X_0272_03[3]=X_0272_03_list[timeID][3]

                X_0272_04[0]=X_0272_04_list[timeID][0]
                X_0272_04[1]=X_0272_04_list[timeID][1]
                X_0272_04[2]=X_0272_04_list[timeID][2]
                X_0272_04[3]=X_0272_04_list[timeID][3]

                X_0272_01[0]=X_0272_01_list[timeID][0]
                X_0272_01[1]=X_0272_01_list[timeID][1]
                X_0272_01[2]=X_0272_01_list[timeID][2]
                X_0272_01[3]=X_0272_01_list[timeID][3]

                X_0272_02[0]=X_0272_02_list[timeID][0]
                X_0272_02[1]=X_0272_02_list[timeID][1]
                X_0272_02[2]=X_0272_02_list[timeID][2]
                X_0272_02[3]=X_0272_02_list[timeID][3]
    #===============================



                q1=X_0224_03[0]+X_0224_03[2]+X_0224_04[0]+X_0224_04[2]
                q3=X_0272_01[0]+X_0272_01[2]+X_0272_02[0]+X_0272_02[2]
                q5=X_0200_04[0]+X_0200_04[2]+X_0200_05[0]+X_0200_05[2]+X_0200_06[0]+X_0200_06[2]

                q2=X_0224_01[0]+X_0224_01[2]+X_0224_02[0]+X_0224_02[2]
                q4=X_0272_03[0]+X_0272_03[2]+X_0272_04[0]+X_0272_04[2]
                q6=X_0200_01[0]+X_0200_01[2]+X_0200_02[0]+X_0200_02[2]+X_0200_03[0]+X_0200_03[2]


        
				
    # Level of traffic intensities (desired values) for free variables in the flow model. This module is currently developing in order to be self-adjustable.				
                if run == 6 or run == 7:# represents hours of the day
                    target_idx_x6 = 9 # traffic intensity (1-10 levels), based on it Simplex will produce a feasible solution that satisfies (Xcomplete) all flows in the network
                    target_idx_x11 = 0
                    target_idx_x12 = 1 
                    target_idx_x14 = 6 
                    target_idx_x15 = 2 
                    target_idx_x16 = 0
                elif run == 8 or run == 9:
                    target_idx_x6 = 9 
                    target_idx_x11 = 0
                    target_idx_x12 = 1 
                    target_idx_x14 = 3 
                    target_idx_x15 = 2 
                    target_idx_x16 = 0 
                elif run == 10 or run == 11:
                    target_idx_x6 = 9 
                    target_idx_x11 = 1
                    target_idx_x12 = 1 
                    target_idx_x14 = 4 
                    target_idx_x15 = 1 
                    target_idx_x16 = 0                  
                elif run == 12 or run == 13 or run == 14 or run == 15:
                    target_idx_x6 = 5   
                    target_idx_x11 = 0
                    target_idx_x12 = 0
                    target_idx_x14 = 9
                    target_idx_x15 = 0
                    target_idx_x16 = 0
                elif run == 16 or run == 17:  
                    target_idx_x6 = 5     
                    target_idx_x11 = 0
                    target_idx_x12 = 2 
                    target_idx_x14 = 7 
                    target_idx_x15 = 0 
                    target_idx_x16 = 2 
                elif run == 18 or run == 19: 
                    target_idx_x6 = 6  
                    target_idx_x11 = 1
                    target_idx_x12 = 1
                    target_idx_x14 = 7  
                    target_idx_x15 = 0
                    target_idx_x16 = 1  
                elif run == 20 or run == 21: 
                    target_idx_x6 = 6  
                    target_idx_x11 = 1
                    target_idx_x12 = 1
                    target_idx_x14 = 6  
                    target_idx_x15 = 0
                    target_idx_x16 = 1  
                else:
                    target_idx_x6 = 6  
                    target_idx_x11 = 0
                    target_idx_x12 = 0
                    target_idx_x14 = 6  
                    target_idx_x15 = 0
                    target_idx_x16 = 1	

    #============ Simplex: Solving constraint on flow model formulated as LP (searching for positive results) using Simplex
    #Ignore the warnings about inaccurate results from Simplex, since we ran Simplex 2x300 times with random initialization of the cost coefficients, 
    #so some of the linear program formulations may be numerically difficult to solve (Numerical difficulties encountered) with this library (but those are just a few warnings among the 2x300 solutions).
    # Final simulation results may very due to random initialization!!!!

                #start_time = time.time()   
                while True:

                    closest_feasible_X_free_relative_error, target_x6, target_x11, target_x12,\
                                            target_x14, target_x15, target_x16=\
                    fn.restrictedfreeVarRange(q1,q2,q3,q4,q5,q6, num_simplex_runs, target_idx_x6, target_idx_x11,\
                                           target_idx_x12, target_idx_x14, target_idx_x15, target_idx_x16)


                    Xparticular=np.array([[q1],[0],[q5],[q2-q5],[q6-q1],[0],[0],[q2-q1-q5+q6],[q2-q1-q3-q5+q6],\
                                          [q3],[0],[0],[q4],[0],[0],[0]])
                    Xnull1=np.array([[1],[-1],[-1],[1],[-1],[1],[0],[0],[0],[0],[0],[0],[0],[0],[0],[0]])
                    Xnull2=np.array([[-1],[1],[0],[0],[1],[0],[1],[1],[1],[0],[1],[0],[0],[0],[0],[0]])
                    Xnull3=np.array([[0],[0],[0],[0],[0],[0],[0],[0],[1],[-1],[0],[1],[0],[0],[0],[0]])
                    Xnull4=np.array([[-1],[1],[0],[0],[1],[0],[1],[1],[1],[0],[0],[0],[-1],[1],[0],[0]])
                    Xnull5=np.array([[-1],[0],[0],[0],[1],[0],[0],[1],[1],[0],[0],[0],[0],[0],[1],[0]])
                    Xnull6=np.array([[0],[0],[0],[0],[0],[0],[0],[1],[1],[0],[0],[0],[0],[0],[0],[1]])

                    x6 = closest_feasible_X_free_relative_error[0]
                    x11 = closest_feasible_X_free_relative_error[1]
                    x12 = closest_feasible_X_free_relative_error[2]
                    x14 = closest_feasible_X_free_relative_error[3]
                    x15 = closest_feasible_X_free_relative_error[4]
                    x16 = closest_feasible_X_free_relative_error[5]
                    Xcomplete = Xparticular + x6*Xnull1 + x11*Xnull2 + x12*Xnull3 + x14*Xnull4 + x15*Xnull5 + x16*Xnull6
                    #print('Xcomplete', Xcomplete)
                
                    if np.all(Xcomplete >= 0):
                        break
                #print("--- %s seconds ---" % (time.time() - start_time))
    #============= End Simplex

                TTS += (traci.vehicle.getIDCount())*(60/3600)

            
    # Generate (calibrate) traffic flows    
    #================= cali E_NS5
                v_cali_E_NS5_car=[X_0224_01[1]/3.6, X_0224_02[1]/3.6]
                x =0.001 + sum(x > 0 for x in v_cali_E_NS5_car)
                print("TIME CHECK | step:", step,
                        "| step_time:", step * step_length,
                        "| SUMO time:", traci.simulation.getTime())
                traci.calibrator.setFlow("caliCar1_E_NS5_0", step*step_length, (step*step_length)+60, X_0224_01[0]+\
                                        X_0224_02[0], (X_0224_01[1]/3.6 + X_0224_02[1]/3.6)/x,\
                                         'vtype_car1', 'route_cali_E_NS5',\
                                         departLane="free", departSpeed='max')

                v_cali_E_NS5_truck=[X_0224_01[3]/3.6, X_0224_02[3]/3.6]
                x =0.001 + sum(x > 0 for x in v_cali_E_NS5_truck)
                traci.calibrator.setFlow("caliTruck1_E_NS5_0", step*step_length, (step*step_length)+60, X_0224_01[2]+\
                                         X_0224_02[2], (X_0224_01[3]/3.6 + X_0224_02[3]/3.6)/x, 'vtype_truck1', 'route_cali_E_NS5',\
                                         departLane="free", departSpeed='max')

    #================ cali S_NE11  newKK route_cali_S_NE  - route distribution before the border
                v_cali_S_NE11_car=[X_0200_01[1]/3.6, X_0200_02[1]/3.6, X_0200_03[1]/3.6]
                x =0.001 + sum(x > 0 for x in v_cali_S_NE11_car)
                traci.calibrator.setFlow("caliCar1_S_NE11_0", step*step_length, (step*step_length)+60, X_0200_01[0]+\
                                         X_0200_02[0]+X_0200_03[0], (X_0200_01[1]/3.6 + X_0200_02[1]/3.6 + X_0200_03[1]/3.6)/x,\
                                         'vtype_car1', 'route_cali_S_NE11',\
                                         departLane="free", departSpeed='max')

                v_cali_S_NE11_truck=[X_0200_01[3]/3.6, X_0200_02[3]/3.6, X_0200_03[3]/3.6]
                x =0.001 + sum(x > 0 for x in v_cali_S_NE11_truck)
                traci.calibrator.setFlow("caliTruck1_S_NE11_0", step*step_length, (step*step_length)+60, X_0200_01[2]+\
                                         X_0200_02[2]+X_0200_03[2], (X_0200_01[3]/3.6 + X_0200_02[3]/3.6 + X_0200_03[3]/3.6)/x,\
                                         'vtype_truck1', 'route_cali_S_NE11',\
                                         departLane="free", departSpeed='max')



    #================= cali N_ES147
                v_cali_N_ES147_car=[X_0272_03[1]/3.6, X_0272_04[1]/3.6]
                x =0.001 + sum(x > 0 for x in v_cali_N_ES147_car)
                traci.calibrator.setFlow("caliCar1_N_ES147_0", step*step_length, (step*step_length)+60, X_0272_03[0]+\
                                         X_0272_04[0], (X_0272_03[1]/3.6 + X_0272_04[1]/3.6)/x,\
                                         'vtype_car1', 'route_cali_N_ES147',\
                                         departLane="free", departSpeed='max')


                v_cali_N_ES147_truck=[X_0272_03[3]/3.6, X_0272_04[3]/3.6]
                x =0.001 + sum(x > 0 for x in v_cali_N_ES147_truck)
                traci.calibrator.setFlow("caliTruck1_N_ES147_0", step*step_length, (step*step_length)+60, X_0272_03[2]+\
                                         X_0272_04[2], (X_0272_03[3]/3.6 + X_0272_04[3]/3.6)/x,\
                                         'vtype_truck1', 'route_cali_N_ES147',\
                                         departLane="free", departSpeed='max')


    #                 departPos="free"
    # ================ cali caliCar1_N_ES_onRamp1 (N_ES153)"
                traci.calibrator.setFlow("caliCar1_N_ES_onRamp1", step*step_length, (step*step_length)+60,\
                                         x11,\
                                         22.22, 'vtype_car1', 'route_cali_N_ES152_onRamp1',\
                                         departLane="free", departSpeed='max')

                traci.calibrator.setFlow("caliTruck1_N_ES_onRamp1", step*step_length, (step*step_length)+60,\
                                         0,\
                                         22.22, 'vtype_truck1', 'route_cali_N_ES152_onRamp1',\
                                         departLane="free", departSpeed='max')


    #================ cali onRamp1 ES_N
                traci.calibrator.setFlow("caliCar1_ES_N_onRamp1", step*step_length, (step*step_length)+60,\
                                         x12,\
                                         22.22, 'vtype_car1', 'route_cali_ES_N56_onRamp1',\
                                         departLane="free", departSpeed='max')

                traci.calibrator.setFlow("caliTruck1_ES_N_onRamp1", step*step_length, (step*step_length)+60,\
                                         0,\
                                         22.22, 'vtype_truck1', 'route_cali_ES_N56_onRamp1',\
                                         departLane="free", departSpeed='max')   
        
        
    #================ cali onRamp x15_E
                traci.calibrator.setFlow("caliCar1_x15_E_onRamp", step*step_length, (step*step_length)+60,\
                                         x15,\
                                         22.22, 'vtype_car1', 'route_cali_x15_E_onRamp',\
                                         departLane="free", departSpeed='max')

                traci.calibrator.setFlow("caliTruck1_x15_E_onRamp", step*step_length, (step*step_length)+60,\
                                         0,\
                                         22.22, 'vtype_truck1', 'route_cali_x15_E_onRamp',\
                                         departLane="free", departSpeed='max') 
        
        
    #================ cali onRamp x16_N
                traci.calibrator.setFlow("caliCar1_x16_N_onRamp", step*step_length, (step*step_length)+60,\
                                         x16,\
                                         22.22, 'vtype_car1', 'route_cali_x16_N_onRamp',\
                                         departLane="free", departSpeed='max')

                traci.calibrator.setFlow("caliTruck1_x16_N_onRamp", step*step_length, (step*step_length)+60,\
                                         0,\
                                         22.22, 'vtype_truck1', 'route_cali_x16_N_onRamp',\
                                         departLane="free", departSpeed='max')         

                if step % 3600 == 0:
                    print("RUN:", run + 1, "| STEP:", step, "| TIMEID:", timeID)

                timeID += 1
    #================ Route distributions             
                if q2 != 0:
                    Px4 = (np.round(10*(Xcomplete[3])/q2))*10
                    #print(Px4, Xcomplete[3], q2)
                    Px3 = (100 - Px4)
                else:
                    Px4=50
                    Px3 = (100 - Px4)

                if Xcomplete[7] !=0:
                    Px10 = (np.round(10*(Xcomplete[9])/Xcomplete[7]))*10
                    #print(Px10, Xcomplete[9], Xcomplete[7])
                    Px9 = (100 - Px10)
                else:
                    Px10=50
                    Px9 = (100 - Px10)

                if q4 != 0:
                    Px13 = (np.round(10*(Xcomplete[12])/q4))*10
                    #print(Px13, Xcomplete[12], q4)
                    Px14 = (100 - Px13)
                else:
                    Px13=50
                    Px14 = (100 - Px13)

                if Xcomplete[6] != 0:
                    Px2 = (np.round(10*(Xcomplete[1])/Xcomplete[6]))*10
                    #print(Px2, Xcomplete[1], Xcomplete[6])
                    Px6 = (100 - Px2)
                else:
                    Px2=50
                    Px6 = (100 - Px2)

                if q6 !=0:
                    Px5 = (np.round(10*(Xcomplete[4])/q6))*10
                    #print(Px5, Xcomplete[4], q6)
                    Px1 = (100 - Px5)
                else:
                    Px5=50
                    Px1 = (100 - Px5)       

                edgeStart1="E_NS"
                r_dist1="routedist_E_NS_"+str(int(Px4))+"_"+str(int(Px3))
                edgeStart2="ES_N_Router"
                r_dist2="routedist_ES_N_Router123toRouter3_"+str(int(Px10))+"_"+str(int(Px9))
                edgeStart3="N_S_Router"              
                r_dist3="routedist_N_S_Router3toRouter123_"+str(int(Px14))+"_"+str(int(Px13))
                edgeStart4="N_SE"
                r_dist4="routedist_N_SE_"+str(int(Px2))+"_"+str(int(Px6))
                edgeStart5="EN_S" 
                r_dist5="routedist_equal_EN_S_border"
                edgeStart6="S_NE"
                r_dist6="routedist_S_NE_"+str(int(Px5))+"_"+str(int(Px1))
            
    #================ Route distributions End            

    #========== This block eventually adds routing flags to vehicles, once routed through the network, flags, and vehicles are removed from this check 
            if step%(res_time*(1/step_length))==0:
    
                if step%(60*(1/step_length))==0:
                    sim_time = round(traci.simulation.getTime())
                    if step==0:
                
                        temp_r_dist1 = []
                        temp_r_dist2 = []
                        temp_r_dist3 = []
                        temp_r_dist4 = []
                        temp_r_dist5 = []
                        temp_r_dist6 = []
                    
                        current_routes_dist = [r_dist1, r_dist2, r_dist3, r_dist4, r_dist5, r_dist6]
                    
                        temp_r_dist1.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist1], [sim_time]])
                        temp_r_dist2.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist2], [sim_time]])
                        temp_r_dist3.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist3], [sim_time]])
                        temp_r_dist4.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist4], [sim_time]])
                        temp_r_dist5.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist5], [sim_time]])
                        temp_r_dist6.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist6], [sim_time]])
                    else:
                        if len(temp_r_dist1[0][0]) != 0:
                            perm_r_dist1.append(temp_r_dist1[0])
                        temp_r_dist1 = []
                        current_routes_dist = [r_dist1, r_dist2, r_dist3, r_dist4, r_dist5, r_dist6]
                        temp_r_dist1.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist1], [sim_time]])
                    
                        if len(temp_r_dist2[0][0]) != 0:
                            perm_r_dist2.append(temp_r_dist2[0])
                        temp_r_dist2 = []
                        current_routes_dist = [r_dist1, r_dist2, r_dist3, r_dist4, r_dist5, r_dist6]
                        temp_r_dist2.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist2], [sim_time]])
                    
                        if len(temp_r_dist3[0][0]) != 0:
                            perm_r_dist3.append(temp_r_dist3[0])
                        temp_r_dist3 = []
                        current_routes_dist = [r_dist1, r_dist2, r_dist3, r_dist4, r_dist5, r_dist6]
                        temp_r_dist3.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist3], [sim_time]])
                    
                        if len(temp_r_dist4[0][0]) != 0:
                            perm_r_dist4.append(temp_r_dist4[0])
                        temp_r_dist4 = []
                        current_routes_dist = [r_dist1, r_dist2, r_dist3, r_dist4, r_dist5, r_dist6]
                        temp_r_dist4.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist4], [sim_time]])
                    
                        if len(temp_r_dist5[0][0]) != 0:
                            perm_r_dist5.append(temp_r_dist5[0])
                        temp_r_dist5 = []
                        current_routes_dist = [r_dist1, r_dist2, r_dist3, r_dist4, r_dist5, r_dist6]
                        temp_r_dist5.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist5], [sim_time]])
                    
                        if len(temp_r_dist6[0][0]) != 0:
                            perm_r_dist6.append(temp_r_dist6[0])
                        temp_r_dist6 = []
                        current_routes_dist = [r_dist1, r_dist2, r_dist3, r_dist4, r_dist5, r_dist6]
                        temp_r_dist6.append([newVehIDs_E_in + newVehIDs_N_in + newVehIDs_S_in + newVehIDs_on_ramp_x12_N +\
                                         newVehIDs_on_ramp_x11_S + newVehIDs_on_ramp_x15_E + newVehIDs_on_ramp_x16_N,\
                                             [r_dist6], [sim_time]])
                    
                
        
                for v_id in newVehIDs_E_in:
                    temp_r_dist1[0][0].append(v_id)
                    temp_r_dist2[0][0].append(v_id)
                    temp_r_dist3[0][0].append(v_id)
                    temp_r_dist4[0][0].append(v_id)
                    temp_r_dist5[0][0].append(v_id)
                    temp_r_dist6[0][0].append(v_id)
                for v_id in newVehIDs_N_in:
                    temp_r_dist1[0][0].append(v_id)
                    temp_r_dist2[0][0].append(v_id)
                    temp_r_dist3[0][0].append(v_id)
                    temp_r_dist4[0][0].append(v_id)
                    temp_r_dist5[0][0].append(v_id)
                    temp_r_dist6[0][0].append(v_id)
                for v_id in newVehIDs_S_in:
                    temp_r_dist1[0][0].append(v_id)
                    temp_r_dist2[0][0].append(v_id)
                    temp_r_dist3[0][0].append(v_id)
                    temp_r_dist4[0][0].append(v_id)
                    temp_r_dist5[0][0].append(v_id)
                    temp_r_dist6[0][0].append(v_id)
                for v_id in newVehIDs_on_ramp_x12_N:
                    temp_r_dist1[0][0].append(v_id)
                    temp_r_dist2[0][0].append(v_id)
                    temp_r_dist3[0][0].append(v_id)
                    temp_r_dist4[0][0].append(v_id)
                    temp_r_dist5[0][0].append(v_id)
                    temp_r_dist6[0][0].append(v_id)
                for v_id in newVehIDs_on_ramp_x11_S:
                    temp_r_dist1[0][0].append(v_id)
                    temp_r_dist2[0][0].append(v_id)
                    temp_r_dist3[0][0].append(v_id)
                    temp_r_dist4[0][0].append(v_id)
                    temp_r_dist5[0][0].append(v_id)
                    temp_r_dist6[0][0].append(v_id)
                for v_id in newVehIDs_on_ramp_x15_E:
                    temp_r_dist1[0][0].append(v_id)
                    temp_r_dist2[0][0].append(v_id)
                    temp_r_dist3[0][0].append(v_id)
                    temp_r_dist4[0][0].append(v_id)
                    temp_r_dist5[0][0].append(v_id)
                    temp_r_dist6[0][0].append(v_id)            
                for v_id in newVehIDs_on_ramp_x16_N:
                    temp_r_dist1[0][0].append(v_id)
                    temp_r_dist2[0][0].append(v_id)
                    temp_r_dist3[0][0].append(v_id)
                    temp_r_dist4[0][0].append(v_id)
                    temp_r_dist5[0][0].append(v_id)
                    temp_r_dist6[0][0].append(v_id)

    #========== adds routing flags End            
            
    # routeDinamically  (DFC mechanism)
                if step>0:
                    if sim_time % C == 0:
                        vehIDs_all = traci.vehicle.getIDList()
        # ========== assign routes to veh coming from east (E) in direction north-south (NS) "Router1"
        #(given the probability dist. model)
        #             r_dist1="routedist_E_NS_"+str(int(Px4))+"_"+str(int(Px3))
                    temp_r_dist1, perm_r_dist1 = fn.routingDinamically("E_NS5", "E_NS6", r_dist1,\
                                                                         temp_r_dist1,\
                                                                         perm_r_dist1,\
                                                                         edgeStart1, C, sim_time, vehIDs_all)

        #=========== assign routes to veh coming from east (E) and south (S) in direction north (N) "Router123"
                    # to off ramp1 (direction north)
                    #(given the probability dist. model)
        #             r_dist2="routedist_ES_N_Router123toRouter3_"+str(int(Px10))+"_"+str(int(Px9))
                    temp_r_dist2, perm_r_dist2 = fn.routingDinamically("ES_N6", "ES_N7", r_dist2,\
                                                                         temp_r_dist2,\
                                                                         perm_r_dist2,\
                                                                         edgeStart2, C, sim_time, vehIDs_all)

        #=========== assign routes to veh coming from north (N) in direction Ramp1 and "Router123"
                    #(given the probability dist. model)
        #             r_dist3="routedist_N_S_Router3toRouter123_"+str(int(Px14))+"_"+str(int(Px13))
                    temp_r_dist3, perm_r_dist3 = fn.routingDinamically("N_ES148", "N_ES149", r_dist3,\
                                                                         temp_r_dist3,\
                                                                         perm_r_dist3,\
                                                                         edgeStart3, C, sim_time, vehIDs_all)

        #=========== assign routes to veh coming from north (N) in direction south (S) and east (E)"
                    #(given the probability dist. model)
        #             r_dist4="routedist_N_SE_"+str(int(Px2))+"_"+str(int(Px6))
                    temp_r_dist4, perm_r_dist4 = fn.routingDinamically("N_ES158", "N_ES159", r_dist4,\
                                                                         temp_r_dist4,\
                                                                         perm_r_dist4,\
                                                                         edgeStart4, C, sim_time, vehIDs_all)

        #=========== border flows handlers:
                    # assign routes to veh coming to the border (direction France) "Router2"
                    # equal probability distribution)
        #             r_dist5="routedist_equal_EN_S_border"
                    temp_r_dist5, perm_r_dist5 = fn.routingDinamically("EN_S1", "EN_S1.136", r_dist5,\
                                                                         temp_r_dist5,\
                                                                         perm_r_dist5,\
                                                                         edgeStart5, C, sim_time, vehIDs_all)
        #             fn.changeVehTargetEdge("EN_S1", "EN_S1.136", oldVehIDs_EN_S1, "EN_S12")

                    # assign routes to veh from the flow coming out from the border (direction Geneve) "Router2"
                    #(given the probability dist. model)
        #             r_dist6="routedist_S_NE_"+str(int(Px5))+"_"+str(int(Px1))
                    temp_r_dist6, perm_r_dist6 = fn.routingDinamically("S_NE12", "S_NE13", r_dist6,\
                                                                         temp_r_dist6,\
                                                                         perm_r_dist6,\
                                                                         edgeStart6, C, sim_time, vehIDs_all)
                
                    vehIDs_all = []
    #============ END dinamicRouting

    #======== SIM SPEED: slow down or speed up dynamically simulation speed execution (regarding step_length parameter)      
            time.sleep(time_sleep)        
            #time.sleep(0.25) 
    #======== SIM SPEED End        
    

    #========= Write results
            if step == 3600*(1/step_length)-1:
                df=pd.DataFrame({'f_E_in_ref': controlFile[1:,0], 'f_E_in': controlFile[1:,1],\
                                 'f_N_in_ref': controlFile[1:,2], 'f_N_in': controlFile[1:,3],\
                                 'f_S_in_ref': controlFile[1:,4], 'f_S_in': controlFile[1:,5],\
                                 'f_E_out_ref': controlFile[1:,6], 'f_E_out': controlFile[1:,7],\
                                 'f_N_out_ref': controlFile[1:,8], 'f_N_out': controlFile[1:,9],\
                                 'f_S_out_ref': controlFile[1:,10], 'f_S_out': controlFile[1:,11],\
                                 'TTS': controlFile[1:,12],\
                                 'f_on_ramp_x12_N_ref': controlFile[1:,13], 'f_on_ramp_x12_N': controlFile[1:,14],\
                                 'f_on_ramp_x11_S_ref': controlFile[1:,15], 'f_on_ramp_x11_S': controlFile[1:,16],\
                                 'f_on_ramp_x15_E_ref': controlFile[1:,17], 'f_on_ramp_x15_E': controlFile[1:,18],\
                                 'f_on_ramp_x16_N_ref': controlFile[1:,19], 'f_on_ramp_x16_N': controlFile[1:,20],\
                                 'f_off_ramp_x13_S_ref': controlFile[1:,21], 'f_off_ramp_x13_S': controlFile[1:,22],\
                                 'f_off_ramp_x9_N_ref': controlFile[1:,23], 'f_off_ramp_x9_N': controlFile[1:,24]})
            
                #saveState(run)  # one can save simulation state e.g., each hour (simulation can be thus reloaded and simulated from this point in time)
                TTS=0
                save_data_time = timestamp[run-1][0]
                df.to_excel(path_data+"cF"+save_data_time+".xlsx", index = False)
                controlFile = np.zeros((1,25))
                run+=1
 
 
        step += 1
    print(
        "END OF SUMO SESSION | RUN:", run + 1,
        "| STEP:", step,
        "| TIMEID:", timeID,
        "| DATASET EXHAUSTED:", dataset_exhausted
    )

    
    traci.close()

    if dataset_exhausted:
        print("Stopping training because the traffic dataset ended.")
        break  

# ================= SAVE DQN MODEL =================
torch.save({
    "model_state_dict": agent.model.state_dict(),
    "target_model_state_dict": agent.target_model.state_dict(),
    "optimizer_state_dict": agent.optimizer.state_dict(),
    "epsilon": agent.epsilon,
    "train_steps": agent.train_steps
}, "dqn_vsl_adaptive_congestion_model_seed123.pth")
print("DQN model saved: dqn_vsl_adaptive_congestion_model_seed123.pth")
# ==================================================






