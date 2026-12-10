# F29 — Demand Route Resolution and Approval Report

## Executive finding

**Readiness verdict: NOT READY — research-owner route decision and runtime validation are still required.** The static and preserved runtime evidence identifies a route-resolution failure for the original S_NE1 truck flow, but it does not establish why SUMO fails in every shared-session context or establish a research-approved replacement route.

The original demand expresses sparse waypoints and relies on SUMO to resolve the intervening route. In the E6I shared-engine run, SUMO reported no connection from `S_NE8` to `S_NE13` and rejected `flow_truck1_S_NE1.0`. F14 adds intermediate edges to make a network-connected candidate sequence. That candidate is an engineering workaround, not evidence of the original scientific route; its shared-session runtime also failed, at `S_NE11` to `S_NE12`, despite static truck-permitted connections. E6T/E6W findings summarized in F13 make the S_NE11 Python calibrator speed value a plausible contributor, but do not prove causation.

No route is recommended as a research replacement. The supervisor/research owner must confirm the intended S_NE1 corridor and approve any changed route/demand before an XML correction or research evaluation.

## 1. Original research-defined demand

The current original flow file is `in/flow/flows.flows.xml`. Its S_NE1 car/truck declarations are at lines 26–27:

| Flow ID | Type | Begin/end | Demand | Declared route constraints | Depart settings |
|---|---|---|---|---|---|
| `flow_car1_S_NE1` | `vtype_car1` | `[0,86400)` | probability `0.07` | `from="S_NE1"`, `via="S_NE2 S_NE6 S_NE8"`, `to="S_NE13"` | `departPos="free"`, `departSpeed="max"` |
| `flow_truck1_S_NE1` | `vtype_truck1` | `[0,86400)` | probability `0.03` | `from="S_NE1"`, `via="S_NE2 S_NE6 S_NE8"`, `to="S_NE13"` | `departPos="free"`, `departSpeed="max"` |

The pair shares the origin, destination, and waypoint order; class, probability, and type differ. Other original south-to-north/east car/truck pairs are declared at lines 29–33: the S_NE2 pair has `via="S_NE3 S_NE6 S_NE9"`, and the S_NE3 pair has `via="S_NE4 S_NE7"`, with the same broad S_NE1 origin and S_NE13 destination pattern. Prior preserved errors identify the S_NE1 truck; no equivalent runtime failure for the S_NE2/S_NE3 pairs is established in the reviewed evidence.

The base `DT_GM_workday_dynamic_flow.sumocfg` references the original network and includes `in/flow/flows.flows.xml` in its ordered `additional-files` input at lines 25–30. It is not a `route-files` entry. F13 records the production configuration’s 0.25-second step, ballistic stepping, and `collision.mingap-factor=0`. The shared backend’s no-override path retains the original flow input; it does not edit the source config or flow XML.

### Meaning of the original route declaration

The ordered `from` / `via` / `to` values state the route constraints present in the XML. They do not spell out all intermediate edges between every pair of listed edges. Static network inspection cited by F13 finds no **direct** external-edge connection for `S_NE8` → `S_NE13` (and no direct connection for `S_NE2` → `S_NE6`); those facts alone do not prove that no multi-edge path exists. The actual shared-engine SUMO log is the stronger evidence for the failure in that run.

## 2. Failure evidence and what it establishes

### Original demand: E6I

The preserved E6I run used the original flow with `flow_file_override=None`. Its SUMO log reported:

```text
Warning: No connection between edge 'S_NE8' and edge 'S_NE13' found.
Warning: No route for vehicle 'flow_truck1_S_NE1.0' found.
Error: Vehicle 'flow_truck1_S_NE1.0' has no valid route.
```

This establishes the immediate rejection: SUMO could not produce a valid route for that generated truck under the original constraints and E6I input context, and reported the last constrained segment as `S_NE8` → `S_NE13`. It does **not** establish that the physical network lacks every path between these edges, that the flow XML is the sole cause, or that a particular truck subtype or calibrator command caused it. The run had one successful simulation-step call before termination; it did not complete a demand interval.

### Expanded candidate: E6L and F15C/F15D

The F14 candidate keeps the S_NE1 pair’s IDs, type, `[0,86400)` window, probabilities, origin/destination, and departure attributes, but expands both via sequences. E6L and the later F15C/F15D diagnostic using the same candidate hash recorded:

```text
Warning: No connection between edge 'S_NE11' and edge 'S_NE12' found.
Error: Vehicle 'flow_truck1_S_NE1.0' has no valid route from edge 'S_NE11' to stop edge 'S_NE12'.
```

