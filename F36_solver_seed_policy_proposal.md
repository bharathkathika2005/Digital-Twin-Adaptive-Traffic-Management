# F36 — Solver-Seed Policy Proposal

## Summary

The shared suite has a configured SUMO seed (`28815`) and an implemented paired ramp-flow solver RNG mechanism, but the F17/F18 draft leaves `ramp_flow_solver_seed` null and explicitly blocked. The project has not approved the final evaluation seed protocol. This proposal recommends a reproducible paired policy, while leaving the actual seed values for supervisor/research-owner approval.

## Randomness inventory and current handling

| Source | Current initialization / use | Scope and sharing | Finding |
|---|---|---|---|
| SUMO simulation RNG | `simulation_config.json` sets `random_seed: 28815`; `shared_evaluation_assembler.py` passes it to the `SumoSessionFactory`; `sumo_session_backend.py` adds `--seed <value>` to each SUMO command. | Common `simulation_config` is supplied to every strategy. Each of the 24 hourly sessions starts a new SUMO process using that same seed; hourly SUMO RNG streams therefore restart from the common initial seed. | Configured, not yet approved as the final evaluation seed policy. Same initial seed is a paired starting condition, not a guarantee of identical trajectories. |
| Ramp-flow solver RNG | `EvaluationSuitePlan.ramp_flow_solver_seed` is required to be an integer by manifest validation. `shared_evaluation_suite.py` makes a new `np.random.default_rng(plan.ramp_flow_solver_seed)` for each strategy and injects it through `simplex_random_source`; `GenevaRampFlowProvider` uses the injected source. | Independent `Generator` object per strategy, each initialized with the same seed. Within each strategy that generator advances as the ramp-flow solver makes draws; the same strategy generator is injected into its provider. | Mechanism supports paired, isolated solver random streams. The draft seed is null, so no executable reproducible solver policy is currently configured. The provider used outside this suite defaults to global `np.random`. |
| Python global `random` | Shared evaluation modules do not seed the global Python RNG. The legacy `run_dqn_prepared_evaluation.py` seeds Python `random` from `dqn_random_seed`; family training/evaluation scripts also set seeds. | No shared-path controller randomness was found that consumes Python's global RNG. Legacy script behavior is separate from suite execution. | No shared-suite Python evaluation seed is currently needed for the inspected deterministic controller path. Do not treat legacy `dqn_random_seed: 42` as the suite seed. |
| NumPy global RNG | Shared evaluation modules do not globally seed it. The suite injects local `Generator` instances into ramp-flow providers. The provider's default when used without injection is the global `np.random` module. | Suite solver draws are isolated from global NumPy RNG state when the suite injection path is used. | The solver seed must be recorded explicitly. Avoid use of the provider's global fallback in the final suite path. |
| PyTorch RNG | Shared evaluation modules do not globally seed PyTorch. The legacy prepared runner and training/evaluation scripts seed it for their own contexts. | Shared DQN adapter inference uses greedy `argmax`, sets evaluation mode/epsilon zero, and does not sample an action. Fixed-VSL controllers are constant. | No Torch seed is required by current shared inference for action selection. Exact checkpoint identity and software/runtime versions still matter. |
| DQN exploration RNG | Training agents use epsilon exploration; shared DQN evaluation adapters use deterministic `argmax` and do not explore. | Training randomness does not carry into evaluation after loading fixed weights. | Training seed identifies training initialization, not evaluation/SUMO randomness. |
| Other local RNGs | Source review in F32 found no additional controller-local RNG in the shared adapters. | No additional stochastic controller path identified. | Revisit if a future controller introduces randomized inference, stochastic preprocessing, or sampling. |

### Seed values that must remain distinct

- `random_seed=28815` is the current SUMO configuration value, not a final approval.
- `dqn_random_seed=42` is a legacy prepared-run setting; it is not the suite ramp-flow solver seed and does not seed current shared greedy actions.
- Training seeds `21`, `42`, and `123` identify model-training runs. They are not evaluation seeds.
- `ramp_flow_solver_seed` is a separate suite-plan field and is currently unset in the draft.

The draft file `F17_F18_eight_controller_manifest_draft.json` sets `draft_only: true`, `operational_manifest: false`, and `suite_status: blocked`. It records SUMO seed 28815, `ramp_flow_solver_seed: null`, and an unresolved demand selection. It must not be treated as an executable manifest. I could not locate a standalone F6 design report in the project root; the suite design findings relevant here are available through F31/F32 and the current manifest/source.

## Recommended policy

### 1. Paired primary comparison

For the primary eight-controller comparison, use **one supervisor-approved SUMO seed shared by all eight strategies**. Keep the same seed on each fresh hourly SUMO session, matching the current backend's behavior, and record this reset policy in the operational manifest. `28815` is a reasonable candidate because it is already configured and used in prior work, but this report does not select or approve it.

