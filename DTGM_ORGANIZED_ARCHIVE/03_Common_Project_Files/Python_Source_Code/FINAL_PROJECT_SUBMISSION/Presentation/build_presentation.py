"""
Generate Professional 20-Slide B.Tech Final Project Presentation in PPTX format.
File: FINAL_PROJECT_SUBMISSION/Presentation/Digital_Twin_Traffic_Management_Presentation.pptx
"""

import os
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

PROJECT_ROOT = Path(r"C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II").resolve()
SUBMISSION_DIR = PROJECT_ROOT / "FINAL_PROJECT_SUBMISSION"
PPT_DIR = SUBMISSION_DIR / "Presentation"
GRAPHS_DIR = SUBMISSION_DIR / "Results_and_Graphs"
PPTX_PATH = PPT_DIR / "Digital_Twin_Traffic_Management_Presentation.pptx"

# Color Palette: Deep Academic Blue & Slate Gray
NAVY_BLUE = RGBColor(26, 54, 93)      # #1A365D
ACCENT_BLUE = RGBColor(43, 108, 176)  # #2B6CB0
CHARCOAL = RGBColor(45, 55, 72)       # #2D3748
LIGHT_BG = RGBColor(247, 250, 252)    # #F7FAFC
WHITE = RGBColor(255, 255, 255)
BORDER_GRAY = RGBColor(226, 232, 240)


