# F47 — Supervisor Demand-Route Approval Package

## Purpose and status

This package requests a research-owner decision on the Scenario-II S_NE1 car/truck route and related S_NE11 calibrator investigation, and records subsequent S_NE2 diagnostic evidence. It distinguishes original demand from engineering-only route tests. It does not approve or recommend any alternative route for production. **Approval status: PENDING.**

## Evidence summary

### Original S_NE1 demand and observed failure

The original `in/flow/flows.flows.xml` declares the paired flows as follows (values recorded in F29 from the XML):

| Flow | Type | Demand window/rate | Declared route constraints | Departure settings |
|---|---|---|---|---|
| `flow_car1_S_NE1` | `vtype_car1` | `[0,86400)`, probability `0.07` | `from="S_NE1"`, `via="S_NE2 S_NE6 S_NE8"`, `to="S_NE13"` | `departPos="free"`, `departSpeed="max"` |
| `flow_truck1_S_NE1` | `vtype_truck1` | `[0,86400)`, probability `0.03` | `from="S_NE1"`, `via="S_NE2 S_NE6 S_NE8"`, `to="S_NE13"` | `departPos="free"`, `departSpeed="max"` |

In the E6I shared-engine run with the original demand, SUMO reported:

```text
Warning: No connection between edge 'S_NE8' and edge 'S_NE13' found.
Warning: No route for vehicle 'flow_truck1_S_NE1.0' found.
Error: Vehicle 'flow_truck1_S_NE1.0' has no valid route.
```

This establishes that SUMO rejected the generated target truck in that run and reported the constrained segment `S_NE8` to `S_NE13`. It does not establish that the network has no multi-edge path, or that the flow declaration alone caused the failure. The truck's concrete subtype and resolved route were not captured.

### F14 engineering candidate and observed failure

F14 preserves the two flow IDs, type distributions, probability, time window, origin/destination, and departure settings, but expands their `via` sequence to:

`S_NE2 S_NE5 S_NE6 S_NE8 S_NE11 S_NE12`

The resulting proposed chain is:

`S_NE1 → S_NE2 → S_NE5 → S_NE6 → S_NE8 → S_NE11 → S_NE12 → S_NE13`

F14 labels the file `ENGINEERING_ONLY_NOT_RESEARCH_APPROVED`. Its candidate flow file is `experimental_routes_f14_sne1/flows.flows.f14_sne1.xml`; F14 records SHA-256 `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5`. Static checks reported the edges, connections, and car/truck permissions were present. Nevertheless, E6L/F15C/F15D shared-session evidence records:

```text
Warning: No connection between edge 'S_NE11' and edge 'S_NE12' found.
Error: Vehicle 'flow_truck1_S_NE1.0' has no valid route from edge 'S_NE11' to stop edge 'S_NE12'.
```

The candidate therefore is not runtime-validated for the shared-engine context and is not a production-ready replacement. Adding mandatory waypoints also changes route constraints and can affect route choice, edge occupancy, travel distance, and downstream demand distribution even though the departure parameters were preserved.

### Calibrator-related diagnostic evidence

F29 summarizes the E6T/E6W line of investigation and the earlier E6 runs:

| Diagnostic context | S_NE11 truck Python update / observation | What it establishes |
|---|---|---|
| E6R car-only update | No Python S_NE11 truck update; target truck was observed on the candidate route and arrived. | One context without that truck update succeeded; not a replicated control. |
| E6S truck-only update | `0 veh/h`, `0 m/s`; route failure; selected subtype unknown. | Failure was associated with this test condition, but does not establish cause. |
| E6U truck-only update | `180 veh/h`, `27.78 m/s`; target observed and arrived. | This condition succeeded; other test details differ. |
| E6V truck-only update | `0 veh/h`, `27.78 m/s`; target observed and run reached 120 seconds. | Zero flow alone did not reproduce the failure in this run. |
| F15C/F15D shared diagnostic | All 14 Python updates were accepted; S_NE11 truck request was `[0,60)`, `0 veh/h`, `0 m/s`, `vtype_truck1`, route `route_cali_S_NE11`; candidate route failed. | API calls succeeded before the SUMO route error; accepted calls do not prove insertion or exonerate later interactions. |

The zero-flow/zero-speed update remains a **suspected but unproven** contributor. E6V shows that zero flow alone was not sufficient to reproduce the failure in that run. Positive-speed cases succeeded in their respective contexts, but runs differed in callback subset, configuration, and stop conditions. No available comparison isolates speed as the sole changed factor. The evidence does not establish whether the update caused either the original `S_NE8 → S_NE13` failure or the candidate `S_NE11 → S_NE12` failure.

The S_NE11 calibrator XML is separately reported in F29 as defining `route_cali_S_NE11 = S_NE11 S_NE12 S_NE13`, with the first XML truck interval at `180 veh/h`, `27.78 m/s`. This XML value is not evidence that the Python `setFlow()` update has identical runtime effects.

### E6O controlled S_NE2 A/B/C diagnostic evidence

The later three-case diagnostic was run once per case in the isolated temporary root `C:\Users\bhara\AppData\Local\Temp\dtgm_e6o_sne2_abc_20261123_847bd21e5e814db692c229e2cf4038c6`. Its machine-readable summary is `suite_results.json`; individual results and logs are under `case_A`, `case_B`, and `case_C`. All three cases used SUMO 1.27.1, seed `28815`, 0.25-second steps, a 120-second limit, and `--ignore-route-errors`.

