# SUMO GUI Demonstration Guide & Analysis

**Project Title:** A Digital Twin Framework for Adaptive Traffic Management Using Deep Reinforcement Learning  
**Script Path:** `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\run_sumo_gui_demo.py`  
**Target Controller:** Stability-Aware DQN (`dqn_checkpoints/stability_aware_seed42.pt`)  
**Target Demand:** Hour 8 (08:00–09:00 morning peak)  

---

## 1. Analysis of the Previous Demonstration Run

During the earlier GUI demonstration verification:
- **Total Simulation Steps Executed:** 10,800 steps.
- **Simulated Time Reached:** 2,700 seconds (45 minutes of simulated traffic, 08:00:00 to 08:45:00).
- **Execution Mode:** `sumo-gui.exe` with TraCI bidirectional socket communication and 30 ms loop pacing.
- **Outcome:** The simulation ran cleanly and with full stability. The process terminated when the user closed the SUMO-GUI window after confirming visual vehicle movement and gantry speed changes.
- **Teardown:** TraCI closed gracefully without socket leaks or orphan background processes.

---

## 2. Command to Launch the Full 1-Hour Demonstration

To run the complete 1-hour visual demonstration in your own PowerShell console:

```powershell
# Open PowerShell in the project directory
cd C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II

# Run the isolated GUI demonstration
python run_sumo_gui_demo.py --hour 8 --delay-ms 30
```

### Safety and Isolation Guarantees:
1. **Isolated Sandbox:** All simulation logs, induction loop dumps, and trajectory files are directed to a dedicated temporary directory (`demo_output_*`).
2. **Read-Only Deliverables:** The official evaluation CSVs, checkpoints, and final reports cannot be modified or overwritten.
3. **Sealed Provenance:** Configuration hashes are strictly validated against `suite_manifest.json` before SUMO starts.
4. **No CLI Conflicts:** Command line options are clean; pacing is handled internally via Python sleep to avoid `.sumocfg` collisions.

---

## 3. Expected Simulation Verification Criteria (14,400 Steps)

When executing the complete one-hour run:
1. **Simulation Clock:** Starts at $28,800\text{ s}$ (08:00:00) and completes at $32,400\text{ s}$ (09:00:00).
2. **Total Steps:** Exactly $14,400\text{ steps}$ ($\Delta t = 0.25\text{ s}$).
3. **Total Decision Intervals:** Exactly $1,440\text{ intervals}$ of 2.5 seconds each.
4. **Action Display:** Variable speed limit signs on edge `N_ES149` will update dynamically between 60, 80, 100, and 120 km/h, exhibiting stable holding times with approximately 56 total switches across the hour.
5. **Clean Exit:** Upon reaching step 14,400, the console will print `Simulation completed successfully` and TraCI will disconnect cleanly.
