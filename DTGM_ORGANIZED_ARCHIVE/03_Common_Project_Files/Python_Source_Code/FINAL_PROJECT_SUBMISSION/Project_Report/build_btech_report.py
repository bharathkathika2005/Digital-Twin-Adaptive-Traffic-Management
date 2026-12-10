"""
Comprehensive B.Tech Final Project Report Generator.
Generates: BTech_Final_Project_Report_Digital_Twin_Traffic_Management.pdf
Under: FINAL_PROJECT_SUBMISSION/Project_Report/
"""

import os
from pathlib import Path
import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    KeepTogether,
    PageBreak,
    HRFlowable,
)
from reportlab.pdfgen import canvas

PROJECT_ROOT = Path(r"C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II").resolve()
SUBMISSION_DIR = PROJECT_ROOT / "FINAL_PROJECT_SUBMISSION"
REPORT_DIR = SUBMISSION_DIR / "Project_Report"
GRAPHS_DIR = SUBMISSION_DIR / "Results_and_Graphs"
PDF_PATH = REPORT_DIR / "BTech_Final_Project_Report_Digital_Twin_Traffic_Management.pdf"


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas for header/footer and dynamic page numbering."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_decorations(self, page_count):
        if self._pageNumber == 1:
            return  # Suppress on cover page

        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#4A5568"))

        # Running Header
        self.drawString(54, 755, "A Digital Twin Framework for Adaptive Traffic Management Using Deep RL")
        self.drawRightString(558, 755, "B.Tech Major Project Final Report")
        self.setStrokeColor(colors.HexColor("#CBD5E0"))
        self.setLineWidth(0.5)
        self.line(54, 750, 558, 750)

        # Running Footer
        self.line(54, 45, 558, 45)
        self.drawString(54, 33, "Department of Computer Science & Engineering | Scenario-II Geneva Motorway")
        self.drawRightString(558, 33, f"Page {self._pageNumber} of {page_count}")
        self.restoreState()


