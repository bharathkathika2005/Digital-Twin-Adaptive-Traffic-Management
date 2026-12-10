# F13 — Scenario-II Demand and Route Readiness Investigation

**Review type:** Read-only source, XML, network, and preserved-artifact inspection  
**Project:** `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`  
**Overall assessment:** The original demand has reproduced route failures in shared-engine runs. Connected engineering-only route sequences can be identified statically, but neither they nor the original demand are established as ready for full evaluation.

## Executive summary

The original SUMO configuration loads `in/flow/flows.flows.xml` as an additional file alongside the vehicle-type distribution, route distributions, detector definitions, seven calibrator files, and truck speed restrictions. The original S_NE1 truck flow declares `S_NE1` as its origin, `S_NE2 S_NE6 S_NE8` as mandatory waypoints, and `S_NE13` as its destination. Its probability-based departures run over `[0,86400)`.

The network has no direct external-edge connection from `S_NE8` to `S_NE13`. The shared-engine original-demand run E6I logged that exact missing connection and then rejected `flow_truck1_S_NE1.0`. Earlier shared-engine run E6J and experimental/candidate runs also recorded route failures, although at the `S_NE11`–`S_NE12` segment under their respective configurations. Static inspection finds connected candidate edge sequences, including a complete S_NE1 sequence, but route intent is not documented authoritatively and the candidate has not passed full shared-engine runtime validation.

Calibrator evidence narrows but does not establish a cause for the differing runtime outcomes. `GenevaCalibratorAdapter` builds fourteen Python updates from prepared data and sends them through the session-owned TraCI connection before initial routing and before the first simulation step. Its mainline truck speed can be zero when no positive truck-speed measurements contribute. E6S reproduced a failure with the S_NE11 truck call at zero flow and zero speed; E6V succeeded with zero flow and positive speed, while E6U succeeded with positive flow and speed. These are isolated runs, not replicated causal evidence. No source or XML correction is justified from this audit alone.

## 1. Original demand configuration overview

`DT_GM_workday_dynamic_flow.sumocfg:25-30` references the Geneva network and the following twelve `additional-files`, in order:

1. `in/add/vtype/vtype_distribution.add.xml`
2. `in/route/routesDistributions.rou.xml`
3. `in/flow/flows.flows.xml`
4. `in/add/detector/detectors.add.xml`
5. `in/add/cali/cali_E_NS_edge.add.xml`
6. `in/add/cali/cali_S_NE_edge.add.xml`
7. `in/add/cali/cali_N_ES_edge.add.xml`
8. `in/add/cali/cali_N_ES_onRamp1.add.xml`
9. `in/add/cali/cali_ES_N_onRamp1.add.xml`
10. `in/add/cali/cali_x15_E_onRamp.add.xml`
11. `in/add/cali/cali_x16_N_onRamp.add.xml`
12. `in/add/motorway_restrictions.add.xml`

The config sets a `0.25` second step, ballistic stepping, and `collision.mingap-factor=0`; begin/end settings are commented out in the base config. The flow file is loaded as an additional file, not listed in `route-files`. In shared execution, `SumoSession` generates a run-local config and the no-override path keeps the original flow selection; E6I's execution report records `flow_file_override=None` and one original flow reference in the original SUMO config.

## 2. Failing original routes

The original S_NE1 pair appears in `in/flow/flows.flows.xml:26-27`:

| Flow | Type | Time / demand | Declared path | Departure settings |
|---|---|---|---|---|
| `flow_car1_S_NE1` | `vtype_car1` | `[0,86400)`, probability `0.07` | from `S_NE1`; via `S_NE2 S_NE6 S_NE8`; to `S_NE13` | `departPos="free"`, `departSpeed="max"` |
| `flow_truck1_S_NE1` | `vtype_truck1` | `[0,86400)`, probability `0.03` | from `S_NE1`; via `S_NE2 S_NE6 S_NE8`; to `S_NE13` | `departPos="free"`, `departSpeed="max"` |

