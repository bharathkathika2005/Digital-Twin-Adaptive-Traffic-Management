# Automatic New Dataset Evaluation Pipeline — User & Technical Guide

**Project Title:** A Digital Twin Framework for Adaptive Traffic Management Using Deep Reinforcement Learning  
**Working Directory:** `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`  
**CLI Entry Point:** `run_new_dataset_pipeline.py`  
**Core Pipeline Engine:** `auto_dataset_pipeline.py`  

---

## 1. Overview & Objective

The **Fully Automatic New Dataset Evaluation Pipeline** enables evaluating any newly collected or experimental traffic dataset (.xlsx or .csv) through a single command. 

Researchers and traffic operators **never need to manually edit Python scripts, detector configurations, or registry files**. The pipeline automatically:
1. Inspects and identifies the incoming dataset (SHA-256 fingerprinting).
2. Maps heterogeneous column headers to the canonical traffic schema.
3. Validates network and calibrator compatibility with the Geneva Scenario-II network.
4. Registers the dataset into `dataset_registry.json` without altering historical Dataset-1 records.
5. Prepares and exports an immutable SUMO traffic demand payload.
6. Verifies certified pre-trained DQN checkpoints (inference only — no retraining).
7. Evaluates all eight traffic control strategies (4 DRL variants + 4 fixed VSL baselines).
8. Generates comparative evaluation CSVs, ranking tables, high-resolution plots, and a formal academic PDF report.

---

## 2. Pipeline Architecture

```
[ New Dataset (.xlsx / .csv) ]
               │
               ▼
   [ 1. Dataset Inspector ] ──> SHA-256 Fingerprint, Column Synonym Mapping, Detector Count
               │
               ▼
   [ 2. Compatibility Validator ] ──> GenericDatasetManager, Geneva Calibrators (E_NS, S_NE, N_ES)
               │
               ▼
   [ 3. Registration & Payload ] ──> dataset_registry.json, Export Sealed JSON Payload
               │
               ▼
   [ 4. Checkpoint Verifier ] ──> Audit 4 DQN Checkpoints via SHA-256 (Inference Only)
               │
               ▼
   [ 5. 8-Strategy Evaluation ] ──> Stability-Aware, Original, Improved, Adaptive, Fixed 60/80/100/120
               │
               ▼
   [ 6. Deliverable Generator ] ──> Comparative CSVs, Ranking CSV, Matplotlib Plots, Academic PDF
```

---

## 3. Command Usage & Examples

### A. Full Automated Evaluation (One Command)
To ingest, validate, register, evaluate, and generate reports for a new dataset:
```powershell
python run_new_dataset_pipeline.py --dataset "PATH/TO/NEW_TRAFFIC_DATASET.xlsx"
```

### B. Validation-Only Preflight (Safe Dry Run)
To verify whether a dataset conforms to the Geneva network schema without performing evaluation:
```powershell
python run_new_dataset_pipeline.py --dataset "PATH/TO/NEW_TRAFFIC_DATASET.csv" --validate-only
```

### C. Custom Output Directory
To route all generated payloads, CSVs, plots, and PDF deliverables to a dedicated directory:
```powershell
python run_new_dataset_pipeline.py --dataset "PATH/TO/NEW_TRAFFIC_DATASET.xlsx" --output-dir "my_experiments/dataset_may2026"
```

---

## 4. Supported Formats & Automatic Schema Inference

The pipeline accepts:
1. **Multi-sheet Excel files (.xlsx):** Each sheet named after a detector (`X_0200_01`, `X_0272_01`, etc.), containing traffic measurements.
2. **Long-format CSV files (.csv):** A unified table with a `detector_id` column and timestamp records.

### Automatic Column Synonym Resolution
The pipeline automatically resolves column header variations:
- **Car Flows:** `carFlows`, `car_flow`, `car_flows`, `cars_flow`, `q_car`, `cars`
- **Car Speeds:** `carSpeeds`, `car_speed`, `car_speeds`, `speed_car`, `v_car`
- **Truck Flows:** `truckFlows`, `truck_flow`, `truck_flows`, `heavy_flow`, `trucks`
- **Truck Speeds:** `truckSpeeds`, `truck_speed`, `truck_speeds`, `heavy_speed`, `v_truck`
- **Timestamps:** `timestamp`, `datetime`, `time`, `interval_start`
- **Detector IDs:** `detector_id`, `detector`, `sensor_id`, `station_id`

---

## 5. Safety & Provenance Invariants

- **Zero Online Weight Drift:** The evaluation runs strictly in inference mode ($\epsilon = 0.0$, `torch.no_grad()`). No models are trained, fine-tuned, or modified.
- **Cryptographic Checkpoint Audit:** Prior to evaluation, checkpoints are verified against authoritative SHA-256 hashes:
  - Stability-Aware DQN: `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554`
  - Original DQN (Reward v2): `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b`
  - Improved Double-DQN: `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602`
  - Adaptive Congestion DQN: `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e`
- **Dataset-1 Isolation:** The official baseline dataset `workday_traffic.xlsx` (ID: `36436b642f...`) and official deliverables in `final_deliverables/` are completely protected and immutable.
- **Fail-Closed Validation:** If any required sensor or calibrator group is missing, the pipeline halts immediately before simulation and prints actionable diagnostic feedback.
