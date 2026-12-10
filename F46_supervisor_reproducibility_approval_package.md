# F46 — Supervisor Reproducibility Approval Package

## Purpose and current status

This decision package records the reproducibility choices that need supervisor or research-owner approval before the final eight-controller evaluation. The existing configuration and implementation are described as evidence only; they do not constitute approval. **Every decision below is PENDING.** No seed or replication policy is approved by this document.

The F17/F18 draft is explicitly non-operational. It contains `sumo_seed: 28815`, `ramp_flow_solver_seed: null`, and null seed-policy approval values. F40 added fail-closed metadata and validation for these approvals; it did not populate or approve them.

## Decisions for approval

### 1. SUMO simulation seed

| Item | Record |
|---|---|
| Current evidence/configuration | `simulation_config.json` and the F17/F18 draft specify SUMO seed `28815`. F32/F36 describe this as the existing configured candidate. |
| Proposed policy | Use one supervisor-approved SUMO seed in common across all eight controllers. `28815` is a candidate for consideration only. |
| Decision status | **PENDING** |
| Approved SUMO seed (if approved) | ______________________________ |
| Approver / research owner | ______________________________ |
| Approval date (YYYY-MM-DD) | ______________________________ |
| Decision reference / rationale | ______________________________ |

### 2. Hourly SUMO session reset policy

| Item | Record |
|---|---|
| Current evidence/configuration | The shared engine starts a new SUMO process for each hourly session and currently passes the common configured SUMO seed to each session. The draft leaves `sumo_seed_reset_each_hour` null. |
| Proposed policy | Consider restarting each hourly session with the same approved SUMO seed for every controller. This gives corresponding hourly sessions a common initial random seed and supports a paired comparison. |
| Benefits and limitations | Resetting the seed makes hourly starting conditions reproducible and avoids carrying one continuous SUMO RNG stream across process boundaries. It can repeat the same initial randomization pattern each hour. Equal initial seeds do **not** guarantee equal random-number consumption, vehicle insertions, routes, or traffic trajectories after controller actions cause traffic states to diverge. |
| Decision status | **PENDING** |
| Decision (same approved seed each hour / other policy) | ______________________________ |
| Approver / research owner | ______________________________ |
| Approval date (YYYY-MM-DD) | ______________________________ |
| Decision reference / rationale | ______________________________ |

### 3. Ramp-flow solver RNG seed and independence policy

| Item | Record |
|---|---|
| Current evidence/configuration | The F17/F18 draft has `ramp_flow_solver_seed: null` and marks it unresolved. F36 describes the implemented suite mechanism: a separate NumPy `Generator` is created per strategy from the common solver seed and injected into that strategy's ramp-flow provider. |
| Proposed policy | Choose a separate approved integer solver seed, distinct from the SUMO seed and all DQN training seeds. If approved, retain independent per-strategy RNG objects initialized from that same solver seed, as implemented. This pairs their initial draw streams without sharing mutable RNG state. |
| Benefits and limitations | Separate objects prevent one controller from advancing another controller's generator. Identical initial streams do not guarantee identical solver outputs: traffic observations and solver call patterns can differ. The exact seed is currently unset and must not be inferred from `28815`, `dqn_random_seed`, or a checkpoint seed. |
| Decision status | **PENDING** |
| Approved solver RNG seed (if approved) | ______________________________ |
| Independence policy (approve proposed / specify another) | ______________________________ |
| Approver / research owner | ______________________________ |
| Approval date (YYYY-MM-DD) | ______________________________ |
| Decision reference / rationale | ______________________________ |

### 4. Replication policy

| Option | Trade-off |
|---|---|
| One full-day run per controller | Lower runtime and storage cost; provides a paired descriptive comparison under one seed setting. It does not estimate between-seed variability or support strong statistical claims. |
| Multiple paired replications | Run every controller under each predeclared SUMO seed, with a documented paired solver-seed policy. This can characterize variability and support uncertainty analysis, but substantially increases runtime and storage. The replication count, seed roster, pairing, and aggregation method must be set in advance. |