The other original pairs at lines 29-33 use the same origin/destination and probabilities by class: S_NE2 declares via `S_NE3 S_NE6 S_NE9`; S_NE3 declares via `S_NE4 S_NE7`.

Parsing `in/motorway_GE_edges_300m_x16.net.xml` confirms that the named edges exist. For the S_NE1 original sequence, direct edge-to-edge connection records exist for `S_NE1→S_NE2` and `S_NE6→S_NE8`; no direct connection records exist for `S_NE2→S_NE6` or `S_NE8→S_NE13`. In particular, the last waypoint-to-destination segment is not directly connected. This is consistent with, but by itself does not explain all SUMO route-construction semantics behind, the runtime error.

E6I's preserved report and `hour_00\sumo.log` record:

```text
Warning: No connection between edge 'S_NE8' and edge 'S_NE13' found.
Warning: No route for vehicle 'flow_truck1_S_NE1.0' found.
Error: Vehicle 'flow_truck1_S_NE1.0' has no valid route.
```

The run failed at startup/first-step processing, with one successful simulation-step call recorded, zero completed 60-second intervals, and a failed strategy summary. This establishes a reproduced failure for that run/configuration. It does not prove whether SUMO's interpretation of incomplete `from`/`via`/`to` routing, another loaded input, or an interaction caused the rejection.

## 3. Static network connectivity and permissions

The following candidate continuations were checked against the current network's external-edge `<connection>` definitions. Every listed edge exists, each consecutive pair has at least one direct connection, and each lane on these edges has an `allow` set containing both `passenger` and `truck`:

| Candidate corridor | Directly connected transitions | Static result |
|---|---|---|
| S_NE1 | `S_NE1→S_NE2→S_NE5→S_NE6→S_NE8→S_NE11→S_NE12→S_NE13` | All seven transitions connected; no car/truck permission exclusion found |
| S_NE2 | `S_NE1→S_NE3→S_NE5→S_NE6→S_NE9→S_NE10→S_NE11→S_NE12→S_NE13` | All eight transitions connected; no car/truck permission exclusion found |
| S_NE3 | `S_NE1→S_NE4→S_NE5→S_NE7→S_NE10→S_NE11→S_NE12→S_NE13` | All seven transitions connected; no car/truck permission exclusion found |

The `S_NE11→S_NE12` connection records are at `in/motorway_GE_edges_300m_x16.net.xml:1856-1858`, through internal lanes `:J101_0_0`, `:J101_0_1`, and `:J101_0_2`; the `S_NE12→S_NE13` records are at lines 1859-1862. `S_NE8→S_NE11` appears at line 1876. Those facts establish static lane/edge connectivity in the network XML, not that SUMO will accept every route under every flow/calibrator/configuration context.

The original waypoint lists omit intermediate edges in their printed `from + via + to` sequence; absent a direct connection between two waypoint edges does not alone prove there is no path between those required waypoints. The original route's final `S_NE8` to `S_NE13` failure is additionally supported by E6I runtime evidence.

## 4. Calibrator interaction analysis

### XML definitions

`in/add/cali/cali_S_NE_edge.add.xml:23` defines `route_cali_S_NE11` as `S_NE11 S_NE12 S_NE13`. Lines 25 onward define car and truck calibrators on edge `S_NE11`, position `0`, with `jamThreshold="0.5"`. The truck calibrator ID is `caliTruck1_S_NE11_0` and its allowed type is `vtype_truck1`; its first XML interval is `[0,60)`, `180` vehicles/hour at `27.78` m/s, with route `route_cali_S_NE11`, `departPos="random_free"`, and `departSpeed="max"`. The paired car calibrator uses `vtype_car1` and the same route/flow/speed/departure settings. The XML contains hourly-interval definitions through the full day. `network_config.json:65-70` maps the S_NE group to this edge, these two calibrator IDs, and this route.

`in/add/motorway_restrictions.add.xml` applies a `truck` restriction speed of `27.78` to type `highway.motorway`; no route rewrite is expressed there. Static inspection alone does not establish any further effect on target-flow route construction.

