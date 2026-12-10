"""Default-deny, inference-only evaluation for a prepared SUMO dataset."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dqn_prepared_evaluation_support import (
    EvaluationMetrics,
    assert_output_isolated,
    load_inference_policy,
    load_validated_evaluation_payload,
    plan_evaluation_run,
    select_greedy_action,
    validate_evaluation_contract,
    write_run_local_sumocfg,
    write_evaluation_summary,
)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PREPARED_DATASET = (
    BASE_DIR / "prepared_dataset_runs"
    / "600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0"
    / "prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json"
)
DEFAULT_MODEL = (
    BASE_DIR / "prepared_dataset_runs"
    / "600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5"
    / "simulation_outputs" / "dqn_vsl_reward_v2_model.pth"
)
DEFAULT_OUTPUT_ROOT = BASE_DIR / "prepared_dataset_evaluations"


def _parser():
    parser = argparse.ArgumentParser(
        description="Validate a trained DQN and prepared payload; dry-run by default."
    )
    parser.add_argument(
        "--prepared-dataset", default=str(DEFAULT_PREPARED_DATASET),
        help="Existing validated JSON payload; the workbook is never loaded.",
    )
    parser.add_argument("--model", default=str(DEFAULT_MODEL), help="Trained model checkpoint path.")
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument(
        "--execute", action="store_true",
        help="Explicitly authorize starting SUMO for this evaluation.",
    )
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    dataset_config_path = BASE_DIR / "dataset_config.json"
    simulation_config_path = BASE_DIR / "simulation_config.json"
    records, labels, metadata, _dataset_config, simulation_config = (
        load_validated_evaluation_payload(
            args.prepared_dataset,
            dataset_config_path,
            simulation_config_path,
            BASE_DIR,
        )
    )
    architecture = validate_evaluation_contract(simulation_config)
    model_path = Path(args.model).expanduser().resolve()
    if not model_path.is_file():
        raise FileNotFoundError(
            f"Trained DQN model is not a regular file: {model_path}"
        )
    run_directory, output_directory = plan_evaluation_run(
        args.output_root, metadata["dataset_id"]
    )
    assert_output_isolated(run_directory, model_path, args.prepared_dataset)

    print("Prepared dataset:", Path(args.prepared_dataset).resolve())
    print("Dataset ID:", metadata["dataset_id"])
    print("Model:", model_path)
    print("Verified architecture:", architecture)
    print("Detector count:", len(records))
    print("Records per detector:", len(next(iter(records.values()))))
    print("Reporting labels:", len(labels))
    print("Planned evaluation output:", output_directory)
    if not args.execute:
        print(
            "Dry-run preflight passed. Checkpoint weights were not loaded and SUMO "
            "was not started; pass --execute to authorize evaluation."
        )
        return 0

    # Weight loading also validates the saved state-dictionary dimensions. Keep
    # it after all non-loading preflight checks and before creating output paths.
    policy_model = load_inference_policy(model_path, simulation_config)

    run_directory.mkdir(parents=True, exist_ok=False)
    output_directory.mkdir(exist_ok=False)
    if any(output_directory.iterdir()):
        raise RuntimeError(f"New evaluation output directory is not empty: {output_directory}")
    _execute_evaluation_simulation(
        records, labels, output_directory, metadata["dataset_id"],
        policy_model, Path(args.model).name,
    )
    return 0


def _execute_evaluation_simulation(
    prepared_records, reporting_labels_input, output_directory,
    dataset_id, policy_model, model_filename,
):
    # This branch is reachable only after main receives explicit --execute.
    import sys
    import time
    import random
    import csv
    import numpy as np
    import pandas as pd
    import torch

    if not os.environ.get("SUMO_HOME"):
        raise RuntimeError("SUMO_HOME must be set before an authorized evaluation.")
    sumo_tools = str(Path(os.environ["SUMO_HOME"]) / "tools")
    if sumo_tools not in sys.path:
        sys.path.append(sumo_tools)
    import traci
    from traci import connection
    import functions_DT_GE_live24h as fn
    from simulation_dataset_input import prepare_sumo_detector_output_files
    # ================= CONFIGURATION LOADING =================
    
    BASE_DIR = Path(__file__).resolve().parent
    
    with open(BASE_DIR / "network_config.json", encoding="utf-8-sig") as f:
        network_config = json.load(f)
    
    with open(BASE_DIR / "simulation_config.json", encoding="utf-8-sig") as f:
        simulation_config = json.load(f)
    
    # Load an explicitly supplied payload before DQN/log setup. Invalid payloads
    # fail here and cannot fall back to workbook loading.
    prepared_dataset_input = (
        prepared_records, reporting_labels_input, output_directory
    )
    
    SEED = simulation_config["dqn_random_seed"]
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    
    sumocfg_path = BASE_DIR / network_config["sumocfg"]
    
    calibrator_input_mapping = network_config["calibrator_input_mapping"]
    calibrator_groups = network_config["calibrator_groups"]
    
    cali_E_NS = calibrator_groups[0]
    cali_S_NE = calibrator_groups[1]
    cali_N_ES = calibrator_groups[2]
    cali_N_ES_ramp = calibrator_groups[3]
    cali_ES_N_ramp = calibrator_groups[4]
    cali_x15_E_ramp = calibrator_groups[5]
    cali_x16_N_ramp = calibrator_groups[6]
    
    sumoBinary = simulation_config["sumo_executable"]
    
    northbound_edges = network_config["traffic_measurement_edges"]["northbound"]
    
    sumoCmd = [
        sumoBinary,
        "-c", str(sumocfg_path),
        "--seed", str(simulation_config["random_seed"])
    ]
    def calculate_calibrator_inputs(traffic_data, detector_names, time_index):
        records = []
    
        for detector_name in detector_names:
            if detector_name not in traffic_data:
                raise ValueError(
                    f"Calibrator input detector not found: {detector_name}"
                )
    
            if time_index < 0 or time_index >= len(traffic_data[detector_name]):
                raise IndexError(
                    f"Time index {time_index} unavailable for {detector_name}"
                )
    
            records.append(traffic_data[detector_name][time_index])
    
        car_flow = sum(record[0] for record in records)
        truck_flow = sum(record[2] for record in records)
    
        car_speeds = [record[1] / 3.6 for record in records]
        truck_speeds = [record[3] / 3.6 for record in records]
    
        car_denominator = 0.001 + sum(speed > 0 for speed in car_speeds)
        truck_denominator = 0.001 + sum(speed > 0 for speed in truck_speeds)
    
        car_speed = sum(car_speeds) / car_denominator
        truck_speed = sum(truck_speeds) / truck_denominator
    
        return car_flow, car_speed, truck_flow, truck_speed
    
    if simulation_config["start_simulation"]:
        sumoCmd.append("--start")
    
    if simulation_config["quit_on_end"]:
        sumoCmd.append("--quit-on-end")
    
    prepared_output_dir = prepared_dataset_input[2]
    path_data = str(prepared_output_dir) + os.sep
    additional_files, _detector_output_targets = prepare_sumo_detector_output_files(
        sumocfg_path, prepared_output_dir
    )
    run_local_sumocfg = write_run_local_sumocfg(
        sumocfg_path, prepared_output_dir, additional_files
    )
    sumoCmd[2] = str(run_local_sumocfg)
    sumoCmd.extend(["--log", str(prepared_output_dir / "sumo.log")])
    
    # ================= SIMULATION SETTINGS =================
    
    hours = simulation_config["simulation_duration_hours"]
    run = 0
    num_simplex_runs = simulation_config["num_simplex_runs"]
    res_time = simulation_config["measurement_interval_seconds"]
    decision_interval = simulation_config["decision_interval_seconds"]
    
    TTS = 0
    
    # ================= DQN VSL AGENT =================
    
    vsl_edge = simulation_config["vsl"]["control_edge"]
    vsl_actions = simulation_config["vsl"]["actions"]
    
    previous_state = None
    previous_action = None
    
    # ================= DQN EVALUATION LOG =================
    log_file = prepared_output_dir / "dqn_prepared_evaluation_log.csv"
    with log_file.open("x", newline="", encoding="utf-8") as log_handle:
        csv.writer(log_handle).writerow([
            "time", "avg_vehicles", "avg_speed", "state_vehicles", "state_speed",
            "action", "vsl", "reward"
        ])
    # ======================================================
    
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
    vsl_speed_samples = 0
    vsl_interval_steps = 0
    # =====================================================
    # for routers
    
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
    
    # Load and standardize traffic data
    from traffic_group_calculator import TrafficGroupCalculator
    
    traffic_calculator = TrafficGroupCalculator(
        str(BASE_DIR / "traffic_group_config.json")
    )
    
    traffic_data, reporting_labels, _ = prepared_dataset_input
    
    traffic_calculator.validate_detectors(traffic_data)
    
    # Payload records are already standardized and adapter-validated.
    sumo_traffic_data = traffic_data
    
    dataset_length = min(len(records) for records in sumo_traffic_data.values())
    traffic_values = traffic_calculator.calculate(traffic_data, timeID)
    
    timestamp = [[t] for t in reporting_labels]
    
    
    
    print("Generic dataset input and SUMO data validation completed.")
    
    print("DEBUG after dataset input:", connection._connections.keys())
    
    step_length = simulation_config["step_length"] # sim. step length tested for one of this values (0.1, 0.2, 0.25, 0.5). Must be equal to step length specified in .sumocfg file 
    time_sleep = simulation_config["simulation_sleep_seconds"] # you can control simulation speed execution (only for SCENARIO-II), for live simulation (SCENARIO-I) it should be equal to simulation step length
    
    metrics = EvaluationMetrics(dataset_id, model_filename)
    
    while(run<hours):
        if timeID >= dataset_length:
            print("24-hour traffic dataset completed.")
            print("Final timeID:", timeID)
            break
    
        from traci import connection
        print("\n====================================")
        print("EVALUATION HOUR:", run + 1, "/", hours)
        print("====================================")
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
        while(step <= simulation_config["seconds_per_hour"]*(1/step_length)):
            traci.simulationStep()
    
            # ========== COLLECT VSL INTERVAL DATA ==========
            current_vsl_vehicles = traci.edge.getLastStepVehicleNumber(vsl_edge)
    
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
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["eastbound"], oldVehIDs_E_in)
                flow_E_min_in = flow_E_min_in + flow_E_in
                speedSum_E_min_in = speedSum_E_min_in + speed_E_in
    
                flow_N_in, speed_N_in, oldVehIDs_N_in, newVehIDs_N_in =\
                fn.edgeVehParameters(northbound_edges[0], northbound_edges[1], oldVehIDs_N_in)
                flow_N_min_in = flow_N_min_in + flow_N_in
                speedSum_N_min_in = speedSum_N_min_in + speed_N_in
    
                flow_S_in, speed_S_in, oldVehIDs_S_in, newVehIDs_S_in =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["southbound"], oldVehIDs_S_in)
                flow_S_min_in = flow_S_min_in + flow_S_in
                speedSum_S_min_in = speedSum_S_min_in + speed_S_in
            
                # on_ramp_x12_N
                flow_on_ramp_x12_N, speed_on_ramp_x12_N, oldVehIDs_on_ramp_x12_N, newVehIDs_on_ramp_x12_N =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["on_ramp_x12_N"], oldVehIDs_on_ramp_x12_N)
                flow_on_ramp_x12_N_min = flow_on_ramp_x12_N_min + flow_on_ramp_x12_N
                speedSum_on_ramp_x12_N = speedSum_on_ramp_x12_N + speed_on_ramp_x12_N
            
                # on_ramp_x11_S
                flow_on_ramp_x11_S, speed_on_ramp_x11_S, oldVehIDs_on_ramp_x11_S, newVehIDs_on_ramp_x11_S =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["on_ramp_x11_S"], oldVehIDs_on_ramp_x11_S)
                flow_on_ramp_x11_S_min = flow_on_ramp_x11_S_min + flow_on_ramp_x11_S
                speedSum_on_ramp_x11_S = speedSum_on_ramp_x11_S + speed_on_ramp_x11_S
            
                # on_ramp_x15_E
                flow_on_ramp_x15_E, speed_on_ramp_x15_E, oldVehIDs_on_ramp_x15_E, newVehIDs_on_ramp_x15_E =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["on_ramp_x15_E"], oldVehIDs_on_ramp_x15_E)
                flow_on_ramp_x15_E_min = flow_on_ramp_x15_E_min + flow_on_ramp_x15_E
                speedSum_on_ramp_x15_E = speedSum_on_ramp_x15_E + speed_on_ramp_x15_E
            
                # on_ramp_x16_N
                flow_on_ramp_x16_N, speed_on_ramp_x16_N, oldVehIDs_on_ramp_x16_N, newVehIDs_on_ramp_x16_N =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["on_ramp_x16_N"], oldVehIDs_on_ramp_x16_N)
                flow_on_ramp_x16_N_min = flow_on_ramp_x16_N_min + flow_on_ramp_x16_N
                speedSum_on_ramp_x16_N = speedSum_on_ramp_x16_N + speed_on_ramp_x16_N
    
                #================================
                # FLOW OUT (measurements from SUMO)
                flow_E, speed_E, oldVehIDs_out_E, newVehIDs_out_E =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["outgoing_east"], oldVehIDs_out_E)
                flow_E_min = flow_E_min + flow_E
                speedSum_E_min = speedSum_E_min + speed_E
    
                flow_N, speed_N, oldVehIDs_out_N, newVehIDs_out_N =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["outgoing_north"], oldVehIDs_out_N)
                flow_N_min = flow_N_min + flow_N
                speedSum_N_min = speedSum_N_min + speed_N
    
                flow_S, speed_S, oldVehIDs_out_S, newVehIDs_out_S =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["outgoing_south"], oldVehIDs_out_S)
                flow_S_min = flow_S_min + flow_S
                speedSum_S_min = speedSum_S_min + speed_S
            
                flow_off_ramp_x13_S, speed_off_ramp_x13_S, oldVehIDs_off_ramp_x13_S, newVehIDs_off_ramp_x13_S =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["off_ramp_x13_S"], oldVehIDs_off_ramp_x13_S)
                flow_off_ramp_x13_S_min = flow_off_ramp_x13_S_min + flow_off_ramp_x13_S
                speedSum_off_ramp_x13_S = speedSum_off_ramp_x13_S + speed_off_ramp_x13_S
            
                flow_off_ramp_x9_N, speed_off_ramp_x9_N, oldVehIDs_off_ramp_x9_N, newVehIDs_off_ramp_x9_N =\
                fn.edgeVehParameters(*network_config["traffic_measurement_edges"]["off_ramp_x9_N"], oldVehIDs_off_ramp_x9_N)
                flow_off_ramp_x9_N_min = flow_off_ramp_x9_N_min + flow_off_ramp_x9_N
                speedSum_off_ramp_x9_N = speedSum_off_ramp_x9_N + speed_off_ramp_x9_N
    
    
                if step%(decision_interval*(1/step_length))==0:
                    if step > 0 and (
                        step < simulation_config["seconds_per_hour"]*(1/step_length)
                        or run + 1 < hours
                    ):
                        timeID += 1
                        if timeID < dataset_length:
                            traffic_values = traffic_calculator.calculate(
                                traffic_data, timeID
                            )
    
                    if step > 0:
                        # ================= DQN VSL STATE =================
                        if vsl_interval_steps > 0:
                            vsl_avg_vehicles = vsl_vehicle_sum / vsl_interval_steps
                        else:
                            vsl_avg_vehicles = 0.0
    
                        if vsl_speed_samples > 0:
                            vsl_avg_speed = vsl_speed_sum / vsl_speed_samples
                        else:
                            vsl_avg_speed = 0.0
    
                        normalized_vehicles = min(vsl_avg_vehicles / simulation_config["state"]["vehicle_count_normalization"], 1.0)
                        normalized_speed = min(vsl_avg_speed / simulation_config["state"]["speed_normalization"], 1.0)
    
                        vsl_state = [
                            float(normalized_vehicles),
                            float(normalized_speed)
                        ]
    
                        # Greedy inference only; no replay, optimizer, or checkpoint operations.
    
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
                        vsl_action = select_greedy_action(policy_model, vsl_state)
                        selected_vsl = vsl_actions[vsl_action]
                        previous_state = list(vsl_state)
                        previous_action = vsl_action
                        target_speed = simulation_config["reward"]["target_speed"]
                        speed_error = abs(vsl_avg_speed - target_speed) / target_speed
                        congestion_penalty = min(
                            vsl_avg_vehicles /
                            simulation_config["reward"]["congestion_normalization"], 1.0
                        )
                        eval_reward = 1.0 - speed_error - (
                            simulation_config["reward"]["congestion_weight"] *
                            congestion_penalty
                        )
                        metrics.record(
                            vsl_avg_vehicles, vsl_avg_speed, eval_reward,
                            vsl_action, selected_vsl
                        )
                        with log_file.open("a", newline="", encoding="utf-8") as log_handle:
                            csv.writer(log_handle).writerow([
                                round(traci.simulation.getTime(), 2),
                                round(vsl_avg_vehicles, 4),
                                round(vsl_avg_speed, 4),
                                round(vsl_state[0], 4),
                                round(vsl_state[1], 4),
                                vsl_action,
                                selected_vsl,
                                round(eval_reward, 4),
                            ])
    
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
                        # =================================================
                    # =================================================
                    # store locally (in pandas dataframe) simulation data recorded during the last minute 
                    if step > 0 and timeID < dataset_length:
                        q1 = traffic_values["q1"]
                        q2 = traffic_values["q2"]
                        q3 = traffic_values["q3"]
                        q4 = traffic_values["q4"]
                        q5 = traffic_values["q5"]
                        q6 = traffic_values["q6"]
    
    
                        v_E_ref = traffic_values["v_E_ref"]
                        v_E_ref_in = traffic_values["v_E_ref_in"]
                        v_N_ref = traffic_values["v_N_ref"]
                        v_N_ref_in = traffic_values["v_N_ref_in"]
                        v_S_ref = traffic_values["v_S_ref"]
                        v_S_ref_in = traffic_values["v_S_ref_in"]
    
    
    
                        controlFile = np.vstack([controlFile,[q2, flow_E_min_in*simulation_config["seconds_per_minute"],\
                                                              q4, flow_N_min_in*simulation_config["seconds_per_minute"],\
                                                              q6, flow_S_min_in*simulation_config["seconds_per_minute"],\
                                                              q1, flow_E_min*simulation_config["seconds_per_minute"],\
                                                              q3, flow_N_min*simulation_config["seconds_per_minute"],\
                                                              q5, flow_S_min*simulation_config["seconds_per_minute"],\
                                                              round(TTS),\
                                                              x12, flow_on_ramp_x12_N_min*simulation_config["seconds_per_minute"],\
                                                              x11, flow_on_ramp_x11_S_min*simulation_config["seconds_per_minute"],\
                                                              x15, flow_on_ramp_x15_E_min*simulation_config["seconds_per_minute"],\
                                                              x16, flow_on_ramp_x16_N_min*simulation_config["seconds_per_minute"],\
                                                              Xcomplete[12][0], flow_off_ramp_x13_S_min*simulation_config["seconds_per_minute"],\
                                                              Xcomplete[8][0], flow_off_ramp_x9_N_min*simulation_config["seconds_per_minute"]]])
    
                    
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
                    
    
        #=========== Assigning traffic flow loaded from the external file to specific traffic counter ID, so they can be used by calibrators
        
                if step < simulation_config["seconds_per_hour"]*(1/step_length):
                    if timeID >= dataset_length:
                        break
    
    
    
    
                    q1 = traffic_values["q1"]
                    q2 = traffic_values["q2"]
                    q3 = traffic_values["q3"]
                    q4 = traffic_values["q4"]
                    q5 = traffic_values["q5"]
                    q6 = traffic_values["q6"]
    
    
            
                    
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
    
                    TTS += (traci.vehicle.getIDCount()) * (
                        simulation_config["decision_interval_seconds"] /
                        simulation_config["seconds_per_hour"]
                    )  # Total Time Spent (TTS) in hours
    
                
        # Generate (calibrate) traffic flows    
        #================= cali E_NS5
                    #================= cali E_NS5
    
                    if step % int(decision_interval * (1 / step_length)) == 0:
                        e_ns_car_flow, e_ns_car_speed, e_ns_truck_flow, e_ns_truck_speed = calculate_calibrator_inputs(
                            sumo_traffic_data,
                            calibrator_input_mapping["E_NS"],
                            timeID
                        )
        
                        print("TIME CHECK | step:", step,
                              "| step_time:", step * step_length,
                              "| SUMO time:", traci.simulation.getTime())
        
                        traci.calibrator.setFlow(
                            cali_E_NS["car_calibrator"],
                            step * step_length,
                            (step * step_length) + decision_interval,
                            e_ns_car_flow,
                            e_ns_car_speed,
                            network_config["vehicle_types"][0],
                            cali_E_NS["route_id"],
                            departLane="free",
                            departSpeed="max"
                        )
        
                        traci.calibrator.setFlow(
                            cali_E_NS["truck_calibrator"],
                            step * step_length,
                            (step * step_length) + decision_interval,
                            e_ns_truck_flow,
                            e_ns_truck_speed,
                            network_config["vehicle_types"][1],
                            cali_E_NS["route_id"],
                            departLane="free",
                            departSpeed="max"
                        )
        
            #================ cali S_NE11  newKK route_cali_S_NE  - route distribution before the border
                        #================ cali S_NE11
        
                        s_ne_car_flow, s_ne_car_speed, s_ne_truck_flow, s_ne_truck_speed = calculate_calibrator_inputs(
                            sumo_traffic_data,
                            calibrator_input_mapping["S_NE"],
                            timeID
                        )
        
                        traci.calibrator.setFlow(
                            cali_S_NE["car_calibrator"],
                            step * step_length,
                            (step * step_length) + decision_interval,
                            s_ne_car_flow,
                            s_ne_car_speed,
                            network_config["vehicle_types"][0],
                            cali_S_NE["route_id"],
                            departLane="free",
                            departSpeed="max"
                        )
        
                        traci.calibrator.setFlow(
                            cali_S_NE["truck_calibrator"],
                            step * step_length,
                            (step * step_length) + decision_interval,
                            s_ne_truck_flow,
                            s_ne_truck_speed,
                            network_config["vehicle_types"][1],
                            cali_S_NE["route_id"],
                            departLane="free",
                            departSpeed="max"
                        )
            #================= cali N_ES147
                        #================ cali N_ES147
        
                        n_es_car_flow, n_es_car_speed, n_es_truck_flow, n_es_truck_speed = calculate_calibrator_inputs(
                            sumo_traffic_data,
                            calibrator_input_mapping["N_ES"],
                            timeID
                        )
        
                        traci.calibrator.setFlow(
                            cali_N_ES["car_calibrator"],
                            step * step_length,
                            (step * step_length) + decision_interval,
                            n_es_car_flow,
                            n_es_car_speed,
                            network_config["vehicle_types"][0],
                            cali_N_ES["route_id"],
                            departLane="free",
                            departSpeed="max"
                        )
        
                        traci.calibrator.setFlow(
                            cali_N_ES["truck_calibrator"],
                            step * step_length,
                            (step * step_length) + decision_interval,
                            n_es_truck_flow,
                            n_es_truck_speed,
                            network_config["vehicle_types"][1],
                            cali_N_ES["route_id"],
                            departLane="free",
                            departSpeed="max"
                        )
            #                 departPos="free"
            # ================ cali caliCar1_N_ES_onRamp1 (N_ES153)"
                        traci.calibrator.setFlow(cali_N_ES_ramp["car_calibrator"], step*step_length, (step*step_length)+decision_interval,\
                                                 x11,\
                                                 simulation_config["calibrator_default_speed_mps"], network_config["vehicle_types"][0], cali_N_ES_ramp["route_id"],\
                                                 departLane="free", departSpeed='max')
        
                        traci.calibrator.setFlow(cali_N_ES_ramp["truck_calibrator"], step*step_length, (step*step_length)+decision_interval,\
                                                 0,\
                                                 simulation_config["calibrator_default_speed_mps"], network_config["vehicle_types"][1], cali_N_ES_ramp["route_id"],\
                                                 departLane="free", departSpeed='max')
        
        
            #================ cali onRamp1 ES_N
                        traci.calibrator.setFlow(cali_ES_N_ramp["car_calibrator"], step*step_length, (step*step_length)+decision_interval,\
                                                 x12,\
                                                 simulation_config["calibrator_default_speed_mps"], network_config["vehicle_types"][0], cali_ES_N_ramp["route_id"],\
                                                 departLane="free", departSpeed='max')
        
                        traci.calibrator.setFlow(cali_ES_N_ramp["truck_calibrator"], step*step_length, (step*step_length)+decision_interval,\
                                                 0,\
                                                 simulation_config["calibrator_default_speed_mps"], network_config["vehicle_types"][1], cali_ES_N_ramp["route_id"],\
                                                 departLane="free", departSpeed='max')   
                
                
            #================ cali onRamp x15_E
                        traci.calibrator.setFlow(cali_x15_E_ramp["car_calibrator"], step*step_length, (step*step_length)+decision_interval,\
                                                 x15,\
                                                 simulation_config["calibrator_default_speed_mps"], network_config["vehicle_types"][0], cali_x15_E_ramp["route_id"],\
                                                 departLane="free", departSpeed='max')
        
                        traci.calibrator.setFlow(cali_x15_E_ramp["truck_calibrator"], step*step_length, (step*step_length)+decision_interval,\
                                                 0,\
                                                 simulation_config["calibrator_default_speed_mps"], network_config["vehicle_types"][1], cali_x15_E_ramp["route_id"],\
                                                 departLane="free", departSpeed='max') 
                
                
            #================ cali onRamp x16_N
                        traci.calibrator.setFlow(cali_x16_N_ramp["car_calibrator"], step*step_length, (step*step_length)+decision_interval,\
                                                 x16,\
                                                 simulation_config["calibrator_default_speed_mps"], network_config["vehicle_types"][0], cali_x16_N_ramp["route_id"],\
                                                 departLane="free", departSpeed='max')
        
                        traci.calibrator.setFlow(cali_x16_N_ramp["truck_calibrator"], step*step_length, (step*step_length)+decision_interval,\
                                                 0,\
                                                 simulation_config["calibrator_default_speed_mps"], network_config["vehicle_types"][1], cali_x16_N_ramp["route_id"],\
                                                 departLane="free", departSpeed='max')         
    
      
        #================ Route distributions             
                    if q2 != 0:
                        Px4 = (np.round(10*(Xcomplete[3])/q2))*10
                        #print(Px4, Xcomplete[3], q2)
                        Px3 = (100 - Px4)
                    else:
                        Px4 = simulation_config["fallback_route_percentage"]
                        Px3 = (100 - Px4)
    
                    if Xcomplete[7] !=0:
                        Px10 = (np.round(10*(Xcomplete[9])/Xcomplete[7]))*10
                        #print(Px10, Xcomplete[9], Xcomplete[7])
                        Px9 = (100 - Px10)
                    else:
                        Px10 = simulation_config["fallback_route_percentage"]
                        Px9 = (100 - Px10)
    
                    if q4 != 0:
                        Px13 = (np.round(10*(Xcomplete[12])/q4))*10
                        #print(Px13, Xcomplete[12], q4)
                        Px14 = (100 - Px13)
                    else:
                        Px13 = simulation_config["fallback_route_percentage"]
                        Px14 = (100 - Px13)
    
                    if Xcomplete[6] != 0:
                        Px2 = (np.round(10*(Xcomplete[1])/Xcomplete[6]))*10
                        #print(Px2, Xcomplete[1], Xcomplete[6])
                        Px6 = (100 - Px2)
                    else:
                        Px2 = simulation_config["fallback_route_percentage"]
                        Px6 = (100 - Px2)
    
                    if q6 !=0:
                        Px5 = (np.round(10*(Xcomplete[4])/q6))*10
                        #print(Px5, Xcomplete[4], q6)
                        Px1 = (100 - Px5)
                    else:
                        Px5 = simulation_config["fallback_route_percentage"]
                        Px1 = (100 - Px5)       
    
                    edgeStart1 = network_config["routing_start_ids"]["eastbound"]
                    edgeStart2 = network_config["routing_start_ids"]["southbound"]
                    edgeStart3 = network_config["routing_start_ids"]["northbound"]
                    edgeStart4 = network_config["routing_start_ids"]["northbound_south_east"]
                    edgeStart5 = network_config["routing_start_ids"]["border"]
                    edgeStart6 = network_config["routing_start_ids"]["southbound_route"]
                
        #================ Route distributions End            
    
        #========== This block eventually adds routing flags to vehicles, once routed through the network, flags, and vehicles are removed from this check 
                    if step%(res_time*(1/step_length))==0:
        
                        if step%(decision_interval*(1/step_length))==0:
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
                            if sim_time % simulation_config["routing_cleanup_interval_seconds"] == 0:
                                vehIDs_all = traci.vehicle.getIDList()
                # ========== assign routes to veh coming from east (E) in direction north-south (NS) "Router1"
                #(given the probability dist. model)
                #             r_dist1="routedist_E_NS_"+str(int(Px4))+"_"+str(int(Px3))
                            temp_r_dist1, perm_r_dist1 = fn.routingDinamically(*network_config["routing_edges"]["eastbound"], r_dist1,\
                                                                                 temp_r_dist1,\
                                                                                 perm_r_dist1,\
                                                                                 edgeStart1, simulation_config["routing_cleanup_interval_seconds"], sim_time, vehIDs_all)
    
                #=========== assign routes to veh coming from east (E) and south (S) in direction north (N) "Router123"
                            # to off ramp1 (direction north)
                            #(given the probability dist. model)
                #             r_dist2="routedist_ES_N_Router123toRouter3_"+str(int(Px10))+"_"+str(int(Px9))
                            temp_r_dist2, perm_r_dist2 = fn.routingDinamically(*network_config["routing_edges"]["southbound"], r_dist2,\
                                                                                 temp_r_dist2,\
                                                                                 perm_r_dist2,\
                                                                                 edgeStart2, simulation_config["routing_cleanup_interval_seconds"], sim_time, vehIDs_all)
    
                #=========== assign routes to veh coming from north (N) in direction Ramp1 and "Router123"
                            #(given the probability dist. model)
                #             r_dist3="routedist_N_S_Router3toRouter123_"+str(int(Px14))+"_"+str(int(Px13))
                            temp_r_dist3, perm_r_dist3 = fn.routingDinamically(northbound_edges[0], northbound_edges[1], r_dist3,\
                                                                                 temp_r_dist3,\
                                                                                 perm_r_dist3,\
                                                                                 edgeStart3, simulation_config["routing_cleanup_interval_seconds"], sim_time, vehIDs_all)
    
                #=========== assign routes to veh coming from north (N) in direction south (S) and east (E)"
                            #(given the probability dist. model)
                #             r_dist4="routedist_N_SE_"+str(int(Px2))+"_"+str(int(Px6))
                            temp_r_dist4, perm_r_dist4 = fn.routingDinamically(*network_config["routing_edges"]["northbound_south_east"], r_dist4,\
                                                                                 temp_r_dist4,\
                                                                                 perm_r_dist4,\
                                                                                 edgeStart4, simulation_config["routing_cleanup_interval_seconds"], sim_time, vehIDs_all)
    
                #=========== border flows handlers:
                            # assign routes to veh coming to the border (direction France) "Router2"
                            # equal probability distribution)
                #             r_dist5="routedist_equal_EN_S_border"
                            temp_r_dist5, perm_r_dist5 = fn.routingDinamically(*network_config["routing_edges"]["border"], r_dist5,\
                                                                                 temp_r_dist5,\
                                                                                 perm_r_dist5,\
                                                                                 edgeStart5, simulation_config["routing_cleanup_interval_seconds"], sim_time, vehIDs_all)
                #             fn.changeVehTargetEdge("EN_S1", "EN_S1.136", oldVehIDs_EN_S1, "EN_S12")
    
                            # assign routes to veh from the flow coming out from the border (direction Geneve) "Router2"
                            #(given the probability dist. model)
                #             r_dist6="routedist_S_NE_"+str(int(Px5))+"_"+str(int(Px1))
                            temp_r_dist6, perm_r_dist6 = fn.routingDinamically(*network_config["routing_edges"]["southbound_route"], r_dist6,\
                                                                                 temp_r_dist6,\
                                                                                 perm_r_dist6,\
                                                                                 edgeStart6, simulation_config["routing_cleanup_interval_seconds"], sim_time, vehIDs_all)
                    
                            vehIDs_all = []
        #============ END dinamicRouting
    
        #======== SIM SPEED: slow down or speed up dynamically simulation speed execution (regarding step_length parameter)      
                time.sleep(time_sleep)        
                #time.sleep(0.25) 
        #======== SIM SPEED End        
        
    
        #========= Write results
                if step%(simulation_config["seconds_per_hour"]*(1/step_length))==0 and step>0:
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
                    save_data_time = timestamp[run][0]
                    df.to_excel(path_data+"cF"+save_data_time+".xlsx", index = False)
                    controlFile = np.zeros((1,25))
                    
     
     
            step += 1
    
        metrics.add_duration(traci.simulation.getTime())
        traci.close()
    
        run += 1
        print("COMPLETED EVALUATION HOUR:", run, "/", hours)
    
    summary_path = write_evaluation_summary(prepared_output_dir, metrics)
    print(f"Evaluation summary saved: {summary_path}")
    

if __name__ == "__main__":
    raise SystemExit(main())
