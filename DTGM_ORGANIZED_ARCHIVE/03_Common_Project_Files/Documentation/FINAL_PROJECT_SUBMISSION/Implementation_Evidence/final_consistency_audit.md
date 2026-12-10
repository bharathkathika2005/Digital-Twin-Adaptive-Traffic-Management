# FINAL CONSISTENCY AUDIT REPORT: `FINAL_PROJECT_SUBMISSION` PACKAGE

**Audit Date:** November 25, 2026  
**Auditor Mode:** Read-Only Static Verification & Provenance Inspection  
**Project Workspace:** `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`  
**Audited Directory:** `FINAL_PROJECT_SUBMISSION`  

---

## 1. Executive Summary & Audit Verdict

| Audit Domain | Status | Key Finding / Discrepancy Identified |
|:---|:---:|:---|
| **1. Checkpoint Integrity** | **NEEDS CORRECTION** | Actual checkpoint is `dqn_vsl_stability_aware_model_seed42.pth` with SHA-256 `0eca331e39...8554`. The audit document cited a non-existent path `dqn_checkpoints/stability_aware_seed42.pt` with a hallucinated hash `0ecaec9517...f43d`. |
| **2. Control Interval** | **NEEDS CORRECTION** | Official 24-hour evaluation uses **60-second decision intervals** (240 simulation steps of 0.25s). The Viva Guide incorrectly claims a **2.5-second decision interval** (10 steps). |
| **3. Simulation Network** | **NEEDS CORRECTION** | Edge `N_ES149` in `in/motorway_GE_edges_300m_x16.net.xml` is **420.30 meters with 2 lanes** (lanes `0` and `1`). Stating "300 meters and 3 lanes" stems from the network filename `_300m_` and is factually incorrect. |
| **4. Results Consistency** | **PASS / RECONCILED** | Metrics in `comparative_evaluation_results.csv` and `controller_ranking.csv` originate from the full 24-hour run (1,440 one-minute intervals, 345,600 steps per strategy). The PDF and PPTX accurately display 24-hour data, but the Viva Guide confuses 1,440 intervals as being within 1 hour. |
| **5. Action-Switch Interpretation** | **NEEDS CORRECTION** | The **56 switches** for Stability-Aware DQN occur across the **full 24-hour evaluation** (1,440 60s intervals), NOT within a single hour. The Viva pitch incorrectly claimed "56 switches per hour" and "holding duration of 64.3 seconds". |
| **6. Generated Documents** | **NEEDS CORRECTION** | PDF report (12 pages, 1.51 MB) and PPTX presentation (20 slides, 1.13 MB) correctly state 60-second intervals and 24-hour evaluation, but inherited the "300 m" network discrepancy. The Viva Guide has severe discrepancies on control frequency and switch rates. |

---

## 2. Checkpoint Integrity Audit

### Findings:
1. **Physical File Location & Naming:**
   - There is NO directory named `dqn_checkpoints/` in the workspace root.
   - The authoritative checkpoint is located at the workspace root:
     `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed42.pth`
2. **Actual SHA-256 Hash:**
   ```
   0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554
   ```
3. **Preflight Suite Manifest Hash:**
   - Manifest path: `C:\Users\bhara\AppData\Local\Temp\f51_preflight_00fa9dd91e1d\suite_manifest.json`
   - Stored manifest hash:
     ```json
     "stability_aware": {
       "checkpoint_path": "dqn_vsl_stability_aware_model_seed42.pth",
       "checkpoint_sha256": "0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554"
     }
     ```
   - **Authoritative Hash:** `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554`
4. **Discrepancy in `implementation_audit_evidence.md`:**
   - The file listed: `dqn_checkpoints/stability_aware_seed42.pt` with hash `0ecaec9517e2c9497e883e498c89b7b6eec7737c5c04c0ec2e76f50543e3f43d`.
   - Both the directory path and the hash string were erroneous artifacts. The actual file on disk and in the sealed manifest is `dqn_vsl_stability_aware_model_seed42.pth` (`0eca331e...`).

---

## 3. Control Interval Audit

### Findings:
1. **Official Evaluation Engine (`shared_sumo_evaluation_engine.py`):**
   - L35–L36: `step_length_seconds: float = 0.25`, `decision_interval_seconds: int = 60`
   - L46–L49:
     ```python
     if self.decision_interval_seconds != 60:
         raise ValueError("The shared evaluation decision interval must be 60 seconds.")
     if self.steps_per_interval != 240:
         raise ValueError("A 60-second interval must contain exactly 240 steps.")
     ```
   - L128–L129:
     ```python
     if self.decision_interval_seconds != 60:
         raise ValueError("DQN decisions must use 60-second intervals.")
     ```
   - **Conclusion:** The official eight-strategy evaluation strictly operates on **60-second decision intervals** (1 minute), performing 240 simulation steps of 0.25 s per interval. Across 24 hours, there are $24 \times 60 = 1,440$ decision intervals and $1,440 \times 240 = 345,600$ simulation steps per controller.