### Shared adapter behavior

`sumo_calibrator_adapter.py`:

- `calculate_vehicle_class_inputs()` at lines 123-153 sums class flows across mapped detectors, converts speed values from km/h to m/s, and averages speed using only positive speed samples. If there are no positive truck-speed samples, the computed truck speed is zero; zero is accepted by `_finite_nonnegative`.
- `GenevaCalibratorAdapter._build_flows()` at lines 416-470 creates fourteen `CalibratorFlow` objects. For traffic-group calibrators, it uses the detector-derived class flow and speed. The separate ramp branch uses zero truck flow with the configured positive default speed, but that branch is not the S_NE11 mainline group.
- `GenevaCalibratorAdapter.update()` at lines 472-540 validates the interval, calculates traffic/ramp values, then calls `connection.calibrator.setFlow()` for each object in order, passing begin, end, flow, speed, vehicle type, route ID, `departLane="free"`, and `departSpeed="max"`. It does not replace zero flow or zero speed with a fallback in this call path. It warns that an exception may occur after earlier updates have already been applied.

`shared_sumo_evaluation_engine.py:579-620` starts the session and then calls the calibrator update provider for the current row before initial route setup and stepping. The engine comments state this ordering explicitly. These Python updates target calibrator IDs already loaded from XML; the source code shows the API calls and values, but does not by itself establish SUMO's internal scheduling effects on the unrelated demand flow.

### Historical interaction evidence

E6T/E6W consolidated results distinguish observations from causation:

| Diagnostic | S_NE11 Python truck update | Target truck result | Meaning / limit |
|---|---|---|---|
| E6R | No truck update; car-only update | Target `flow_truck1_S_NE1.0` observed as `vtype_truck11`, traversed S_NE1 candidate route, arrived | Car-only condition succeeded in this run; not a replicated control |
| E6S | `0` veh/h, `0` m/s | Route error after one successful step; target subtype and route state unknown | Failure coincided with this truck-only call; no causal mechanism proven |
| E6U | `180` veh/h, `27.78` m/s | Target observed as `vtype_truck11`, same candidate route, arrived | Target route succeeded in that run; run stopped at target arrival before 120 seconds |
| E6V | `0` veh/h, `27.78` m/s | Target observed as `vtype_truck11`, same candidate route, arrived; run reached 120 seconds | Zero flow alone did not reproduce in this run; single-run comparison only |

E6W therefore identifies zero speed as a stronger suspect than zero flow, not a proven cause. E6S did not observe the target before the failure and did not establish its subtype. The successful runs show that the route has succeeded in isolated SUMO executions under some conditions, but do not prove the original route, full-day demand, or shared-engine run is valid.

## 5. Original versus experimental routes

The experimental file `experimental_routes/flows.flows.experimental.xml` retains the six S_NE flow IDs, types, time bounds, probabilities, and departure settings, but expands their `via` sequences. For S_NE1, it adds `S_NE5`, `S_NE11`, and `S_NE12`, yielding the statically connected candidate in section 3. The S_NE2 and S_NE3 experimental pairs likewise add intermediate edges.

E6L's candidate-flow shared-engine test still failed for `flow_truck1_S_NE1.0`, with a log reporting no connection between `S_NE11` and `S_NE12`, despite static network connection records. That discrepancy demonstrates why XML connectivity checks are not a substitute for SUMO runtime verification and why no experimental candidate can be treated as runtime-ready from static inspection alone. E6G-M3 duarouter success and E6O isolated success are useful but narrower evidence; they are not full shared-engine or full-day validation.

## 6. Prior E6 evidence and limitations