| Case | Demand/callback condition | Observed result | Interpretation |
|---|---|---|---|
| A | Probability-based `flow_truck1_S_NE2`; no Python calibrator callbacks | `flow_truck1_S_NE2.0` was not generated during 120 seconds; run completed to the time limit. | **INCONCLUSIVE** about target route resolution: no target vehicle was available to test. |
| B | Same probability-based target and demand; all 14 recorded Python calibrator calls replayed | Target was not generated during 120 seconds; all 14 calls succeeded. | **INCONCLUSIVE** about target route resolution. Successful `setFlow()` API calls do not prove target demand insertion or explain the absence of this probability-based vehicle. |
| C | One explicit S_NE2 truck, with the same 14 callbacks; target ID `flow_truck1_S_NE2.0` | Selected subtype `vtype_truck1216`; traversed `S_NE1 S_NE3 S_NE5 S_NE6 S_NE9 S_NE10 S_NE11 S_NE12 S_NE13` and arrived (TraCI observation at 100.25 s; vehroute output records 100.00 s). | **Technically successful under this explicit-vehicle diagnostic configuration.** It demonstrates this vehicle/type/route completed in this run, not that the probability-based flow resolves or that the route is the intended research demand. |

The explicit Case C vehicle is materially different from the probability-based target in A/B: it was directly instantiated with a complete route, so it bypassed the same incomplete-flow route-resolution and stochastic insertion conditions under investigation. Its successful completion therefore does not resolve the original S_NE1 failure, validate the F14 route, or establish production readiness for the S_NE2 flow.

All cases used `--ignore-route-errors`, which allowed SUMO to continue despite route errors and may cause invalid vehicles to be discarded or teleported. Unrelated warnings remained in the preserved Case B/C logs, including rejected vehicles at `S_NE11` to `S_NE12` and `E_NS1` to `E_NS7`; Case C's target success therefore did not make the overall loaded demand route-clean. This setting limits the evidence to a diagnostic comparison; it must not be treated as a production fix or validation. The runs also do not establish why the original probability-based S_NE2 target was not generated within 120 seconds. No production route was approved or modified.

## Why static connectivity is not enough

Static network inspection checks edge existence, declared connections, and lane permissions. It does not reproduce SUMO's complete simulation-time route construction under the exact loaded flow, vehicle-type distribution, stops, calibrator state, and shared-session callbacks. Earlier offline route-generation and isolated SUMO diagnostics succeeded in narrower contexts, while the shared-session candidate failed. Those successes demonstrate that a route can be generated under those diagnostic inputs; they do not prove the same route will resolve in the full shared-engine context or that it represents research intent.

## Research-owner decision — choose one disposition

Please select one disposition and provide the supporting research basis. No choice is preselected.

### A. Preserve the original route and investigate the underlying issue

Keep the original sparse `from/via/to` demand unchanged. Request investigation by the original model/scenario owner into the route-resolution failure and the S_NE11 calibrator interaction. Specify the intended route-resolution mechanism and whether the Python calibrator update should match the XML behavior. Any later diagnostic should vary one factor at a time and capture the generated truck's concrete type and route.

- Decision: ☐ Approve this disposition  ☐ Defer
- Research justification / instruction: ______________________________________________
- Approver: ______________________________  Date (YYYY-MM-DD): __________________
- Reference: ____________________________________________________________________

### B. Approve a specific alternative route

If an alternative is scientifically acceptable, state its exact ordered edge sequence and explain why it preserves or intentionally changes the study's traffic-demand meaning. The F14 candidate may be considered, but its shared-engine failure must be resolved and the route must not be treated as approved based solely on static connectivity or isolated diagnostic success.

- Exact approved route: ___________________________________________________________
- Demand artifact/version and hash to use: __________________________________________
- Research justification, including demand/route implications: _________________________
- Required recalibration or validation: ______________________________________________
- Decision: ☐ Approve this specific route  ☐ Defer
- Approver: ______________________________  Date (YYYY-MM-DD): __________________
- Reference: ____________________________________________________________________

### C. Request further investigation before deciding

Keep both original and F14 files unchanged and unapproved while the route and calibrator behavior are investigated. Specify the evidence or controlled comparison required before choosing a research demand.

- Investigation requested: ________________________________________________________
- Required evidence / acceptance criteria: ___________________________________________
- Decision: ☐ Request further investigation
- Approver: ______________________________  Date (YYYY-MM-DD): __________________
- Reference: ____________________________________________________________________

## Approval record

**Overall demand-route approval status: PENDING**  
Research owner/supervisor: ______________________________  Date: __________________  
Supporting decision/reference: ____________________________________________________

This decision concerns demand-route intent only. It does not authorize editing project inputs, changing calibrator behavior, updating the evaluation manifest, or executing SUMO. Those actions require their applicable follow-up review and authorization.

## Evidence sources and availability note

Reviewed the available `F29_demand_route_resolution_and_approval_report.md`, `F15D_SUMO_connection_failure_investigation.md`, the F14 report at `experimental_routes_f14_sne1/F14_engineering_route_experiment_preparation.md`, and the E6O A/B/C artifacts noted above. The requested root-level file `F37_demand_route_supervisor_decision_package.md` was not found; this existing F47 package is the available decision package. The requested `F13_demand_route_investigation report`, `E6T_read_only_calibrator_investigation.md`, and `E6W_consolidated_S_NE11_diagnostic_findings.md` were not found under those exact names in the project tree. F13 is present as `F13_demand_route_readiness_investigation.md`; F29 states that E6T/E6W are summarized from prior reports and that their separate raw reports were not located in the project root. Findings attributed to E6T/E6W above are therefore identified as consolidated prior evidence, not a fresh inspection of their raw artifacts. No separate index/reference file for F37/F47 was found that required updating.

No route, calibrator, dataset, manifest, or configuration file was modified. No SUMO, TraCI, tests, training, or evaluation was run. No supervisor approval is inferred.
