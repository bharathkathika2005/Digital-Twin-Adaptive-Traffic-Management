# F32 — Solver Seed Policy and Reproducibility Audit

**Project:** DT-GM Geneva Motorway Scenario-II  
**Review type:** Read-only source and report inspection  
**Verdict:** **SEED POLICY NOT READY FOR FINAL SUITE**

The shared framework has the necessary mechanisms for consistent SUMO seeding and paired ramp-flow solver randomness, but the current suite draft leaves the solver seed unset and the project owner has not approved a final evaluation-seed protocol. The configured SUMO seed is `28815`; this audit does not declare it the final approved value.

## 1. Seed inventory

| Seed / source | Current use | Scope and finding |
|---|---|---|
| `simulation_config.json:3`, `random_seed=28815` | SUMO simulation | Passed by the shared assembler into `SumoSessionFactory`; the session command includes `--seed <seed>` (`shared_evaluation_assembler.py`, `sumo_session_backend.py`). The suite manifest records it as `sumo_seed`. It is configured, not owner-approved as the final comparison policy. |
| `simulation_config.json:16`, `dqn_random_seed=42` | Legacy prepared DQN runner | `run_dqn_prepared_evaluation.py` seeds Python `random`, NumPy’s global RNG, and PyTorch with this value (around lines 144–147). This entry is not the shared suite’s ramp-flow solver seed and is not used to select actions by the shared greedy adapters. The simulation config snapshot is embedded in the suite manifest, but no separate suite `python_seed` field exists. |
| Training seeds 21, 42, 123 | DQN training runs | The seed-specific Improved, Stability-aware, and Adaptive training files call `random.seed`, `np.random.seed`, and `torch.manual_seed` using their `SEED` constant. These are model-training seeds, not SUMO evaluation seeds. Original DQN has separate historical seed-42 provenance; checkpoint selection remains unresolved per F28. |
| DQN evaluation script seeds | Legacy standalone evaluation scripts | Family-specific seed-21/42/123 scripts generally seed Python, NumPy, and PyTorch and set `agent.epsilon=0`. These are legacy script settings, separate from the shared evaluation path. Filename alone is not reliable: `DT_GM_DQN_evaluation_batch_seed21.py` and `DT_GM_DQN_evaluation_batch_seed123.py` both set `SEED=42`. F20–F28 also find that legacy result CSVs do not reliably bind a result to checkpoint bytes. |
| `ramp_flow_solver_seed` | Geneva ramp-flow Simplex search | `EvaluationSuitePlan` requires an integer seed, and the F17/F18 draft sets it to `null` with status `UNRESOLVED_NOT_SELECTED`. `shared_evaluation_suite.py` creates a fresh `np.random.default_rng(seed)` for each strategy and injects it into `GenevaRampFlowProvider`. This is the active stochastic component that needs a suite seed decision. |
| Controller-local RNG | Shared DQN/fixed controllers | No controller-specific random generator is used by the shared adapters. DQN inference is greedy and fixed VSL is constant. Legacy training agents do use Python `random.random()` for epsilon exploration; that training behavior is outside shared evaluation. |
| Other global Python/NumPy/Torch RNG in shared path | Shared evaluation | The shared evaluation modules do not seed Python’s global RNG, NumPy’s global RNG, or PyTorch globally. The suite ramp-flow provider uses its injected local NumPy `Generator`, avoiding dependence on NumPy’s global RNG when the suite path is used. |

The targeted source search found seed-specific training/evaluation scripts for the modern families at seed 21, 42 and 123. Their purpose is to seed training or legacy script execution. Those values must not be copied into the final suite’s SUMO seed field or solver seed field.

## 2. Shared-suite fairness and determinism

### SUMO demand randomness

All strategies in a valid suite receive the common `simulation_config` and one `sumo_seed`; manifest preflight records that seed and requires common configuration. The session factory receives that same seed. Each hourly session is a new SUMO process and receives the same seed through its `--seed` argument. Thus the configured design gives every controller the same seed at the start of each hourly session, rather than continuing one SUMO random stream across all 24 hours.

That is a consistent and reproducible policy when inputs, SUMO version, session boundaries, and options match. It does **not** guarantee identical vehicle-by-vehicle trajectories across strategies. As controller actions alter traffic, later insertion, lane, route, or other stochastic events may consume random draws differently. Equal initial seeds are a paired starting condition, not proof of identical realized demand paths.

### Ramp-flow solver randomness