2. **GUI Demonstration Script (`run_sumo_gui_demo.py`):**
   - L230–L236: The demonstration runs 1 simulated hour (Hour 8), advancing SUMO step-by-step:
     ```python
     total_steps = int(3600 / 0.25) # 14,400 steps
     for step in range(total_steps):
         session_h8.simulation_step()
         if step_delay_sec > 0:
             time.sleep(step_delay_sec)
     ```
   - In the GUI demo, `session_h8` delegates stepping to the TraCI session; the decision frequency remains governed by the underlying production schedule (60s intervals / 240 steps per decision).
3. **Discrepancy in `viva_preparation.md`:**
   - The Viva Guide repeatedly states that the control interval is **2.5 seconds** (10 simulation steps).
   - This 2.5s statement is **factually false** for the production evaluation. It appears to have been copied from an older, superseded experimental scratch script. In the official evaluation, the decision interval is **60 seconds**.

---

## 4. Simulation Network Geometry Audit

### Findings:
1. **Authoritative Network File:**
   - Path: `in/motorway_GE_edges_300m_x16.net.xml`
   - Inspection of Edge `N_ES149` (L929–L933):
     ```xml
     <edge id="N_ES149" from="J358" to="21698954" priority="14" type="highway.motorway" spreadType="center" ...>
         <lane id="N_ES149_0" index="0" ... speed="33.33" length="420.30" .../>
         <lane id="N_ES149_1" index="1" ... speed="33.33" length="420.30" .../>
         <param key="ref" value="A1"/>
     </edge>
     ```
2. **Exact Ground Truth:**
   - **Actual Length:** **420.30 meters** (NOT 300 meters).
   - **Actual Number of Lanes:** **2 lanes** (`N_ES149_0`, `N_ES149_1`) (NOT 3 lanes).
   - **Speed Limit Baseline:** $33.33\text{ m/s} = 120\text{ km/h}$.
3. **Origin of the "300 m" Error:**
   - The XML network filename is `motorway_GE_edges_300m_x16.net.xml`. The token `_300m_` was an informal design target when segmenting the Geneva motorway corridor into nominal ~300 m sections. However, the precise geometric polyline of edge `N_ES149` in the network file is **420.30 meters**.
   - Citing "300 m three-lane motorway" in the report, presentation, and viva guide is an inaccurate assumption derived from the filename rather than the network XML.

---

## 5. Results Consistency & Scope Audit

### Findings:
1. **Source CSV Data (`final_deliverables/comparative_evaluation_results.csv`):**
   - `completed_hours`: 24
   - `completed_intervals`: 1,440
   - `completed_steps`: 345,600
   - **Metrics for 8 Evaluated Strategies:**
     - **Original DQN:** Speed 92.58 km/h, Density 7.80 veh, Mean Reward +0.4734, Total Reward +681.76, Switches: 0
     - **Improved Double-DQN:** Speed 96.13 km/h, Density 6.98 veh, Mean Reward +0.4043, Total Reward +582.21, Switches: 454
     - **Stability-Aware DQN:** Speed 92.91 km/h, Density 7.80 veh, Mean Reward +0.4685, Total Reward +674.64, Switches: 56
     - **Adaptive Congestion DQN:** Speed 92.58 km/h, Density 7.80 veh, Mean Reward +0.4734, Total Reward +681.76, Switches: 0
     - **Fixed VSL 100:** Speed 92.58 km/h, Density 7.80 veh, Mean Reward +0.4734, Total Reward +681.76, Switches: 0
     - **Fixed VSL 80:** Speed 73.92 km/h, Density 9.79 veh, Mean Reward +0.3520, Total Reward +506.91, Switches: 0
     - **Fixed VSL 120:** Speed 110.83 km/h, Density 6.50 veh, Mean Reward +0.3087, Total Reward +444.58, Switches: 0
     - **Fixed VSL 60:** Speed 55.91 km/h, Density 12.98 veh, Mean Reward +0.1217, Total Reward +175.26, Switches: 0
2. **Reconciliation with Submission Documents:**
   - **Project Report PDF (`build_btech_report.py`):** Fully matches the 24-hour evaluation results (1,440 intervals, 345,600 steps). Mean speed, density, and rewards match `comparative_evaluation_results.csv` exactly.
   - **PowerPoint Presentation (`build_presentation.py`):** Fully matches the 24-hour evaluation results.
   - **Viva Guide (`viva_preparation.md`):** Contains conflation. It describes 1,440 intervals as occurring in "Hour 8" with a 2.5s step ($1,440 \times 2.5\text{ s} = 3,600\text{ s} = 1\text{ hour}$). In reality, the 1,440 intervals represent the **entire 24-hour day** ($1,440 \times 60\text{ s} = 86,400\text{ s}$).