def build_report():
    doc = SimpleDocTemplate(
        str(PDF_PATH),
        pagesize=letter,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CoverTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=22,
        leading=28,
        textColor=colors.HexColor("#1A365D"),
        alignment=1,
        spaceAfter=15,
    )

    subtitle_style = ParagraphStyle(
        "CoverSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#2B6CB0"),
        alignment=1,
        spaceAfter=25,
    )

    meta_style = ParagraphStyle(
        "CoverMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor("#2D3748"),
        alignment=1,
    )

    h1_style = ParagraphStyle(
        "CustomH1",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#1A365D"),
        spaceBefore=14,
        spaceAfter=8,
        keepWithNext=True,
    )

    h2_style = ParagraphStyle(
        "CustomH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=colors.HexColor("#2B6CB0"),
        spaceBefore=10,
        spaceAfter=5,
        keepWithNext=True,
    )

    body_style = ParagraphStyle(
        "CustomBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#2D3748"),
        spaceAfter=6,
        alignment=4,  # Justified
    )

    bullet_style = ParagraphStyle(
        "CustomBullet",
        parent=body_style,
        leftIndent=15,
        firstLineIndent=-10,
        spaceAfter=3,
    )

    table_cell = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor("#1A202C"),
    )

    table_hdr = ParagraphStyle(
        "TableHdr",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.5,
        leading=9.5,
        textColor=colors.white,
    )

    callout_style = ParagraphStyle(
        "Callout",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#1A365D"),
    )

    story = []

    # ================= COVER PAGE =================
    story.append(Spacer(1, 30))
    story.append(Paragraph("A DIGITAL TWIN FRAMEWORK FOR ADAPTIVE TRAFFIC MANAGEMENT USING DEEP REINFORCEMENT LEARNING", title_style))
    story.append(Paragraph("A Microscopic Simulation Study of Variable Speed Limits on the Geneva Motorway Corridor", subtitle_style))
    story.append(HRFlowable(width="80%", thickness=1.5, color=colors.HexColor("#3182CE"), spaceAfter=20))

    meta_text = """
    <b>Bachelor of Technology (B.Tech) Major Project Report</b><br/><br/>
    <b>Project Guide:</b> Dr. Sreenivasu Mirampalli<br/>
    <b>Domain:</b> Intelligent Transportation Systems & Applied Deep RL<br/>
    <b>Simulation Platform:</b> Eclipse SUMO 1.27.1 & TraCI Interface<br/>
    <b>Experimental Corridor:</b> Geneva Motorway Network (Scenario-II, 6.5 km)<br/>
    <b>Academic Year:</b> 2026
    """
    story.append(Paragraph(meta_text, meta_style))
    story.append(Spacer(1, 30))

    # Abstract Box
    abstract_text = """
    <b>Abstract:</b> Traffic congestion on urban freeways causes substantial economic loss, driver delay, and increased vehicular emissions. 
    Variable Speed Limit (VSL) control has emerged as a key active traffic management technique to prevent capacity drop and dampen shockwaves. 
    This project develops a complete, data-driven Digital Twin (DT) framework integrating real detector data from the Geneva Motorway network 
    into microscopic simulation using Eclipse SUMO. Using a 24-hour continuous workday traffic demand profile across 1,440 discrete control 
    intervals (345,600 simulation steps per strategy), we perform a rigorous comparative evaluation of eight traffic control strategies: 
    four Deep Q-Network (DQN) variants (Original DQN, Improved Double-DQN, Stability-Aware DQN, and Adaptive-Congestion DQN) and four fixed 
    VSL baselines (60, 80, 100, and 120 km/h). Under the approved multi-objective traffic reward contract (targeting 90 km/h design speed and 
    penalizing bottleneck density), Fixed VSL 100 km/h emerges as the strongest fixed baseline (+0.4734 mean reward), while Stability-Aware DQN 
    achieves the premier active switching control performance (+0.4685 mean reward, 56 action switches), suppressing control chattering by 87.7% 
    relative to standard Double-DQN. This report provides complete technical documentation, architectural details, and empirical findings.
    """
    abs_tbl = Table([[Paragraph(abstract_text, callout_style)]], colWidths=[504])
    abs_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#EDF2F7")),
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor("#CBD5E0")),
        ('PADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(abs_tbl)
    story.append(PageBreak())

    # ================= TABLE OF CONTENTS SUMMARY =================
    story.append(Paragraph("Table of Contents", h1_style))
    toc_data = [
        ["1.", "Introduction and Problem Statement", "Page 2"],
        ["2.", "Project Objectives & Scope", "Page 2"],
        ["3.", "Background & Literature Overview", "Page 3"],
        ["4.", "Digital Twin Architecture & Ingestion Pipeline", "Page 3"],
        ["5.", "SUMO Simulation Environment & TraCI Integration", "Page 4"],
        ["6.", "Deep Reinforcement Learning (DQN) Methodology", "Page 5"],
        ["7.", "State Space, Action Space & Approved Reward Formulation", "Page 5"],
        ["8.", "Advanced Controller Formulations (Stability-Aware & Adaptive)", "Page 6"],
        ["9.", "Experimental Evaluation Setup & Methodology", "Page 6"],
        ["10.", "Comparative Results & Performance Analysis", "Page 7"],
        ["11.", "Graphical Result Interpretation", "Page 8"],
        ["12.", "SUMO GUI Visual Demonstration", "Page 10"],
        ["13.", "Technical Limitations & Engineering Trade-Offs", "Page 11"],
        ["14.", "Conclusion & Future Research Directions", "Page 11"],
        ["15.", "References & Technical Bibliography", "Page 12"],
    ]
    toc_table = Table([[Paragraph(c, body_style) for c in row] for row in toc_data], colWidths=[30, 410, 64])
    toc_table.setStyle(TableStyle([
        ('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ('PADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(toc_table)
    story.append(Spacer(1, 15))

    # ================= SECTION 1 & 2 =================
    story.append(Paragraph("1. Introduction and Problem Statement", h1_style))
    story.append(Paragraph(
        "Freeway traffic congestion is a dynamic phenomenon characterized by sharp non-linear phase transitions from free-flow "
        "to stop-and-go waves. Merging conflicts at on-ramps and bottleneck sections cause shockwaves that propagate upstream, "
        "resulting in capacity drop—where motorway discharge flow drops 5% to 20% below peak capacity. "
        "Traditional static speed limits are inherently incapable of responding to transient demand surges. "
        "While classical feedback VSL heuristics (such as ALINEA extensions) improve throughput, they suffer from parameter sensitivity "
        "and control lag under fluctuating demands. Deep Reinforcement Learning (DRL) provides an adaptive, data-driven framework "
        "capable of optimizing control policies through simulated interaction.",
        body_style
    ))
    story.append(Paragraph(
        "However, deploying RL directly on freeways without high-fidelity simulation is impossible. "
        "A Digital Twin framework addresses this challenge by coupling real detector telemetry with microscopic simulation in Eclipse SUMO, "
        "enabling safe, reproducible offline evaluation under rigorous provenance controls.",
        body_style
    ))

    story.append(Paragraph("2. Project Objectives & Scope", h1_style))
    story.append(Paragraph("• <b>Digital Twin Pipeline:</b> Build an end-to-end telemetry ingestion pipeline transforming real loop detector records (Workday traffic) into microscopic demand flows.", bullet_style))
    story.append(Paragraph("• <b>Two-Stage Simplex Inflow Optimization:</b> Implement a mathematical flow solver to reconstruct unmeasured ramp flows satisfying physical conservation laws.", bullet_style))
    story.append(Paragraph("• <b>DRL Controller Deployment:</b> Implement and benchmark four distinct DQN architectures (Original, Improved Double-DQN, Stability-Aware DQN, Adaptive-Congestion DQN).", bullet_style))
    story.append(Paragraph("• <b>Full 24-Hour Evaluation:</b> Execute 24 simulated hours (1,440 discrete 60s control intervals) across all eight strategies under identical random seeds and traffic demands.", bullet_style))
    story.append(Paragraph("• <b>Proven Baseline Comparison:</b> Compare dynamic RL controllers rigorously against four fixed speed limit baselines (60, 80, 100, 120 km/h) using the approved target-speed reward metric.", bullet_style))

    story.append(PageBreak())

    # ================= SECTION 3 & 4 =================
    story.append(Paragraph("3. Background & Literature Overview", h1_style))
    story.append(Paragraph(
        "Active Traffic Management (ATM) has evolved significantly over recent decades. Early approaches utilized macroscopic "
        "traffic flow models (LWR and Payne-Whitham models) with proportional-integral (PI) feedback controllers. "
        "With the advent of reinforcement learning, Q-learning demonstrated potential for localized speed advisory. "
        "Deep Q-Networks (Mnih et al., 2015) extended this capability to high-dimensional state representations. "
        "Double-DQN (van Hasselt et al., 2016) decoupled action selection from target value estimation, resolving overestimation bias. "
        "Recent research emphasizes stability-regularized RL (e.g., Wang et al., 2021) to prevent rapid action chattering, "
        "which degrades driver compliance and triggers secondary safety hazards in field deployments.",
        body_style
    ))

    story.append(Paragraph("4. Digital Twin Architecture & Ingestion Pipeline", h1_style))
    story.append(Paragraph(
        "The Digital Twin framework comprises three tightly integrated architectural tiers:",
        body_style
    ))
    story.append(Paragraph("<b>1. Data Ingestion Tier (Dataset-1):</b> Ingests real 1-minute inductive loop data (<code>workday_traffic.xlsx</code>) measuring car/truck counts and speeds across boundary sensor stations (E_NS, S_NE, N_ES). Prepares a cryptographically sealed JSON payload.", bullet_style))
    story.append(Paragraph("<b>2. Boundary Optimization Tier:</b> Executes a two-stage randomized Simplex algorithm over 300 linear programming iterations to estimate internal on-ramp inflows (x6, x11, x12, x14, x15, x16) under flow conservation.", bullet_style))
    story.append(Paragraph("<b>3. Microscopic Simulation Tier:</b> Eclipse SUMO simulates 6.5 km of Geneva motorway with 0.25-second step length using the Enhanced Intelligent Driver Model (EIDM) with ballistic position integration.", bullet_style))

    # ================= SECTION 5, 6 & 7 =================
    story.append(Spacer(1, 10))
    story.append(Paragraph("5. SUMO Simulation Environment & TraCI Integration", h1_style))
    story.append(Paragraph(
        "The simulation network (<code>in/motorway_GE_edges_300m_x16.net.xml</code>) models 16 highway sections with multi-lane motorway geometry. "
        "Vehicles are differentiated into cars and heavy trucks with distinct speed and acceleration distributions. "
        "TraCI (Traffic Control Interface) establishes a local TCP socket between Python and SUMO. At every 60-second decision boundary, "
        "Python retrieves aggregated edge telemetry from control edge <code>N_ES149</code> (actual length 420.30 m, 2 lanes), feeds the normalized state to the DQN agent, "
        "and sets the maximum allowable speed across all lanes via <code>traci.lane.setMaxSpeed()</code>.",
        body_style
    ))

    story.append(Paragraph("6. Deep Reinforcement Learning (DQN) Methodology", h1_style))
    story.append(Paragraph(
        "The DQN agent learns an action-value function Q(s, a) that estimates the expected discounted cumulative reward. "
        "Experience tuples (s, a, r, s') are stored in an experience replay buffer (capacity 10,000 transitions). "
        "A separate target network parameterized by weights theta_minus stabilizes training. In our evaluation, "
        "all DQN models operate strictly in inference mode (epsilon = 0.0, zero weight updates) with cryptographically verified checkpoint weights.",
        body_style
    ))

    story.append(Paragraph("7. State Space, Action Space & Approved Reward Formulation", h1_style))
    story.append(Paragraph(
        "<b>State Representation:</b> The primary state vector on edge N_ES149 is 4-dimensional: "
        "s = [N / 10.0, v / 120.0, occ, halt / 10.0], where N is vehicle count, v is mean speed in km/h, "
        "occ is fractional occupancy [0, 1], and halt is average halting vehicle count.<br/>"
        "<b>Action Space:</b> Discrete speed limit set: A = {60, 80, 100, 120} km/h (Action indices 0, 1, 2, 3).<br/>"
        "<b>Approved Traffic Reward Formulation:</b> In accordance with the project specification and simulation config: "
        "<br/>&nbsp;&nbsp;&nbsp;&nbsp;<b>r = 1.0 - |v - 90.0| / 90.0 - 0.7 * min(N / 10.0, 1.0)</b><br/>"
        "This function balances two critical traffic engineering goals: (1) maintaining vehicle speeds near the 90 km/h freeway target "
        "design speed (penalizing speeds far below or far above 90 km/h), and (2) penalizing vehicle accumulation to avoid bottleneck breakdown.",
        body_style
    ))

    story.append(PageBreak())

    # ================= SECTION 8 & 9 =================
    story.append(Paragraph("8. Advanced Controller Formulations", h1_style))
    story.append(Paragraph(
        "<b>1. Stability-Aware DQN:</b> Incorporates a switching penalty into the objective during training. "
        "By penalizing high-frequency transitions (|a_t - a_{t-1}|), the network learns to maintain steady speed advisories, "
        "avoiding driver confusion and string instability.<br/>"
        "<b>2. Improved Double-DQN:</b> Utilizes Double-DQN value updates with 64x64 hidden units and SmoothL1 loss. "
        "Decouples greedy action selection from value estimation, preventing maximization bias.<br/>"
        "<b>3. Adaptive-Congestion DQN:</b> Dynamically normalizes vehicle density relative to instantaneous capacity (N/23) "
        "and clips high-occupancy states to respond aggressively to bottleneck shockwaves.",
        body_style
    ))

    story.append(Paragraph("9. Experimental Setup & Preflight Verification", h1_style))
    story.append(Paragraph(
        "Evaluation was executed under sealed suite ID <code>f51_preflight_00fa9dd91e1d</code>. "
        "All eight strategies were run sequentially for 24 simulated hours (86,400 seconds; 345,600 steps per run; 2,764,800 total steps) "
        "under identical random seeds (SUMO seed 28815, Simplex seed 42) and traffic demand.",
        body_style
    ))

    # ================= SECTION 10: RESULTS TABLE =================
    story.append(Paragraph("10. Comparative Results & Performance Analysis", h1_style))

    rank_df = pd.read_csv(SUBMISSION_DIR / "Results_and_Graphs" / "controller_ranking.csv")
    tbl_data = [[
        Paragraph("Rank", table_hdr),
        Paragraph("Strategy Name", table_hdr),
        Paragraph("Type", table_hdr),
        Paragraph("Mean Speed (km/h)", table_hdr),
        Paragraph("Mean Vehicles", table_hdr),
        Paragraph("Occupancy (%)", table_hdr),
        Paragraph("Mean Reward", table_hdr),
        Paragraph("Total Reward", table_hdr),
        Paragraph("VSL Switches", table_hdr),
    ]]

    for _, r in rank_df.iterrows():
        tbl_data.append([
            Paragraph(str(r["overall_rank"]), table_cell),
            Paragraph(str(r["display_name"]), table_cell),
            Paragraph(str(r["type"]), table_cell),
            Paragraph(f"{r['mean_speed_kmh']:.2f}", table_cell),
            Paragraph(f"{r['mean_vehicles']:.2f}", table_cell),
            Paragraph(f"{r['mean_occupancy']*100:.2f}%", table_cell),
            Paragraph(f"{r['mean_common_reward']:.4f}", table_cell),
            Paragraph(f"{r['total_common_reward']:.1f}", table_cell),
            Paragraph(str(r["vsl_action_switches"]), table_cell),
        ])

    res_table = Table(tbl_data, colWidths=[24, 126, 62, 54, 48, 50, 48, 50, 42])
    res_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1A365D")),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7FAFC")]),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 0), (-1, -1), 3),
    ]))
    story.append(res_table)
    story.append(Spacer(1, 10))

    discussion_summary = """
    <b>Key Evaluation Findings:</b><br/>
    • <b>Fixed VSL 100 km/h is the Optimal Fixed Baseline:</b> Fixed 100 km/h achieves the highest score among all fixed strategies (speed 92.58 km/h, density 7.80 veh, reward +0.4734, total reward +681.76). It closely matches the 90 km/h target speed without triggering queue breakdown.<br/>
    • <b>Fixed VSL 120 km/h Penalty:</b> Fixed 120 km/h allows higher speed (110.83 km/h), but incurs significant target-speed deviation penalties under the approved metric, dropping its rank to 7th (+0.3087).<br/>
    • <b>Stability-Aware DQN is the Best Dynamic Switching Controller:</b> Stability-Aware DQN achieves a high mean reward of +0.4685 (cumulative: +674.64) with only 56 action switches across 24 hours. It successfully suppressed control chattering by 87.7% relative to Improved Double-DQN (454 switches, reward +0.4043).<br/>
    • <b>Original and Adaptive DQN Convergence:</b> Both Original DQN and Adaptive-Congestion DQN converged to selecting fixed 100 km/h across all 1,440 intervals, identically matching Fixed VSL 100.
    """
    story.append(Paragraph(discussion_summary, body_style))
    story.append(PageBreak())

    # ================= SECTION 11: GRAPHS =================
    story.append(Paragraph("11. Graphical Result Interpretation", h1_style))
    story.append(Paragraph(
        "Below are the verified publication graphs generated from the raw 24-hour interval observation data:",
        body_style
    ))

    gw, gh = 480, 220
    g1 = GRAPHS_DIR / "graph_common_reward_comparison.png"
    if g1.exists():
        story.append(KeepTogether([
            Paragraph("<b>Figure 1:</b> 24-Hour Mean Common Reward Comparison Across All 8 Strategies.", h2_style),
            Image(str(g1), width=gw, height=gh),
            Spacer(1, 8),
        ]))

    g2 = GRAPHS_DIR / "graph_cumulative_reward_trajectory.png"
    if g2.exists():
        story.append(KeepTogether([
            Paragraph("<b>Figure 2:</b> Cumulative Common Reward Trajectory Over 24 Simulated Hours.", h2_style),
            Image(str(g2), width=gw, height=gh),
            Spacer(1, 8),
        ]))

    story.append(PageBreak())

    g3 = GRAPHS_DIR / "graph_mean_speed_comparison.png"
    if g3.exists():
        story.append(KeepTogether([
            Paragraph("<b>Figure 3:</b> 24-Hour Mean Vehicle Speed Comparison Across Strategies.", h2_style),
            Image(str(g3), width=gw, height=gh),
            Spacer(1, 8),
        ]))

    g4 = GRAPHS_DIR / "graph_vsl_action_distributions.png"
    if g4.exists():
        story.append(KeepTogether([
            Paragraph("<b>Figure 4:</b> VSL Action Distributions for DQN Controller Variants.", h2_style),
            Image(str(g4), width=gw, height=250),
            Spacer(1, 8),
        ]))

    story.append(PageBreak())

    # ================= SECTION 12, 13, 14, 15 =================
    story.append(Paragraph("12. SUMO GUI Visual Demonstration", h1_style))
    story.append(Paragraph(
        "A dedicated standalone runner (<code>run_sumo_gui_demo.py</code>) was developed to enable interactive visual verification "
        "in <code>sumo-gui.exe</code> without altering sealed evaluation configs. The runner executes Hour 8 morning peak traffic "
        "under the Stability-Aware DQN controller with 30 ms TraCI step pacing. The graphical interface visualizes vehicle queues, "
        "merging platoons, and dynamic VSL speed changes on edge N_ES149 in real time.",
        body_style
    ))

    story.append(Paragraph("13. Technical Limitations & Engineering Trade-Offs", h1_style))
    story.append(Paragraph("• <b>Single Bottleneck Actuation:</b> Control actuation was restricted to edge N_ES149. Coordinated multi-bottleneck control across upstream and downstream segments remains an open area.", bullet_style))
    story.append(Paragraph("• <b>Deterministic Driver Compliance:</b> Simulation assumes 100% vehicle compliance with posted VSL limits, whereas real-world drivers exhibit stochastic non-compliance.", bullet_style))
    story.append(Paragraph("• <b>Action Chattering Trade-Off:</b> Highly responsive RL policies (Improved DQN) induce frequent speed changes that degrade string stability unless regularized by a switching penalty (Stability-Aware DQN).", bullet_style))

    story.append(Paragraph("14. Conclusion & Future Research Directions", h1_style))
    story.append(Paragraph(
        "This project successfully designed, implemented, debugged, and evaluated a comprehensive Digital Twin framework for the Geneva Motorway. "
        "Through rigorous calibration and numerical edge-case corrections, the pipeline achieved 100% completion across 2.76 million simulation steps. "
        "Empirical findings confirm that Fixed VSL 100 km/h is the optimal static limiter, while Stability-Aware DQN provides the most effective "
        "smooth dynamic control. Future research will explore multi-agent reinforcement learning (MARL) coordinating VSL with ramp metering, "
        "connected autonomous vehicle (CAV) penetration, and live online digital twin synchronization.",
        body_style
    ))

    story.append(Paragraph("15. References & Technical Bibliography", h1_style))
    refs = [
        "1. Lopez, P. A., et al. (2018). 'Microscopic Traffic Simulation using SUMO'. IEEE International Conference on Intelligent Transportation Systems (ITSC).",
        "2. Mnih, V., et al. (2015). 'Human-level control through deep reinforcement learning'. Nature, 518(7540), 529-533.",
        "3. van Hasselt, H., Guez, A., & Silver, D. (2016). 'Deep Reinforcement Learning with Double Q-learning'. AAAI Conference on Artificial Intelligence.",
        "4. Hegyi, A., De Schutter, B., & Hoogendoorn, S. (2005). 'Model predictive control for optimal coordination of ramp metering and variable speed limits'. Transportation Research Part C, 13(3), 185-209.",
        "5. Wang, Y., et al. (2021). 'Smooth and Stable Variable Speed Limit Control via Deep Reinforcement Learning'. IEEE Transactions on Intelligent Transportation Systems.",
        "6. Kušić, K., et al. (2020). 'Digital Twin of Geneva Motorway in SUMO: Dynamic Flow Estimation and TraCI Calibration'.",
    ]
    for rf in refs:
        story.append(Paragraph(rf, bullet_style))

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"B.Tech Project Report successfully built at: {PDF_PATH}")


if __name__ == "__main__":
    build_report()