`GenevaRampFlowProvider` accepts a `random_source`; without injection it defaults to the process-global `np.random` module. The suite path explicitly constructs one distinct `Generator` per strategy from the same `ramp_flow_solver_seed`. Therefore each strategy receives an independent RNG object with the same initial draw stream. This is a common-random-number design for the randomized ramp-flow search and avoids one strategy advancing another strategy’s RNG state.

The paired draw stream remains aligned only while corresponding strategy executions make the same ordered number of solver calls. A failed/early run stops the suite and cannot be compared as complete. Solver outputs can still differ because the observed traffic inputs and resulting optimization problem differ by strategy; identical random draws do not imply identical flow values.

### DQN and fixed-controller behavior

`dqn_evaluation_controllers.py` sets `epsilon=0` as informational state and computes a deterministic argmax over policy scores (`select_action`). The adapter uses inference/no-gradient context for Torch modules and contains no random action selection. No evaluation seed is needed for this selection rule. Fixed-VSL controllers likewise select no random action. This supports controller-level action determinism for fixed observations and weights.

Deterministic argmax does not guarantee whole-run reproducibility by itself. SUMO randomness, solver inputs, exact checkpoint bytes, software/library versions, floating-point implementation, and the current route/calibrator issue remain relevant. The DQN seed-123 tensor checks in F21 prove compatibility only for those three files; they do not settle checkpoint selection or evaluation protocol.

### Sequential execution

The suite executes strategies in canonical order and stops on failure. SUMO processes are separately created for each hourly session, so one strategy’s SUMO process RNG state is not carried into the next strategy. Ramp-flow RNG objects are separately instantiated per strategy with the same seed. The shared DQN policy is greedy. These properties reduce cross-strategy RNG coupling.

Sequential execution still does not establish statistical independence or equality of realized traffic trajectories. A failed strategy prevents later strategies from starting; operating-system load or numerical-library differences may affect runtime characteristics. A completed eight-controller suite under one seed is a paired descriptive comparison, not a multi-replication statistical study.

## 3. Seed capture and reporting

| Location | What is captured | Gap |
|---|---|---|
| Suite manifest | Explicit `sumo_seed`, explicit `ramp_flow_solver_seed`, full `simulation_config` snapshot, schedule and shared input provenance (`evaluation_suite_manifest.py`) | The current draft has SUMO `28815`, but solver seed is null. There are no dedicated Python or Torch evaluation seed fields. |
| SUMO session command | `--seed` passed on each session command (`sumo_session_backend.py`) | No distinct per-hour seed schedule; same seed restarts each hour by design. The exact command is not a field in `strategy_summary.json`. |
| Per-strategy summary | Dataset/strategy, completeness, steps, duration, metrics, actions and reward contract (`evaluation_event_sinks.py`) | Summary does not independently record SUMO, solver, Python, or Torch seeds. Consumers rely on the suite manifest for seed provenance. |
| Final Markdown report | Reports the manifest’s SUMO seed and ramp-flow solver seed (`evaluation_suite_report.py`) | It does not separately label the legacy `dqn_random_seed`; no operational report exists yet. |
| Legacy training/evaluation logs | Some scripts/logs record a seed through source constants and/or surrounding filenames | Seed names can be misleading, and logs generally lack exact checkpoint digest and complete execution provenance (F20–F28). They are not substitutes for a future suite manifest. |

For an auditable final run, the suite manifest must be retained with each strategy output and should be treated as the authoritative seed/configuration record. Per-strategy logs should remain linked to the same `suite_id`, strategy ID, run ID, and input hashes. If the protocol needs Python/Torch randomness for a future controller, the seed and deterministic settings should be added explicitly before execution; they should not be inferred from `dqn_random_seed`.

## 4. Recommended policy for owner approval

1. **Choose and document an evaluation SUMO seed policy.** For a paired comparison, use the same approved SUMO seed for all eight strategies and the same documented hourly-reset behavior. `28815` is the current configured candidate, not an automatically approved choice.
2. **Choose a separate integer ramp-flow solver seed.** Use a private `np.random.default_rng` per strategy, initialized from the same approved solver seed, as the suite already implements. Record it in the manifest and final report. Do not conflate it with SUMO seed `28815`, DQN training seeds, or legacy `dqn_random_seed=42`.
3. **Keep shared DQN inference greedy.** Verify each approved checkpoint hash before loading; preserve epsilon zero and deterministic argmax. No global Python/NumPy/Torch reseeding is necessary for the current shared controller selection rule. If policy inference later becomes stochastic, give it a separately specified controller RNG and record its seed.
4. **For stronger performance claims, use paired replications.** Predeclare a set of evaluation SUMO seeds and run every controller once on every same seed. Keep solver-seed policy paired as well. Report per-seed outcomes and uncertainty across replications; do not infer statistical significance from one run. The existing aggregator/report currently validates one complete eight-controller suite and does not provide across-replication inference.
5. **Record exact execution context.** Bind the approved seed(s), SUMO version, input/configuration/checkpoint hashes, schedule, and reset policy to the manifest and results. Confirm session command seed and cleanup in runtime evidence.