| Evidence | Result | What it establishes | What it does not establish |
|---|---|---|---|
| E6I original-demand shared-engine run | Failed with missing `S_NE8→S_NE13` warning and invalid target truck route | Original flow can fail in the shared-engine context; recorded inputs used original flow and no override | General cause across all runs or all vehicle subtypes |
| E6J/E6L shared-engine route failures | Invalid-route errors at `S_NE11→S_NE12` under experimental/candidate routing | Failure recurred with those run contexts | That static network connection is absent, or that route XML alone is the cause |
| E6G-M3 duarouter / E6O isolated route evidence | Route generation/simulation succeeded in limited contexts | A connected route can be resolved and target has traversed it in an isolated run | Full shared-engine integration or research-route intent |
| E6Q/E6S vs E6R/E6U/E6V | Outcomes differed with S_NE11 calibrator update values | Calibrator update value is a plausible factor for further isolation | Causality, reproducibility, or the selected subtype during failure |

E6R/E6U/E6V and E6I/E6L are not interchangeable runs: input routing, callback conditions, stop conditions, and available artifacts differ. SUMO's stochastic vehicle generation and type selection also mean a common seed by itself is not evidence that the same concrete truck subtype or identical random draws occurred.

## 7. Engineering candidate assessment

**Engineering-only candidate identified; not research-approved.** For the S_NE1 car/truck pair only, the statically connected continuation is:

`S_NE1 → S_NE2 → S_NE5 → S_NE6 → S_NE8 → S_NE11 → S_NE12 → S_NE13`

It replaces the original `via="S_NE2 S_NE6 S_NE8"` with `via="S_NE2 S_NE5 S_NE6 S_NE8 S_NE11 S_NE12"` in `flow_car1_S_NE1` and `flow_truck1_S_NE1`. The six-flow experimental file offers corresponding connected candidate continuations for S_NE2 and S_NE3 as listed in section 3.

This is a technical network-connected continuation only. Repository evidence reviewed in the prior E6 route-intent investigations did not establish these expanded waypoint lists as the original research intent. Changing original flow definitions is therefore not scientifically justified by this audit. Do not use these candidates for final research results without explicit research-owner approval and controlled runtime validation.

## 8. Remaining blockers and next steps

1. **Resolve route intent with the research owner.** Confirm the required S_NE origin/corridor/destination semantics from authoritative study documentation or supervisor approval before changing demand.
2. **Use a disposable, explicitly experimental configuration for any technical validation.** Preserve the original flow file and all historical diagnostics. Before another SUMO run, isolate the S_NE11 truck calibrator setting as the E6T/E6W evidence suggests, changing one factor at a time; record selected type, target route, vehicle IDs, interval values, logs, and successful-step/time status.
3. **Validate the selected demand through the shared engine only after route intent and calibrator semantics are settled.** Successful offline route generation or a short isolated run does not establish full-day execution readiness.
4. **Do not begin the eight-controller evaluation yet.** The demand path must be approved and the shared-engine full-run behavior must be validated; this report does not assess checkpoint readiness.

## 9. Verdicts

- **Static route validity:** The three candidate continuations are connected and car/truck-permitted in the inspected network XML. The original S_NE1 declared sequence has no direct `S_NE8→S_NE13` connection and that failure is recorded at runtime. Static validity does not establish full SUMO route acceptance.
- **Shared-engine runtime readiness:** **NOT READY.** The original demand and the candidate demand both have preserved shared-engine failures; the calibrator interaction remains unresolved.
- **Research approval:** **NOT ESTABLISHED.** Candidate routes are engineering proposals only.
- **Full-day evaluation readiness:** **NOT READY.** Route intent, calibrator behavior, and full shared-engine execution remain unverified.

## Scope and safety

Inspected the original SUMO config, original and experimental flow XML, network XML, route-distribution XML, vehicle-type distribution, S_NE calibrator XML, restrictions XML, `network_config.json`, `sumo_calibrator_adapter.py`, `shared_sumo_evaluation_engine.py`, and preserved E6I/E6L/E6T/E6U/E6V/E6W reports/artifacts. No project files other than this requested report were changed. No SUMO, SUMO-GUI, TraCI, duarouter, pipeline, tests, simulation, training, evaluation, or checkpoint loading was run. The findings are static inspection plus previously preserved runtime evidence; this task performed no new runtime validation.