F15D establishes that SUMO quit on this route error, producing process exit code 1; the next TraCI call then saw a closed connection. Before the error, the 14 Python calibrator `setFlow()` requests had been accepted. Its recorded S_NE11 truck request was `[0,60)`, zero veh/h, zero m/s, type `vtype_truck1`, route `route_cali_S_NE11`. The target’s concrete subtype, route, and arrival were not captured in the failing run. F15D expressly leaves the reason SUMO could not resolve the candidate segment unresolved.

## 3. Static candidate route and research meaning

F13 and the F14 static preparation report identify this network-connected S_NE1 continuation:

`S_NE1 → S_NE2 → S_NE5 → S_NE6 → S_NE8 → S_NE11 → S_NE12 → S_NE13`

The F14 file `experimental_routes_f14_sne1/flows.flows.f14_sne1.xml` changes only the two S_NE1 `via` attributes, to `S_NE2 S_NE5 S_NE6 S_NE8 S_NE11 S_NE12`. The candidate hash recorded by F14 is `76e4a4923b6f353e34ea4c3a9cf5657442a2bcce87890a3a1ce7dfd7feb173e5`; the original hash recorded there is `ca842a9920e5b62f56c39c588e938d818efe405be3ba22cba4596904b1354a54`.

F13/F14 statically checked the candidate edges and transitions against the network and found passenger and truck permissions. The network records connections S_NE11→S_NE12 through internal lanes and S_NE12→S_NE13. This confirms static connectivity and permission only; it does not overrule E6L/F15C runtime failures.

The added mandatory waypoints constrain the vehicles to an explicit corridor through S_NE5, S_NE11, and S_NE12. This can change route choice, edge occupancy, travel distance, and downstream traffic distribution relative to a solver-inferred path. Keeping each probability and type unchanged preserves the declared departure-generation parameters, but does not make the experiment behaviorally equivalent: the actual route constraints differ. F14 labels itself `ENGINEERING_ONLY_NOT_RESEARCH_APPROVED` and warns against final research use without approval.

No second independently validated S_NE1 alternative is established by the reviewed reports. F13 also lists connected S_NE2 and S_NE3 corridor candidates, but those belong to different flow pairs and do not establish an alternative intended path for the S_NE1 flows. Do not substitute either route for S_NE1 based only on connectivity.

## 4. Calibrator evidence: E6T/E6W findings

`in/add/cali/cali_S_NE_edge.add.xml:23` defines `route_cali_S_NE11` as `S_NE11 S_NE12 S_NE13`. The file’s S_NE11 truck calibrator (`caliTruck1_S_NE11_0`, around lines 1474–1477) is on S_NE11, uses `vtype_truck1`, and its XML first interval is `[0,60)`, 180 veh/h at 27.78 m/s, with `route_cali_S_NE11`.

F13’s consolidated account of the E6T/E6W line of investigation records this contrast:

| Existing diagnostic condition | Result in that run | Interpretation limit |
|---|---|---|
| E6R: no Python S_NE11 truck update; car-only update | Target truck was observed on the candidate route and arrived | One differing diagnostic context; not a replicated control |
| E6S: truck-only Python update, 0 veh/h and 0 m/s | Route failure; target subtype was unknown and target was not observed | Association only; no causal mechanism established |
| E6U: truck-only update, 180 veh/h and 27.78 m/s | Target was observed and arrived on the candidate route | Different single-run intervention and stop condition |
| E6V: truck-only update, 0 veh/h and 27.78 m/s | Target was observed and run reached 120 seconds | Zero flow alone did not reproduce this failure in that run |
| F15C/F15D shared diagnostic: all 14 updates, including 0/0 S_NE11 truck update | Candidate route failed after one successful step | Similar 0/0 value, but full callback/configuration context also differs |

E6T/E6W therefore make a zero-speed S_NE11 Python update a **plausible contributor** and a useful controlled factor. They do not prove that it caused either the original E6I S_NE8→S_NE13 error or the later candidate S_NE11→S_NE12 error. Different runs, callback subsets, demand files, stochastic vehicle selection, and stop conditions prevent attributing the route failure to the calibrator value. The XML calibrator’s positive speed does not prove that the Python update’s semantics or interaction are harmless.

The underlying E6T/E6W execution reports were referenced and summarized in F13/F16; this project-root review did not locate separate E6T/E6W report files. That limits independent inspection of their raw artifacts, not the quoted summary’s status as prior recorded evidence.

## 5. Route alternatives and validity implications