Use **one separate supervisor-approved ramp-flow solver seed**. For each strategy, create a distinct `numpy.random.Generator` initialized from that common solver seed, as `shared_evaluation_suite.py` already does. This makes each controller's solver stream independent in memory while pairing its initial random-number sequence with the others. Record both the integer and policy in the manifest. Do not reuse SUMO seed, training seed, or legacy `dqn_random_seed` by implication.

Keep DQN action selection greedy and fixed VSL actions unchanged. Do not add global Python, NumPy, or PyTorch reseeding unless a newly introduced shared evaluation component actually uses those random sources; if it does, document a separate seed field and isolated generator for it before execution.

### 2. Stronger claims require paired replications

One common seed across eight strategies provides a paired, reproducible comparison for that configured condition; it does not estimate variability across demand realizations. If the research claim requires robustness or statistical inference, the owner should predeclare a set of SUMO seeds and run every strategy once under every same seed. Pair ramp-flow solver seeds by replication using the same policy. Report each replication and uncertainty across replications. The current suite/aggregator is designed for one complete eight-strategy suite and does not itself establish multi-seed inference.

## Random seed, random sequence, and trajectory

- **Same initial random seed:** two independent generators start from the same initialization. This is what the proposed policy supplies to each strategy for SUMO and solver RNGs.
- **Same random-number sequence:** generators initialized identically produce the same sequence only while their draw algorithms and draw counts/order remain aligned. For ramp-flow solvers, different observed traffic inputs can change solver call patterns or the interpretation of draws; failures and early exits can also desynchronize comparisons.
- **Same simulation trajectory:** this is a much stronger claim. Different VSL decisions change traffic states and can change when stochastic insertion, lane-change, route, or other events consume random draws. Therefore the same initial SUMO seed does not guarantee identical realized traffic, vehicle paths, or event histories across controllers.

The comparison should be described as using **common initial seeds and paired solver randomness**, not identical traffic trajectories.

## Manifest and evidence requirements

Before an operational manifest can pass preflight, it should explicitly contain and validate:

1. Approved SUMO seed and `hourly_seed_policy` (same seed per new hourly process).
2. Approved `ramp_flow_solver_seed` and policy identifier (independent per-strategy generators, same initial seed).
3. Checkpoint path/hash for each approved DQN, while keeping checkpoint/training identity separate from evaluation randomness.
4. SUMO version, common input/configuration hashes, and schedule so the seed is interpretable with the actual environment.
5. A statement that Python/NumPy/PyTorch global seeds are not used by the current shared deterministic controller path; if future code uses any, record its seed separately.

Current manifest code validates and records `sumo_seed` and `ramp_flow_solver_seed`; the draft does not resolve the latter. F32 found no dedicated Python/Torch evaluation seed fields, which is consistent with current deterministic shared inference, but the final manifest/report should avoid suggesting those RNGs were seeded. Per-strategy `strategy_summary.json` does not independently record all seed settings, so the retained suite manifest must remain the authoritative seed record.

## Decisions requiring supervisor/research-owner approval

1. Is SUMO seed **28815** approved for the primary paired comparison, or should another common seed be specified?
2. What separate integer `ramp_flow_solver_seed` should be used? The draft currently has no value.
3. Is one paired seed sufficient for the intended claim, or must the protocol predeclare multiple paired SUMO/solver seed replications?
4. Confirm the same-seed-per-hour reset policy is acceptable for the research protocol.
5. Confirm that the suite should retain greedy DQN inference without a separate controller RNG (the current implementation behavior).

These seed decisions do not remove the separate demand-route and checkpoint-selection blockers documented in F31/F33. No operational suite should be started until those are resolved and the new manifest passes preflight.

## Evidence inspected

- `F32_solver_seed_and_reproducibility_audit.md`
- `F31_final_evaluation_preparation_checklist.md`
- `F17_F18_eight_controller_manifest_draft.json`
- `simulation_config.json`, `evaluation_suite_manifest.py`, `shared_evaluation_suite.py`, `shared_evaluation_assembler.py`, `sumo_session_backend.py`, `geneva_ramp_flow_provider.py`, and `dqn_evaluation_controllers.py`
- The available F6 design references summarized by the later suite audit; no standalone F6 report was found at the project root.

## Recommended policy

Adopt a common, owner-approved SUMO seed for all eight controllers, reset it identically at each hourly SUMO process boundary, and use a separate owner-approved solver seed to initialize a fresh independent `default_rng` per strategy. Keep current DQN inference greedy and fixed actions deterministic. Record these choices and their scope explicitly in the operational manifest, and describe the results as paired by initial seeds rather than as identical trajectories. For robustness claims, predeclare paired replications across multiple SUMO seeds.

**No seed value is selected here. Supervisor approval is required for the SUMO seed, solver seed, hourly reset policy, and number of replications.** No files other than this proposal were modified; no tests, scripts, model loading, simulation, SUMO, TraCI, training, evaluation, or pipeline were run.
