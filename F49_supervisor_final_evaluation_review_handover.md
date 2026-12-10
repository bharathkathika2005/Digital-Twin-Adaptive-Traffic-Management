# F49 — Supervisor Final Evaluation Review Handover

## Current decision status

All three decisions in this handover are **PENDING**. The entries below preserve the existing F45–F47 recommendations and uncertainties; they are not approvals, registry assignments, or execution authorization. The eight-controller evaluation remains blocked until the route, checkpoint, and reproducibility gates are resolved and recorded in the operational manifest.

## Decision 1 — Scenario-II S_NE1 demand route

### Evidence

- **Original demand:** `in/flow/flows.flows.xml` declares both `flow_car1_S_NE1` and `flow_truck1_S_NE1` with `from="S_NE1"`, `via="S_NE2 S_NE6 S_NE8"`, `to="S_NE13"`. The original shared-engine E6I run reported no connection from `S_NE8` to `S_NE13` and rejected `flow_truck1_S_NE1.0`.
- **F14 engineering candidate:** `experimental_routes_f14_sne1/flows.flows.f14_sne1.xml` adds mandatory waypoints, yielding `S_NE1 → S_NE2 → S_NE5 → S_NE6 → S_NE8 → S_NE11 → S_NE12 → S_NE13`. F14 identified this as engineering-only, not research-approved. Static checks reported network connectivity and car/truck lane permissions, but E6L/F15C/F15D shared-session runs reported failure at `S_NE11 → S_NE12` for the target truck.
- **Calibrator evidence:** E6R, E6S, E6U, E6V, and F15C/F15D show different outcomes under different calibrator callback contexts. The S_NE11 truck update at `0 veh/h, 0 m/s` is a plausible contributor, but zero flow alone did not reproduce the failure in E6V. No controlled evidence establishes that zero speed caused either route failure.
- Static connectivity and isolated route-generation successes do not establish successful route resolution in the full shared-engine context, nor do they establish the intended research corridor.

### Research-owner choices

Choose one disposition; no route is selected here:

1. **Preserve the original route** and ask the original model/scenario owner to investigate the route-resolution and calibrator/simulation issue.
2. **Approve a specific alternative route** with an explicit research justification, exact edge sequence and demand artifact/version. Define required shared-path validation and any recalibration or demand validation. F14 is not production-ready on current evidence.
3. **Request further investigation** before deciding; keep original and candidate inputs unchanged and unapproved.

**Decision status: PENDING**  
Selected disposition / exact approved route (if any): __________________________________  
Research rationale / required validation: ____________________________________________  
Approver: ______________________________  Date: ______________  Reference: __________________

## Decision 2 — DQN checkpoint assignments

The checkpoint package recommends candidates for owner review but does not approve them. Existing evaluation records are not demonstrably linked to the exact candidate checkpoint hashes. Seed values below are training seeds, not evaluation seeds.