| Item | Record |
|---|---|
| Current evidence/configuration | The existing suite is designed to run one complete eight-strategy suite. F32/F36 state that it does not itself provide multi-seed statistical inference. The draft leaves `replication_policy` null. |
| Proposed policy | No option is selected. Choose based on the intended research claim; do not treat a single-seed comparison as evidence of robustness or statistical significance. |
| Decision status | **PENDING** |
| Decision (one run / paired replications) | ______________________________ |
| Replication count and approved seed roster, if applicable | ______________________________ |
| Approver / research owner | ______________________________ |
| Approval date (YYYY-MM-DD) | ______________________________ |
| Decision reference / rationale | ______________________________ |

### 5. DQN checkpoint training seeds

| Item | Record |
|---|---|
| Current evidence/configuration | Training seeds identify the stochastic training runs that produced candidate weights. The preferred technical candidates are Original DQN seed 42 (prepared-run reward-v2; SHA-256 `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690`), Improved DQN seed 123, Stability-aware DQN seed 42, and Adaptive-congestion DQN seed 42. These are checkpoint training seeds, not runtime traffic-responsive choices. Exact assignments still need approval. |
| Proposed policy | For each DQN family, approve the exact checkpoint path, SHA-256, and explicitly established training seed as a checkpoint assignment. Keep this training seed as model provenance only; do not reuse it automatically as a SUMO seed or solver seed. |
| Decision status | **PENDING** |
| Approved checkpoint assignments | Record separately in the checkpoint approval package/manifest after exact file, hash, and training-seed approval. |
| Approver / research owner | ______________________________ |
| Approval date (YYYY-MM-DD) | ______________________________ |
| Decision reference / rationale | ______________________________ |

## Seed terminology for the decision record

- **Training seed:** identifies randomness used while training a checkpoint; it is tied to the model's provenance.
- **SUMO seed:** initializes the traffic simulator's random process for a session.
- **Solver seed:** initializes the ramp-flow optimization's randomized search through its injected RNG.

These are separate fields with separate purposes. A common initial seed is a reproducible starting condition, not a promise of the same random-number sequence after differing draw counts, and not a promise of identical simulation trajectories when controller actions change traffic.

## Approval summary

| Decision | Current value/status | Supervisor decision | Approver and date |
|---|---|---|---|
| SUMO seed | Candidate `28815`; not approved | **PENDING** | ______________________________ |
| Reset same approved SUMO seed each hour | Current backend behavior; approval unset | **PENDING** | ______________________________ |
| Separate ramp-flow solver seed | Unset (`null`) | **PENDING** | ______________________________ |
| Independent per-strategy solver RNG policy | Implemented capability; approval unset | **PENDING** | ______________________________ |
| Replication policy | Unset (`null`) | **PENDING** | ______________________________ |
| DQN training seed per approved checkpoint | Must be explicitly tied to exact file/hash | **PENDING** | ______________________________ |

**Approval record:** Supervisor/research owner ______________________________  **Date:** __________________  **Reference:** ______________________________

Approving this seed-policy package does not approve a demand route, assign DQN checkpoints, or authorize SUMO execution. Those remain separate gates.

## Evidence reviewed

- `F32_solver_seed_and_reproducibility_audit.md`
- `F36_solver_seed_policy_proposal.md`
- `F39_operational_manifest_preflight_gap_check.md`
- `F40_manifest_preflight_provenance_implementation_report.md`
- `F45_supervisor_dqn_checkpoint_approval_package.md`
- `F17_F18_eight_controller_manifest_draft.json` (current seed and pending-approval fields)

No source code, manifest, registry, or evaluation settings were changed. No tests, SUMO, TraCI, checkpoint loading, training, or evaluation were run.