| Option | Status | Difference from original demand movement | Evidence / risk |
|---|---|---|---|
| Original sparse `from/via/to` declaration | Original research configuration; runtime failure reproduced | Constrains `S_NE1`, `S_NE2`, `S_NE6`, `S_NE8`, `S_NE13` in that order while leaving intermediate path resolution to SUMO | E6I reports failure at S_NE8→S_NE13. Underlying route-resolution mechanism remains unresolved. Preserve as source evidence; do not call runtime-ready. |
| F14 connected S_NE1 candidate | Engineering workaround only; not research-approved; shared runtime failure recorded | Adds mandatory S_NE5, S_NE11, and S_NE12 checkpoints. Changes route constraints even though departure probabilities/types/time/departure settings are preserved. | Static edge/permission checks pass; E6L/F15C route error at S_NE11→S_NE12. E6G-M3/E6O or E6R/E6U/E6V success in narrower contexts does not validate this shared-engine candidate or research intent. |
| New route or changed network connection | Not prepared or recommended | Could alter connectivity, routing, or vehicle availability and therefore demand realization | No supporting authority in inspected evidence. Would require an explicit study-design decision and separate validation. |

An offline route-generation success or a static connected chain is not equivalent to proof that the shared engine’s full flow/calibrator context accepts the route. A brief run that happens not to generate the probability-based target truck would also be inconclusive for the target route.

## 6. Research approval and exact owner decision needed

Before editing or selecting a route, obtain a written supervisor/research-owner decision that answers:

1. **What is the intended research corridor for `flow_car1_S_NE1` and `flow_truck1_S_NE1` from S_NE1 to S_NE13?** Confirm the ordered intermediate edges, or state that the original sparse waypoint declaration is intentional and specify the intended route-resolution mechanism.
2. **Is the F14 sequence an approved replacement demand or only an engineering workaround?** If approved, explicitly approve the exact sequence `S_NE1 → S_NE2 → S_NE5 → S_NE6 → S_NE8 → S_NE11 → S_NE12 → S_NE13`, and confirm that its additional waypoints and changed route constraints are scientifically acceptable.
3. **What demand artifact/version should the research evaluation use?** Identify the exact file/version and whether the original probability, type, time, and departure attributes remain required.
4. **How should S_NE11 calibrator updates be handled in the research scenario?** Confirm the scientifically specified XML/Python calibrator behavior. Do not adopt a nonzero speed fallback or suppress callbacks as an unapproved route fix.

If the owner cannot establish the intended route from authoritative project/research material, supervisor confirmation is necessary. Network connectivity alone is not sufficient authority to edit the original flow.

## 7. Static checks required after approval

Once the written decision names an exact approved route/demand, but before any runtime authorization:

1. Preserve and hash the original flow, network, calibrator, route-distribution, vehicle-type, restriction, detector, and SUMO config inputs.
2. Confirm the approved flow IDs are unique and the two paired declarations retain all non-route attributes unless the owner explicitly approved those changes.
3. Verify every route edge exists, every consecutive pair has a network connection, and car/truck permissions support each transition; record lane/internal-via details.
4. Validate the XML structure and verify the explicit flow override changes only the run-local flow entry, with every other input path/order unchanged.
5. Inspect any embedded detector/calibrator output destinations and verify they remain run-local.
6. State the runtime hypothesis and one-factor controls in advance. If the owner authorizes runtime validation, capture exact SUMO inputs/options, concrete target subtype/route, calibrator requests, logs, completed steps/time, and process/TraCI cleanup. Do not label route intent resolved from a test where the target was never generated.
7. Only after route approval and successful shared-path validation should the scenario be considered for an eight-controller evaluation plan. A short engineering validation does not itself prove full-day research validity.

## Evidence reviewed and safety

Reviewed `F13_demand_route_readiness_investigation.md`, `experimental_routes_f14_sne1/F14_engineering_route_experiment_preparation.md`, `F15D_SUMO_connection_failure_investigation.md`, `F16_consolidated_readiness_and_route_analysis.md`, the current original `in/flow/flows.flows.xml`, F14 flow copy, `DT_GM_workday_dynamic_flow.sumocfg`, `in/motorway_GE_edges_300m_x16.net.xml` findings cited by F13/F14, and `in/add/cali/cali_S_NE_edge.add.xml`. E6T/E6W results are available here through the consolidated F13/F16 findings, not separate project-root report files.

No SUMO, SUMO-GUI, TraCI, simulation, training, evaluation, pipeline, test, or checkpoint was run or loaded. No original flow, route, calibrator, network, or configuration file was changed. This report is not approval to change a route or execute a SUMO test.