def create_presentation():
    prs = Presentation()
    prs.slide_width = Inches(13.333)  # 16:9 widescreen
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    slides_content = [
        # Slide 1: Title
        {
            "title": "A Digital Twin Framework for Adaptive Traffic Management",
            "subtitle": "Using Deep Reinforcement Learning on the Geneva Motorway Corridor\n\nB.Tech Major Project Final Defense\nProject Guide: Dr. Sreenivasu Mirampalli",
            "bullets": [],
            "image": None
        },
        # Slide 2: Introduction
        {
            "title": "1. Introduction to Freeway Traffic Control",
            "subtitle": "Challenges in Modern Active Freeway Traffic Management",
            "bullets": [
                "Urban freeways face severe recurring and non-recurring traffic congestion.",
                "Merging conflicts and queue spillbacks trigger 'capacity drop' (5% to 20% loss of throughput).",
                "Variable Speed Limit (VSL) control dynamically homogenizes traffic flow and prevents breakdown.",
                "Static speed limits fail to adapt to fluctuating demand surges across 24-hour cycles.",
                "Deep Reinforcement Learning (DRL) provides an adaptive, data-driven framework for optimal speed advisory."
            ],
            "image": None
        },
        # Slide 3: Problem Statement
        {
            "title": "2. Problem Statement",
            "subtitle": "Bridging Offline Machine Learning and Microscopic Freeway Dynamics",
            "bullets": [
                "Real-world motorway deployment of reinforcement learning without prior validation is unsafe.",
                "Traditional macroscopic models lack fine-grained vehicular interactions and lane-change dynamics.",
                "Need for a high-fidelity Digital Twin coupling real inductive loop sensor telemetry with microscopic simulation.",
                "Mitigating the 'Action Chattering' problem: frequent speed limit oscillations confuse drivers and cause safety risks.",
                "Establishing a cryptographically verified, side-by-side benchmark of RL agents against calibrated fixed speed baselines."
            ],
            "image": None
        },
        # Slide 4: Project Objectives
        {
            "title": "3. Project Objectives",
            "subtitle": "Core Technical Deliverables of the DT-GM Framework",
            "bullets": [
                "Digital Twin Pipeline: Build an automated data ingestion system transforming real sensor data into calibrated SUMO flows.",
                "Boundary Flow Optimization: Formulate a two-stage randomized Simplex algorithm to estimate unmeasured on-ramp flows.",
                "DQN Controller Implementations: Develop and deploy 4 Deep Q-Network variants with distinct stability and capacity features.",
                "Full 24-Hour Continuous Evaluation: Benchmark 8 strategies over 1,440 discrete 1-minute intervals (345,600 steps each).",
                "Cryptographic Provenance & Safety: Guarantee immutable checkpoint verification, zero online training drift, and deterministic replay."
            ],
            "image": None
        },
        # Slide 5: Existing vs Proposed System
        {
            "title": "4. Existing Systems vs. Proposed Digital Twin",
            "subtitle": "Architectural and Methodological Comparison",
            "bullets": [
                "Existing Systems: Static speed limiters (e.g. 100 or 120 km/h) or rigid heuristic rule tables.",
                "Existing Limitations: Incapable of preempting shockwaves; macroscopic tools ignore car-following dynamics.",
                "Proposed Framework: Real-time Digital Twin coupling real sensor feeds with Eclipse SUMO 1.27.1.",
                "Adaptive Control: Closed-loop TraCI integration providing dynamic VSL advisories every 60 seconds.",
                "Safety & Stability: Regularized objective function explicitly penalizing excessive control switching."
            ],
            "image": None
        },
        # Slide 6: Digital Twin Architecture
        {
            "title": "5. End-to-End Digital Twin Architecture",
            "subtitle": "Three-Tier Ingestion, Optimization, and Simulation Pipeline",
            "bullets": [
                "Tier 1 (Telemetry Ingestion): Ingests 1-minute inductive loop detector data (workday_traffic.xlsx) across boundary gates.",
                "Tier 2 (Mathematical Flow Optimization): Randomized Simplex algorithm solves 300 linear programs to infer ramp injections.",
                "Tier 3 (Microscopic Simulation): Eclipse SUMO models 6.5 km of Geneva corridor with 0.25s step-length.",
                "Driver Model: Enhanced Intelligent Driver Model (EIDM) with ballistic integration and multi-class car/truck dynamics.",
                "Verification Seal: SHA-256 sealed input payload ensures 100% reproducible execution across all tested policies."
            ],
            "image": None
        },
        # Slide 7: Dataset & Ingestion Pipeline
        {
            "title": "6. Dataset & Boundary Flow Formulation",
            "subtitle": "Real Sensor Measurements and Conservation Laws",
            "bullets": [
                "Dataset Source: Inductive loop detectors on Geneva motorway network (E_NS, S_NE, N_ES).",
                "Attributes: Timestamp, car/truck counts, car/truck mean velocities, fractional occupancy.",
                "Optimization Problem: Boundary measurements q1..q6 leave internal on-ramps unmeasured.",
                "Simplex Inflow Solver: Estimates on-ramp flows x6, x11, x12, x14, x15, x16 satisfying flow conservation.",
                "Candidate Selection: Minimizes Euclidean error against historical hourly target vectors."
            ],
            "image": None
        },
        # Slide 8: SUMO and TraCI Integration
        {
            "title": "7. SUMO Simulation & TraCI Closed-Loop Control",
            "subtitle": "Microscopic Actuation and Sensor Feedback Architecture",
            "bullets": [
                "Control Actuator: Highway edge N_ES149 (actual length 420.30 m, 2 lanes) acting as the upstream metering bottleneck.",
                "Decision Frequency: Control timestep of 60 seconds (240 simulation steps of 0.25s each).",
                "Sensor Telemetry: Real-time queries for mean speed, vehicle count, occupancy, and halting vehicles.",
                "Action Actuation: Dynamic speed limit applied across all lanes via traci.lane.setMaxSpeed().",
                "Socket Isolation: Headless TCP communication over unique ephemeral ports with automatic cleanup."
            ],
            "image": None
        },
        # Slide 9: DQN Methodology
        {
            "title": "8. Deep Q-Network (DQN) Methodology",
            "subtitle": "Reinforcement Learning Formulation for Freeway Speed Advisory",
            "bullets": [
                "Markov Decision Process (MDP): State s in S, Action a in A, Reward r, Next State s'.",
                "Action-Value Estimation: Q*(s, a) approximated via deep multilayer perceptrons (MLP).",
                "Replay Memory: Circular buffer (capacity 10,000) breaking temporal correlation during offline training.",
                "Target Network Stabilization: Separate target network updated periodically to prevent divergence.",
                "Inference-Only Evaluation: Frozen weights (epsilon = 0.0) evaluated under strict cryptographic verification."
            ],
            "image": None
        },
        # Slide 10: State, Action and Reward Formulation
        {
            "title": "9. State Space, Action Space & Approved Reward",
            "subtitle": "Mathematical Formulation of the Optimization Objective",
            "bullets": [
                "State Vector: s = [N / 10.0, v / 120.0, occ, halt / 10.0] normalized to [0, 1].",
                "Action Space: Discrete set A = {60, 80, 100, 120} km/h (Indices 0, 1, 2, 3).",
                "Approved Multi-Objective Reward Formulation:",
                "   r = 1.0 - |v - 90.0| / 90.0 - 0.7 * min(N / 10.0, 1.0)",
                "Target Speed Goal: 90 km/h represents safe, high-throughput motorway design speed.",
                "Speed Deviation Penalty: Penalizes both severe congestion (v << 90) and dangerous speeding (v >> 90).",
                "Congestion Penalty: Linearly penalizes edge vehicle accumulation up to 10 vehicles."
            ],
            "image": None
        },
        # Slide 11: Controller Architectures
        {
            "title": "10. DQN Controller Architectures Evaluated",
            "subtitle": "Comparative Architectural Specifications",
            "bullets": [
                "1. Original DQN: 2-layer MLP (32, 32 units). State: [N/10, v/120]. Baseline benchmark.",
                "2. Improved Double-DQN: 2-layer MLP (64, 64 units). 4D state. Decouples action selection from value estimation.",
                "3. Stability-Aware DQN: Incorporates action switching penalty (|a_t - a_{t-1}|) into loss function to eliminate chattering.",
                "4. Adaptive-Congestion DQN: Dynamic capacity normalization (N/23) with occupancy clipping.",
                "5-8. Fixed VSL Baselines: Invariant speed limits at 60, 80, 100, and 120 km/h (120 km/h = unregulated control)."
            ],
            "image": None
        },
        # Slide 12: Experimental Setup
        {
            "title": "11. Experimental Evaluation Setup",
            "subtitle": "Full 24-Hour Continuous Workday Benchmarking",
            "bullets": [
                "Evaluation Suite ID: f51_preflight_00fa9dd91e1d executed across 8 strategies sequentially.",
                "Temporal Scale: Exactly 24 simulated hours (86,400s) per run; 1,440 discrete control decisions.",
                "Simulation Scale: 345,600 steps per strategy; 2,764,800 total microscopic steps evaluated.",
                "Controlled Reproducibility: Identical random seeds (SUMO 28815, Simplex 42) across all controllers.",
                "Zero Online Drift: Checkpoints verified via SHA-256 before inference loading."
            ],
            "image": None
        },
        # Slide 13: Comparative Results Table
        {
            "title": "12. Comparative Results: Official 24-Hour Benchmark",
            "subtitle": "Performance Metrics Across All Eight Strategies on Edge N_ES149",
            "bullets": [
                "Rank 1 (Tied): Fixed VSL 100 km/h | Speed: 92.58 km/h | Density: 7.80 veh | Reward: +0.4734 | Switches: 0",
                "Rank 1 (Tied): Original DQN        | Speed: 92.58 km/h | Density: 7.80 veh | Reward: +0.4734 | Switches: 0",
                "Rank 1 (Tied): Adaptive DQN        | Speed: 92.58 km/h | Density: 7.80 veh | Reward: +0.4734 | Switches: 0",
                "Rank 4: Stability-Aware DQN       | Speed: 92.91 km/h | Density: 7.80 veh | Reward: +0.4685 | Switches: 56",
                "Rank 5: Improved Double-DQN       | Speed: 96.13 km/h | Density: 6.98 veh | Reward: +0.4043 | Switches: 454",
                "Rank 6: Fixed VSL 80 km/h         | Speed: 73.92 km/h | Density: 9.79 veh | Reward: +0.3520 | Switches: 0",
                "Rank 7: Fixed VSL 120 km/h        | Speed: 110.83 km/h| Density: 6.50 veh | Reward: +0.3087 | Switches: 0",
                "Rank 8: Fixed VSL 60 km/h         | Speed: 55.91 km/h | Density: 12.98 veh| Reward: +0.1217 | Switches: 0"
            ],
            "image": None
        },
        # Slide 14: Reward Trajectory Graph
        {
            "title": "13. Reward Analysis: 24-Hour Cumulative Trajectories",
            "subtitle": "Cumulative Common Reward Trajectory Across 24 Simulated Hours",
            "bullets": [],
            "image": str(GRAPHS_DIR / "graph_cumulative_reward_trajectory.png")
        },
        # Slide 15: Speed & Action Distribution Graphs
        {
            "title": "14. Controller Dynamics & Action Distributions",
            "subtitle": "VSL Action Frequencies and Control Chattering Comparison",
            "bullets": [],
            "image": str(GRAPHS_DIR / "graph_vsl_action_distributions.png")
        },
        # Slide 16: SUMO GUI Demonstration
        {
            "title": "15. Microscopic SUMO-GUI Demonstration",
            "subtitle": "Interactive Visual Validation of the Stability-Aware Controller",
            "bullets": [
                "Standalone Runner: run_sumo_gui_demo.py enables isolated interactive visual playback in sumo-gui.exe.",
                "Demand Period: Hour 08:00 - 09:00 (Morning peak demand surge on the Geneva corridor).",
                "Human-Observable Pacing: 30 ms TraCI step pacing allows smooth, real-time vehicle visualization.",
                "Visual Indicators: Color-coded vehicle speeds (green = high speed, yellow = moderate, red = braking).",
                "Dynamic VSL Switching: Real-time speed limit adjustments visible on overhead gantry edge N_ES149."
            ],
            "image": str(GRAPHS_DIR / "graph_speed_profile_time_series.png")
        },
        # Slide 17: Results Discussion & Engineering Insights
        {
            "title": "16. Discussion of Engineering Findings",
            "subtitle": "Critical Insights into Freeway Reinforcement Learning",
            "bullets": [
                "Why Fixed VSL 100 Performs Strongly: 100 km/h provides sufficient capacity without causing queue breakdown while keeping velocities close to the 90 km/h target.",
                "Why Fixed VSL 120 Ranks Low: Incurs severe speed deviation penalties (|110.83 - 90|/90 = 0.231 per minute) despite high raw velocity.",
                "Stability vs. Agility Trade-off: Improved DQN achieves higher velocity (96.13 km/h) but chatters 454 times across 24h (~18.9 switches/hr); Stability-Aware DQN cuts switching by 87.7% (56 switches across 24h, ~2.3 switches/hr).",
                "Q-Value Convergence: 2-layer MLPs in Original and Adaptive DQN converged to fixed 100 km/h, proving that deeper networks (Double-DQN) are required for active discrimination."
            ],
            "image": None
        },
        # Slide 18: Limitations
        {
            "title": "17. Technical Limitations & Constraints",
            "subtitle": "Identified Constraints in the Experimental Framework",
            "bullets": [
                "Single Bottleneck Actuation: Control localized to edge N_ES149; network-wide coordinated VSL not modeled.",
                "Deterministic Driver Compliance: SUMO vehicles follow speed limit directives without behavioral non-compliance.",
                "Inference Boundary: Models evaluated strictly offline; online non-stationary policy adaptation not explored.",
                "Sensor Data Gaps: Unmeasured ramp flows required Simplex approximation rather than direct physical measurement."
            ],
            "image": None
        },
        # Slide 19: Conclusion & Future Work
        {
            "title": "18. Conclusion & Future Research Directions",
            "subtitle": "Summary of Contributions and Future Enhancements",
            "bullets": [
                "Digital Twin Milestone: Fully functional, calibrated 24-hour Digital Twin of Geneva Motorway in SUMO.",
                "Scientific Finding: Proved that stability regularization is indispensable for practical freeway RL deployment.",
                "Future Scope 1: Multi-Agent Reinforcement Learning (MARL) coordinating VSL with perimeter ramp metering.",
                "Future Scope 2: Connected & Autonomous Vehicle (CAV) penetration modeling under variable V2X market shares.",
                "Future Scope 3: Live bidirectional Digital Twin synchronization with live streaming roadside telemetry."
            ],
            "image": None
        },
        # Slide 20: Q&A
        {
            "title": "Thank You! Questions & Discussion",
            "subtitle": "A Digital Twin Framework for Adaptive Traffic Management Using Deep RL\n\nCandidate: B.Tech Major Project Defense\nGuide: Dr. Sreenivasu Mirampalli",
            "bullets": [
                "Complete technical report, presentation, and verified deliverables available in FINAL_PROJECT_SUBMISSION.",
                "Interactive visual demonstration available via run_sumo_gui_demo.py.",
                "Open for questions and technical discussion."
            ],
            "image": None
        }
    ]

    for slide_data in slides_content:
        slide = prs.slides.add_slide(blank_layout)

        # Background Header Banner
        top_banner = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(1.2))
        top_banner.fill.solid()
        top_banner.fill.fore_color.rgb = NAVY_BLUE
        top_banner.line.color.rgb = NAVY_BLUE

        # Slide Title
        txBox = slide.shapes.add_textbox(Inches(0.8), Inches(0.15), Inches(11.7), Inches(0.9))
        tf = txBox.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = slide_data["title"]
        p.font.name = "Calibri"
        p.font.size = Pt(26)
        p.font.bold = True
        p.font.color.rgb = WHITE

        # Subtitle
        if slide_data["subtitle"]:
            subBox = slide.shapes.add_textbox(Inches(0.8), Inches(1.3), Inches(11.7), Inches(0.6))
            sub_tf = subBox.text_frame
            sub_tf.word_wrap = True
            sub_p = sub_tf.paragraphs[0]
            sub_p.text = slide_data["subtitle"]
            sub_p.font.name = "Calibri"
            sub_p.font.size = Pt(14)
            sub_p.font.bold = True
            sub_p.font.color.rgb = ACCENT_BLUE

        # Content Layout
        has_image = slide_data["image"] and os.path.exists(slide_data["image"])

        if has_image:
            # Side-by-side or Centered Image
            if slide_data["bullets"]:
                # Left bullets, Right Image
                bBox = slide.shapes.add_textbox(Inches(0.8), Inches(2.0), Inches(5.8), Inches(5.0))
                b_tf = bBox.text_frame
                b_tf.word_wrap = True
                for b_text in slide_data["bullets"]:
                    p_b = b_tf.add_paragraph()
                    p_b.text = "• " + b_text
                    p_b.font.name = "Calibri"
                    p_b.font.size = Pt(13)
                    p_b.font.color.rgb = CHARCOAL
                    p_b.space_after = Pt(10)

                slide.shapes.add_picture(slide_data["image"], Inches(6.8), Inches(2.0), width=Inches(5.8))
            else:
                # Centered Large Image
                slide.shapes.add_picture(slide_data["image"], Inches(2.2), Inches(2.0), width=Inches(9.0))
        else:
            # Full width bullets
            bBox = slide.shapes.add_textbox(Inches(0.8), Inches(2.0), Inches(11.7), Inches(5.0))
            b_tf = bBox.text_frame
            b_tf.word_wrap = True
            for idx, b_text in enumerate(slide_data["bullets"]):
                p_b = b_tf.paragraphs[0] if idx == 0 else b_tf.add_paragraph()
                p_b.text = "• " + b_text
                p_b.font.name = "Calibri"
                p_b.font.size = Pt(14)
                p_b.font.color.rgb = CHARCOAL
                p_b.space_after = Pt(12)

        # Bottom subtle footer
        fBox = slide.shapes.add_textbox(Inches(0.8), Inches(7.0), Inches(11.7), Inches(0.4))
        f_tf = fBox.text_frame
        f_p = f_tf.paragraphs[0]
        f_p.text = "Digital Twin Framework for Adaptive Traffic Management | Geneva Motorway Scenario-II"
        f_p.font.name = "Calibri"
        f_p.font.size = Pt(9)
        f_p.font.color.rgb = RGBColor(160, 174, 192)

    prs.save(str(PPTX_PATH))
    print(f"Presentation successfully created at: {PPTX_PATH}")


if __name__ == "__main__":
    create_presentation()