| Family | Proposed file / path | SHA-256 | Training seed | Compatibility evidence and unresolved concerns | Status |
|---|---|---|---:|---|---|
| Original DQN | **No recommendation.** Candidates conflict: prepared-run reward-v2 `prepared_dataset_runs\\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\\simulation_outputs\\dqn_vsl_reward_v2_model.pth`; root reward-v2 `dqn_vsl_reward_v2_model.pth`; fresh reward-v3 `dqn_vsl_reward_v3_model_fresh_seed42.pth` | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` (prepared v2); `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` (root v2); `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` (v3) | 42 for listed candidates | No Original tensor check. Reward-v2 is the configured contract, but candidate/result provenance is unresolved; reward-v3 is a distinct model/reward version. | **PENDING — provenance and reward-version decision** |
| Improved DQN | `dqn_vsl_improved_model_seed123.pth` | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | 123 | F21 strict tensor compatibility verified for this exact file. Historical evaluation is not hash-bound and full completion is unverified. | **PENDING** |
| Stability-aware DQN | `dqn_vsl_stability_aware_model_seed42.pth` | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | 42 | Conditional speed-first recommendation; tensor compatibility not verified for seed 42. F21 verified the different seed-123 file, not this candidate. Evaluation is not hash-bound and completion is unverified. | **PENDING** |
| Adaptive-congestion DQN | `dqn_vsl_adaptive_congestion_model_seed42.pth` | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | 42 | Recommendation based on descriptive same-family evidence; tensor compatibility not verified for seed 42. F21 verified the different seed-123 file. Evaluation is not hash-bound and completion is unverified. | **PENDING** |

For Original DQN, the table lists evidence candidates, not a proposed assignment. Before any assignment is recorded, approve the family/reward contract and exact file, hash, and training seed. Verify every selected file's current hash and tensor compatibility; F21 evidence applies only to the exact files it loaded. Do not substitute a checkpoint automatically.

**Decision status: PENDING for all four families**  
Approved exact checkpoint path/hash/training seed per family (or defer): __________________  
Approver: ______________________________  Date: ______________  Reference: __________________

## Decision 3 — Reproducibility policy

| Policy item | Current evidence / proposal | Supervisor decision |
|---|---|---|
| SUMO seed | `28815` is the current configured candidate in `simulation_config.json` and the draft manifest. Proposed for consideration as a common seed across all controllers; it is **not approved**. | **PENDING** — approve `28815` or specify another common value: __________________ |
| Hourly session reset | Current backend starts a new SUMO process for each hourly session and passes the configured seed to each. Proposal: reset each hourly session to the same approved seed for every controller. This supports paired initial conditions but may repeat hourly randomization patterns and cannot guarantee identical trajectories as controller actions diverge. | **PENDING** — approve same-seed hourly reset or specify another policy: __________________ |
| Ramp-flow solver RNG | Draft `ramp_flow_solver_seed` is `null`/unset. Proposal: choose a separate approved integer seed and initialize an independent per-strategy RNG object from that common value. Identical initial streams do not guarantee identical solver outputs if inputs/call patterns differ. | **PENDING** — solver seed and policy: __________________ |
| Replications | Draft policy is unset. One paired full-day run per controller is less costly but descriptive for one seed condition. Multiple paired replications can characterize variability but require a predeclared seed roster, count, pairing, and reporting method and materially increase runtime. No choice is made here. | **PENDING** — one run or paired replications; count/roster if applicable: __________________ |

**Keep seed roles distinct:** DQN training seed identifies how checkpoint weights were trained; SUMO seed initializes simulation randomness; solver seed initializes randomized ramp-flow search. Do not derive one from another or reuse a training seed by implication.

**Decision status: PENDING**  
Approver: ______________________________  Date: ______________  Reference: __________________

## Supervisor sign-off

Demand-route decision: ☐ Pending  ☐ Decision recorded in attached reference  
DQN checkpoint assignments: ☐ Pending  ☐ Decision recorded in attached reference  
Reproducibility policy: ☐ Pending  ☐ Decision recorded in attached reference  

Supervisor / research owner name: ________________________________________________  
Signature: ________________________________________________  Date: ______________  
Comments / conditions: ___________________________________________________________

## After approval

1. Record each decision and supporting reference in the operational manifest v2; verify approved status, approver, canonical date, and exact matching artifact hashes/seeds. Keep the blocked F17/F18 draft unchanged.
2. Validate the approved demand statically and, if required by the decision, through the shared session path. Recalculate the approved input hashes.
3. Verify the exact selected checkpoint files and strict architecture compatibility. Obtain separate authorization before any newly required checkpoint loading.
4. Create a new isolated operational manifest and output roots; run fail-closed suite preflight. Any mismatch or pending field blocks the whole suite.
5. Review preflight results and obtain **separate explicit runtime authorization** naming the exact suite/manifest and output locations. This handover and the approvals above do not authorize SUMO execution.
6. After a separately authorized run, accept results only if all eight controllers complete the full approved schedule and cleanup checks; then validate aggregation and final report outputs without overwriting prior results.

## Execution authorization reminder

**No SUMO evaluation is authorized by this document.** Actual evaluation requires separate explicit runtime authorization after all demand, checkpoint, seed-policy, compatibility, manifest, and output-isolation gates pass.

## Source documents reviewed

- `F45_supervisor_dqn_checkpoint_approval_package.md`
- `F46_supervisor_reproducibility_approval_package.md`
- `F47_supervisor_demand_route_approval_package.md`
- `F48_final_eight_controller_execution_checklist.md`

No project configuration, manifest, registry, route, calibrator, checkpoint, or historical output was changed. No tests, SUMO, TraCI, checkpoint loading, training, or evaluation were run.