---

## 6. Action-Switch Interpretation Audit

### Findings:
1. **Raw Log Evidence:**
   - In `comparative_evaluation_results.csv`, `vsl_action_switches = 56` for `stability_aware`.
   - `completed_intervals = 1440`, `completed_hours = 24`.
   - The action distribution for Stability-Aware DQN across the 1,440 intervals is:
     `{'100': 1402, '120': 38}`.
   - This represents **56 speed limit changes across the 24-hour evaluation**, NOT within a single hour.
2. **Discrepancy in Viva Guide:**
   - In `viva_preparation.md`, the text states: *"reducing control transitions by 87.7% (from 454 down to 56 switches per hour)"* and *"an average holding time of 64.3 seconds per speed limit"*.
   - **This claim is false.** 56 switches in 24 hours (1,440 minutes) equals an average of **2.3 switches per hour**, or an average holding duration of **25.7 minutes** ($1,440 / 56 \approx 25.7$ minutes).
   - In Improved Double-DQN, 454 switches across 24 hours equals an average of **18.9 switches per hour**, or a switch every **3.17 minutes**.
   - Conflating the 24-hour total with a 1-hour rate exaggerates the switching frequency by a factor of 24.

---

## 7. Deliverables Inspection & Integrity Summary

| Deliverable File Path | File Size | Page / Slide Count | Status & Notes |
|:---|:---:|:---:|:---|
| `FINAL_PROJECT_SUBMISSION/Project_Report/BTech_Final_Project_Report_Digital_Twin_Traffic_Management.pdf` | 1.51 MB | 12 Pages | **NEEDS MINOR TEXT UPDATE**: Correct network length to 420.30 m, 2 lanes. Core evaluation metrics and 60s intervals are already correct. |
| `FINAL_PROJECT_SUBMISSION/Presentation/Digital_Twin_Traffic_Management_Presentation.pptx` | 1.13 MB | 20 Slides | **NEEDS MINOR TEXT UPDATE**: Slide 5 states "300 m". Correct to 420.30 m, 2 lanes. Evaluation numbers and 60s intervals are already correct. |
| `FINAL_PROJECT_SUBMISSION/Viva_Preparation/viva_preparation.md` | 27.99 KB | 50 Q&A + Pitches | **NEEDS CORRECTION**: Must replace 2.5s interval with 60s; replace "56 switches per hour" with "56 switches across 24 hours"; correct edge length to 420.30 m (2 lanes); fix checkpoint hash and path. |
| `FINAL_PROJECT_SUBMISSION/Implementation_Evidence/implementation_audit_evidence.md` | 5.34 KB | Document | **NEEDS CORRECTION**: Must replace hallucinated checkpoint filename `dqn_checkpoints/stability_aware_seed42.pt` and hash with `dqn_vsl_stability_aware_model_seed42.pth` (`0eca331e...`). Replace 2.5s with 60s. |

---

## 8. Specific Modifications Required Before Final Academic Submission

To ensure the submission is 100% truthful, rigorous, and defended against examiner scrutiny, the following corrections should be applied to the text:

1. **In `viva_preparation.md`:**
   - Change every reference of "2.5-second decision interval" to **"60-second decision interval"** (240 simulation steps of 0.25 s).
   - Change "56 switches per hour" to **"56 switches across the 24-hour evaluation"** (an average of 2.3 switches per hour / average holding time of ~25.7 minutes).
   - Change "454 switches per hour" (Improved DQN) to **"454 switches across the 24-hour evaluation"** (an average of 18.9 switches per hour / average holding time of ~3.2 minutes).
   - Correct Edge `N_ES149` description from "300-meter three-lane motorway" to **"420.30-meter two-lane mainline motorway section"**.
   - Update checkpoint hash to `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` and filename to `dqn_vsl_stability_aware_model_seed42.pth`.
2. **In `implementation_audit_evidence.md`:**
   - Update Item 2 to cite the true file `dqn_vsl_stability_aware_model_seed42.pth` and hash `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554`.
   - Update Items 4 and 7 to cite the 60-second synchronous decision loop.
3. **In `build_btech_report.py` & `build_presentation.py`:**
   - Update the geometry description of edge `N_ES149` to 420.30 m, 2 lanes.
   - Note: The tables, graphs, rankings, and 60-second interval descriptions in the PDF and PPTX are already 100% consistent with the official 24-hour evaluation results.
