# Final B.Tech Project Report Outline & Source-Evidence Mapping

**Project Title:** A Digital Twin Framework for Adaptive Traffic Management Using Deep Reinforcement Learning  
**Scope:** Geneva Motorway Scenario-II (SUMO 1.27.1 + TraCI), Dataset-1 (`workday_traffic.xlsx`), and Dataset-2 (`workday_traffic_new.xlsx`)

---

## Chapter Structure & Subsections

1. **Chapter 1 — Introduction**
   - 1.1 Background on Freeway Traffic Management & Variable Speed Limits (VSL)
   - 1.2 Motivation & Problem Statement
   - 1.3 Objectives & Scope of the Project
   - 1.4 Contributions & Report Organization

2. **Chapter 2 — Literature Review**
   - 2.1 Digital Twins in Transportation (Kušić et al., 2023; DT-GM Framework)
   - 2.2 Microscopic Traffic Simulation with SUMO & TraCI (Lopez et al., 2018)
   - 2.3 Deep Reinforcement Learning & Double-DQN for VSL Control (Mnih et al., 2015; van Hasselt et al., 2016; Wu et al., 2020; Han et al., 2022)
   - 2.4 Research Gaps Addressed

3. **Chapter 3 — System Architecture & Generic Dataset Pipeline**
   - 3.1 End-to-End Digital Twin Architecture (`DT_GM_workday_dynamic_flow.sumocfg`, `N_ES149`)
   - 3.2 Dataset-1 & Dataset-2 Specifications (ODPMS 1-minute data, 14 detectors)
   - 3.3 Generic Dataset Ingestion, SHA-256 Fingerprinting & Compatibility Validation
   - 3.4 Isolated Per-Dataset Output & Reproducibility Architecture

4. **Chapter 4 — DQN Methodology & Controller Architectures**
   - 4.1 State Space, Normalization & Action Space (`{60, 80, 100, 120}` km/h)
   - 4.2 Common Evaluation Reward Function (`r = 1 - |v - 90|/90 - 0.7*min(n/10, 1)`)
   - 4.3 Controller Variants: Original DQN (`2→32→32→4`), Improved Double-DQN (`4→64→64→4`), Stability-Aware DQN (`4→64→64→4`), Adaptive-Congestion DQN (`4→64→64→4`)
   - 4.4 Fixed-VSL Baselines (`60, 80, 100, 120` km/h) & Inference-Only Evaluation Protocol

5. **Chapter 5 — Experimental Setup & Evaluation Protocol**
   - 5.1 Simulation Environment (SUMO 1.27.1, Python 3.10.11, `dt = 0.25 s`, `60 s` decision interval, 24h = `1,440` intervals / `345,600` steps)
   - 5.2 Fair Comparison & Checkpoint Provenance Verification
   - 5.3 Live SUMO-GUI Demonstration (`DEMO_60SEC` & `run_sumo_gui_demo.py`)

6. **Chapter 6 — Results & Discussion (Dataset-1 and Dataset-2)**
   - 6.1 Dataset-1 Official 24-Hour Benchmark (8 Controllers, Cumulative Reward, Action Distributions)
   - 6.2 Dataset-2 Live 24-Hour Benchmark (`workday_traffic_new.xlsx`, 8 Controllers, `decision_events.csv`)
   - 6.3 Cross-Dataset Comparison: Stability vs. Agility Trade-Off (`87.7%` switching reduction on Dataset-1; `89.7%` transition reduction on Dataset-2)
   - 6.4 Edge-Level Zero-Halting & Reward Sensitivity Analysis

7. **Chapter 7 — Conclusion, Limitations & Future Work**
   - 7.1 Summary of Findings
   - 7.2 Technical Limitations (Single-edge actuation `N_ES149`, offline inference, deterministic compliance, no held-out split)
   - 7.3 Future Research Directions

---

## Source-Evidence Mapping Table

| Report Section | Supporting Project Files (Verified in `SCENARIO-II` / `PROJECT_RESULTS_ARCHIVE`) |
| :--- | :--- |
| **Ch. 1–2 (Intro & Literature)** | `IEEE_RESEARCH_PACKAGE/01_Project_Overview/project_overview.md`, `08_References/references.md` |
| **Ch. 3 (Architecture & Pipeline)** | `run_pipeline.py`, `auto_dataset_pipeline.py`, `generic_dataset_manager.py`, `dataset_compatibility_validator.py`, `sumo_calibrator_adapter.py`, `DT_GM_workday_dynamic_flow.sumocfg` |
| **Ch. 4 (DQN Methodology)** | `dqn_agent*.py`, `dqn_evaluation_controllers.py`, `evaluation_controller_registry.json`, `IEEE_RESEARCH_PACKAGE/04_DQN_Methodology/dqn_methodology.md` |
| **Ch. 5 (Experimental Setup)** | `simulation_config.json`, `shared_sumo_evaluation_engine.py`, `FINAL_PROJECT_SUBMISSION/Simulation_Demonstration/run_sumo_gui_demo.py` |
| **Ch. 6.1 (Dataset-1 Results)** | `final_deliverables/comparative_evaluation_results.csv`, `final_deliverables/controller_ranking.csv`, `final_deliverables/graphs/*.png` |
| **Ch. 6.2 (Dataset-2 Results)** | `dataset_outputs/dataset_56256bd86b12/dataset_run_35125207f489734f_1796887144/results/dataset2_comparative_evaluation_results.csv`, `dataset2_controller_ranking.csv`, `graphs/*.png`, `decision_events.csv` |
| **Ch. 7 (Limitations & Audit)** | `IEEE_RESEARCH_PACKAGE/10_Research_Evidence_Report/IEEE_CRITICAL_RESEARCH_AUDIT.md`, `11_Evidence_Gap_Analysis/EVIDENCE_GAP_ANALYSIS.md`, `12_Final_Publication_Check/FINAL_PUBLICATION_CHECK.md` |
