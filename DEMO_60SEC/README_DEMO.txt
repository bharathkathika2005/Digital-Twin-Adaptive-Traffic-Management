====================================================================
HOW TO RUN THE 60-SECOND LIVE SUMO-GUI DEMO (WINDOWS POWERSHELL)
====================================================================

1. Open Windows PowerShell:
   - Press the Windows key, type "PowerShell", and press Enter.

2. Navigate to the project folder:
   cd C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II

3. Run the 60-second live demo (or 5-minute demo):
   python DEMO_60SEC\run_demo_60sec.py
   # Or for a 5-minute (300 simulated seconds) demo:
   python DEMO_60SEC\run_demo_60sec.py --duration 300

4. What happens next:
   - SUMO-GUI will open automatically and start playing immediately.
   - It runs for 60 simulated seconds (240 steps at 0.25 s/step) with a 30 ms delay so you can clearly see vehicles moving.
   - No DQN training or 24-hour simulation is launched.

5. What to observe in SUMO-GUI:
   - Vehicles moving along the Geneva Motorway Scenario-II network.
   - Vehicles are color-coded by relative speed.
   - The Stability-Aware DQN controller reads traffic state on edge N_ES149 and applies the selected Variable Speed Limit (VSL).

6. Generated output files (all inside DEMO_60SEC\output\):
   - demo_60sec_summary.csv      (overall 60-second averages & applied VSL)
   - demo_60sec_timeseries.csv   (step-by-step speed, vehicles, occupancy, reward)
   - demo_60sec_vsl_actions.csv  (controller decision log)
   - demo_60sec_plot.png         (speed, VSL, and common reward graph)

7. How to open the summary and graph:
   explorer DEMO_60SEC\output

8. How to stop the demo safely if needed:
   - Close the SUMO-GUI window, or press Ctrl + C in PowerShell.
