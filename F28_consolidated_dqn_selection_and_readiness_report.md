# F28 — Consolidated DQN Selection and Readiness Report

## Executive summary

The three registered modern DQN families have owner-review candidates, but no family has a fully verified performance result: historical evaluation logs lack checkpoint hashes and successful process/session completion evidence. Tensor compatibility is verified only for each family’s seed-123 final model. Original DQN remains pending because seed-21 and seed-123 result records have no identifiable Original checkpoint, and seed 42 has multiple distinct candidate files whose evaluations cannot be matched reliably.

Leading owner-review candidates under the family-specific comparisons are:

- Improved DQN: seed 123, based on the strongest logged mean speed and lowest mean vehicle count, plus F21 tensor compatibility.
- Stability-aware DQN: seed 42 only under a speed-first criterion; seed 123 has lower mean vehicle count, higher within-family logged reward, and F21 tensor compatibility.
- Adaptive-congestion DQN: seed 42, leading the available mean speed, vehicle count, and within-family reward summaries, though its margin over seed 21 is small.
- Original DQN: **pending**; no checkpoint selection is defensible.

These are recommendations for owner review, not verified comparative evaluation outcomes or registry assignments. The shared eight-controller evaluation is **not ready**: the Original checkpoint selection is unresolved, some leading candidates lack tensor verification, evaluation provenance is incomplete, and the demand-route blocker remains unresolved.

## Consolidated decision table

The means below are descriptive summaries from existing logs. Reward values appear only within their own family; they must not be compared across families. Original’s “CommonReward” rows have unknown checkpoint and reward-version linkage, so they are shown only as recorded context.