This policy preserves existing model architecture, actions, timing, and formulas. It does not authorize changing the configured seed or running the evaluation.

## 5. Owner decisions and blockers

| Decision | Current state | Needed before final evaluation |
|---|---|---|
| Is SUMO seed 28815 the approved primary comparison seed? | Configured only; not approved by this audit | Owner approval. If choosing another value, update only the future suite plan/configuration under the project’s change process, then revalidate payload/config hashes. |
| What is the ramp-flow solver seed? | `null` in F17/F18 draft; preflight cannot pass | Select and record a separate integer seed and policy. |
| Are multiple SUMO seeds required for final scientific claims? | Not specified; current suite is one seed/controller | Owner/research protocol decision. For statistical claims, predeclare paired replications and aggregation across runs. |
| What are the DQN checkpoint files? | Registry paths/hashes remain null; Original is unresolved (F28) | Owner approval of exact file/hash for all four families and authorized compatibility verification. |
| Which demand is valid? | Original S_NE1 route has a preserved shared-engine failure; engineering candidate is not research-approved and also failed in shared execution | Research-owner route decision plus a separately authorized successful shared-session route validation. |

The route and checkpoint blockers remain prior to seed finalization for execution. A seed policy cannot make an invalid or unapproved demand suitable for evaluation.

## Evidence inspected

Key source locations include:

- `simulation_config.json:3,16` — SUMO `random_seed` 28815 and legacy `dqn_random_seed` 42.
- `run_dqn_prepared_evaluation.py:144–147,169` — global Python/NumPy/PyTorch seeding and the separate SUMO command seed.
- Seed-specific DQN training scripts, for example `DT_GM_DQN_improved_training_seed21.py:30–33` — Python, NumPy, and Torch all receive the training `SEED`.
- `DT_GM_DQN_evaluation_batch_seed21.py:30–33,67,100` — despite the filename, script constant is seed 42; it passes SUMO seed 28815 and sets epsilon to zero. `DT_GM_DQN_evaluation_batch_seed123.py` has the same seed-42 pattern.
- `dqn_evaluation_controllers.py:242–295,600` — greedy argmax inference and policy evaluation mode.
- `geneva_ramp_flow_provider.py:160,226,279–290` — global NumPy fallback, random search draws, and objective generation.
- `shared_evaluation_suite.py:161–164` — one distinct NumPy `Generator` per strategy from the suite solver seed.
- `sumo_session_backend.py:461–481` — SUMO command is built with `--seed` from the session factory value.
- `evaluation_suite_manifest.py:418–419,462–463,743–745` — solver-seed validation and both seed fields; `evaluation_suite_report.py:216` — report rendering.
- `evaluation_event_sinks.py:436–463` — strategy summary fields; no seed field is serialized there.

- `simulation_config.json` (`random_seed`, `dqn_random_seed`, timing and VSL settings)
- `evaluation_suite_manifest.py` (plan validation, manifest seed capture, preflight, full-day schedule)
- `shared_evaluation_suite.py` (per-strategy `default_rng` creation, policy-verification and execution gates)
- `geneva_ramp_flow_provider.py` (random-source injection and randomized search calls)
- `shared_evaluation_assembler.py` and `sumo_session_backend.py` (seed propagation into session and SUMO command)
- `dqn_evaluation_controllers.py` and `dqn_prepared_evaluation_support.py` (greedy inference and policy evaluation mode)
- `evaluation_event_sinks.py` and `evaluation_suite_report.py` (summary and report seed fields)
- Seed-specific training/evaluation source files for seed 21, 42, and 123, plus `run_dqn_prepared_evaluation.py`
- `F17_F18_eight_controller_manifest_draft.json`, `F17_F18_final_evaluation_readiness_report.md`, `F28_consolidated_dqn_selection_and_readiness_report.md`, `F29_demand_route_resolution_and_approval_report.md`, and `F31_final_evaluation_preparation_checklist.md`

No files were changed except this report. No checkpoint was loaded. No SUMO, TraCI, training, evaluation, duarouter, project script, test, or pipeline was executed.