| DQN family | Leading seed/version for review | Exact checkpoint path | SHA-256 | Mean speed (km/h) | Mean vehicles | Mean reward (same-family context only) | Tensor compatibility | Evaluation completion evidence | Checkpoint-to-evaluation linkage | Recommendation / confidence |
|---|---|---|---|---:|---:|---:|---|---|---|---|
| Original DQN | **Pending**; seed 21 is only the leading result label | **Unidentified** | — | Seed 21 result: 99.3557 | 7.1063 | 0.3683 (`CommonReward`; version unknown) | No Original candidate verified | 1,392 rows/24 session labels in aggregate CSV; no process exit, final time, or completion ledger | No exact checkpoint for seed 21; seed-42 aggregate does not identify which v2/v3/legacy checkpoint | **No selection**; low confidence. Do not infer a seed-21 model from the result row. |
| Improved DQN | Seed 123 | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_model_seed123.pth` | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | 94.4514 | 7.3968 | 0.4120 | **Compatible** (F21 final model) | 1,392 rows/24 groups; expected pattern, but no exit/final-time proof | Evaluation source names seed-123 model; log has no hash, so exact bytes are not proven | **Recommend for owner review**; moderate static compatibility, low-to-moderate performance evidence |
| Stability-aware DQN | Seed 42, conditional on speed-first priority | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed42.pth` | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | 91.5769 | 8.1569 | 0.7869 | **Not verified** | 1,392 rows/24 groups; expected pattern, but no exit/final-time proof | Evaluation source names seed-42 model; log has no hash | **Conditional owner-review candidate**; low-to-moderate. Seed 123 leads count/reward and is F21-compatible. |
| Adaptive-congestion DQN | Seed 42 | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_model_seed42.pth` | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | 91.2251 | 8.1580 | 0.7934 | **Not verified** | 1,392 rows/24 groups; expected pattern, but no exit/final-time proof | Evaluation source names seed-42 model; log has no hash | **Recommend for owner review**; low-to-moderate due small lead and missing run binding/tensor check |

### Other Original result labels

`original_dqn_seed_summary.csv`, `original_dqn_seed_actions.csv`, and `original_dqn_matched_seeds.csv` also report seed 42 (90.6009 km/h, 8.1625 vehicles, `CommonReward` 0.4620) and seed 123 (84.4199 km/h, 8.3685 vehicles, `CommonReward` 0.4435), each with 1,392 records and 24 session labels. Seed 21 has the best recorded speed/count in that table. The action counts reconcile with the owner-provided distribution, but the artifacts do not identify checkpoint path/hash or reward version. F24 therefore correctly leaves Original pending.

## Per-family trade-offs and evidence completeness

### Original DQN

F24 found no Original seed-21 or seed-123 checkpoint, training source, or training log. The three seed result sets exist but are not bound to model files. Seed 42 has several different files: prepared-run reward-v2 at `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` (SHA-256 `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690`), a different root reward-v2 file `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v2_model.pth` (`d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b`), fresh reward-v3 seed-42 `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v3_model_fresh_seed42.pth` (`91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4`), and older seed-42/legacy variants. Version-specific seed-42 evaluation scripts name their respective files, but neither evaluation matches the 1,392-row three-seed table’s action distribution. The reward-v2 standalone log is partial and the reward-v3 standalone log has no checkpoint hash/exit evidence. Do not combine these as one comparable seed-42 evaluation. **No Original checkpoint is selected.**

### Improved DQN

Seed 123 leads in mean speed and has the lowest mean vehicle count. Its same-family mean logged reward (0.4120) is lower than seed 21’s 0.4606 and seed 42’s 0.4573, so the recommendation prioritizes traffic speed/count, not reward. All three evaluation CSVs have 1,392 rows/24 groups. Training has 1,392/24 groups for seeds 21 and 123; seed 42’s main training log has 2,784/48 groups (two concatenated runs), and the separate clean 1,392-row log is not provenance-linked. Seed 123 is the only final model tensor-verified.

### Stability-aware DQN

Seed 42 is fastest (91.5769) under the F26 speed-first rule. Seed 123 has fewer mean vehicles (8.1183 versus 8.1569), higher within-family logged reward (0.7914 versus 0.7869), and verified tensor compatibility; its speed is 91.3351. These are a tradeoff, not a dominating performance result. All seeds have 1,392/24 training rows/groups and 1,392/24 evaluation rows/groups; no normal process exit or evaluation hash is preserved. Only seed 123’s final model passed tensor verification.

### Adaptive-congestion DQN

Seed 42 leads the logged speed (91.2251), count (8.1580), and same-family reward (0.7934), narrowly ahead of seed 21’s speed 91.2022, count 8.1868, reward 0.7927. Seed 123 is lower on those means (90.5773, 8.2752, 0.7913), though it is the only tensor-verified final model. All seeds have 1,392/24 training and evaluation records/groups, but their evaluation logs lack exact checkpoint hashes and completion evidence. Seed 42’s metrics are descriptive and the margin over seed 21 is small.

Across all modern families, evaluation scripts name seed-specific checkpoint basenames, but the CSV outputs do not record the checkpoint digest. Twenty-four time-reset groups and expected row counts are consistent with a full-day shape, not proof of 24 successful sessions. No historical logs provide robust exit/final-time/cleanup evidence. Reward is never ranked across families.

## Checkpoint and evaluation readiness

| Readiness question | Finding |
|---|---|
| Can all four final checkpoint candidates be identified? | **No.** Improved, Stability-aware, and Adaptive have identifiable seed-specific files. Original seed 21/123 have none; Original seed 42 has multiple versions and no conclusive match to the three-seed results. |
| Can the checkpoint registry safely be updated now? | **No, not as a complete four-family selection.** Original is unresolved; Stability-aware 42 and Adaptive 42 have not passed tensor verification; owner approval of exact paths/seeds is still required. Even seed-123 compatible files establish tensor compatibility, not that historical metrics came from those exact bytes. |
| Is the demand-route blocker resolved? | **No.** F16 classifies original-demand shared-engine route behavior as blocked/unproven and the F14 candidate as engineering-only after shared execution failure. No research-approved replacement is established. |
| Is the shared eight-controller evaluation ready? | **No.** Both checkpoint selection and demand-route approval/runtime readiness remain blockers. Existing suite code and output validation do not overcome them. |

The stability/adaptive candidate recommendations in F26/F27 are conditional, and F28 does not promote them to final selections. The common demand requirement means the route blocker affects every strategy, not only DQN runs.

## Recommended next project task

**Resolve and document the research-approved Scenario-II demand and route first.** The project owner/supervisor should establish the intended S_NE1 corridor from authoritative research/source evidence or approve a separately labeled scenario, then authorize a narrowly scoped runtime validation through the shared session path. Do not edit the research flow or start the eight-controller suite until this decision is recorded and runtime behavior is validated.

In parallel or immediately after that decision, the owner should choose exact DQN paths/seeds. Original needs a source/provenance record for the seed-21/123 results or an explicit choice among the seed-42 versions. Any selected, unverified model then needs safe tensor-compatibility verification. The registry should only be updated after those explicit approvals and checks.

## Evidence reviewed and restrictions observed

Reviewed `F23_final_dqn_seed_and_checkpoint_selection_report.md`, `F24_original_dqn_all_seed_comparison.md`, `F25_improved_dqn_all_seed_comparison.md`, `F26_stability_aware_all_seed_comparison.md`, `F27_adaptive_congestion_all_seed_comparison.md`, and the route/readiness evidence in `F16_consolidated_readiness_and_route_analysis.md`. Exact file hashes and metrics are retained as reported there; this consolidation did not load checkpoint contents or rerun project logic.

No checkpoint was loaded or deserialized. No training, evaluation, SUMO, TraCI, pipeline, or tests were run. No existing report, checkpoint, log, registry, configuration, or other project artifact was modified; this report is the only new file.
