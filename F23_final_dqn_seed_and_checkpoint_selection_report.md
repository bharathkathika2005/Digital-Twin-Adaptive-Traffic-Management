# F23 — Final DQN Seed and Checkpoint Selection Report

**Scope:** Read-only comparison of the candidates and evidence inventoried in F22, with Original reward-source cross-checking. This report recommends owner-review candidates; it does not modify or assign the checkpoint registry. No checkpoint was loaded or deserialized.

## Executive summary

Using the historical evaluation means as **provisional descriptive evidence only**, this report recommends Improved seed 123, Stability-aware seed 42, and Adaptive-congestion seed 42 for owner review. The rule is stated explicitly below; these are not claims of statistically significant superiority or verified final-run performance. Original DQN remains **PENDING** because reward-v2 and fresh reward-v3 do not have equally complete, exact-file/hash-bound evaluation evidence.

The three seed-123 modern-family model files passed strict tensor compatibility in F21. F21 did not verify any seed-21 or seed-42 modern-family file and did not load Original DQN. Historical evaluation CSVs do not contain checkpoint hashes or reliable process-exit/completion records, so their file-to-evaluation association is source/log-name based rather than cryptographically established. Therefore, **the four candidates are not ready for registry approval as a set**.

## Selection method and limits

For within-family candidate ranking, use average vehicle speed as the primary observed traffic metric, with average vehicle count as a secondary metric. Logged rewards are excluded from cross-family comparison; within one family they are shown as diagnostics only because they share that family’s documented reward design. A candidate is not declared a proven winner from these legacy summaries. Where speed and count trade off, the rule gives speed priority, and the report calls out the tradeoff.

Each listed evaluation file has 1,392 rows across 24 hour-local time-reset groups for the modern families. This resembles 24 hours × 58 records, but does not prove successful completion of 24 sessions: there is no run-bound manifest, exact checkpoint hash, final-time/process-exit record, or complete input hash set. Treat all such metrics as historical log summaries, not validated benchmark results. Training records/rewards are not evaluation performance.

Training-seed labels identify model training runs. The reviewed evaluation scripts use SUMO seed 28815; a model seed of 21, 42, or 123 is not the SUMO seed.

## Improved DQN

| Training seed | Final-model checkpoint and SHA-256 | Training evidence | Existing evaluation evidence (1,392 rows / 24 groups each) | F21 tensor check |
|---:|---|---|---|---|
| 21 | `dqn_vsl_improved_model_seed21.pth` — `90c9a438e465ed32fb439fc30e7d5785c8737f065a0ea9c772ca4ccd617b05b5` | 1,392 records / 24 blocks; mean/final logged training reward 0.3814 / 0.7525; epsilon 0.2562; buffer 1,392. Source-bound seed/model name; no exit trace. | `dqn_evaluation_improved_seed21_log.csv`: speed 91.2022 km/h; mean vehicles 8.1868; within-family reward 0.4606; actions 60/80/100/120 = 0/0/1,392/0. Script names matching seed model; no hash or exit record. | Not verified |
| 42 | `dqn_vsl_improved_model_seed42.pth` — `b856958d73c6e4f94a7489ff6404ea8d5fe76027aad94356652a2224cc55fe24` | Main log has 2,784 records / 48 blocks (two concatenated runs); mean/final 0.3818 / 0.7225; epsilon 0.2562; buffer 1,392. Clean 1,392-row CSV exists, but its provenance is not established. | `dqn_evaluation_improved_seed42_log.csv`: speed 91.5769; vehicles 8.1569; reward 0.4573; actions 0/0/1,353/39. Script names matching seed model; no hash or exit record. | Not verified |
| 123 | `dqn_vsl_improved_model_seed123.pth` — `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | 1,392 records / 24 blocks; mean/final 0.3762 / 0.7342; epsilon 0.2562; buffer 1,392. Matching source and model output; no exit trace. | `dqn_evaluation_improved_seed123_log.csv`: speed 94.4514; vehicles 7.3968; reward 0.4120; actions 0/302/500/590. Script names matching seed model; no hash or exit record. | **Verified compatible in F21** |

**Recommendation — seed 123, provisional.** It leads the available logs in mean speed and has the lowest mean vehicle count of the three. Its logged reward is lower, but that reward is not used to rank this family because the observed traffic metrics are the stated selection basis. It is also the only candidate in this family with F21 tensor compatibility. The evaluation log is still not hash-bound to the candidate bytes and does not prove clean completion, so this does not establish a validated performance win.

## Stability-aware DQN

| Training seed | Final-model checkpoint and SHA-256 | Training evidence | Existing evaluation evidence (1,392 rows / 24 groups each) | F21 tensor check |
|---:|---|---|---|---|
| 21 | `dqn_vsl_stability_aware_model_seed21.pth` — `1e89df08ed24b5f65e199fb22852ba1241f9cb2f18249cd0ea8ee2847a60cdf8` | 1,392 / 24; mean/final training reward 0.7090 / 0.9052; epsilon 0.2562; buffer 1,392. | `dqn_evaluation_stability_aware_seed21_log.csv`: speed 90.8278; vehicles 8.1885; reward 0.7889; actions 0/39/1,353/0. No exact hash or exit record. | Not verified |
| 42 | `dqn_vsl_stability_aware_model_seed42.pth` — `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | 1,392 / 24; mean/final 0.7094 / 0.8300; epsilon 0.2562; buffer 1,392. | `dqn_evaluation_stability_aware_seed42_log.csv`: speed 91.5769; vehicles 8.1569; reward 0.7869; actions 0/0/1,353/39. No exact hash or exit record. | Not verified |
| 123 | `dqn_vsl_stability_aware_model_seed123.pth` — `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | 1,392 / 24; mean/final 0.7146 / 0.9028; epsilon 0.2562; buffer 1,392. | `dqn_evaluation_stability_aware_seed123_log.csv`: speed 91.3351; vehicles 8.1183; reward 0.7914; actions 0/0/1,392/0. No exact hash or exit record. | **Verified compatible in F21** |

**Recommendation — seed 42, conditional on the stated speed-first rule.** It has the highest mean speed (91.5769 km/h). Seed 123 has fewer mean vehicles (8.1183 versus 8.1569) and the highest within-family logged reward (0.7914 versus 0.7869); those results make the choice a tradeoff rather than a dominant result. If the project owner prioritizes vehicle count or that family’s reward instead, seed 123 would be a reasonable alternative and is already F21-compatible. Seed 42 has no tensor verification. No objective weighting was supplied, so owner confirmation of the speed-first rule is required before selection.

## Adaptive-congestion DQN

| Training seed | Final-model checkpoint and SHA-256 | Training evidence | Existing evaluation evidence (1,392 rows / 24 groups each) | F21 tensor check |
|---:|---|---|---|---|
| 21 | `dqn_vsl_adaptive_congestion_model_seed21.pth` — `5076ecd779547e3f04d5fb2e4692d78a030ad0b724b2c41fb0b0272823ee9894` | 1,392 / 24; mean/final training reward 0.7016 / 0.9183; epsilon 0.2562; buffer 1,392. | `dqn_evaluation_adaptive_congestion_seed21_log.csv`: speed 91.2022; vehicles 8.1868; reward 0.7927; actions 0/0/1,392/0. No exact hash or exit record. | Not verified |
| 42 | `dqn_vsl_adaptive_congestion_model_seed42.pth` — `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | 1,392 / 24; mean/final 0.7075 / 0.8423; epsilon 0.2562; buffer 1,392. | `dqn_evaluation_adaptive_congestion_seed42_log.csv`: speed 91.2251; vehicles 8.1580; reward 0.7934; actions 0/0/1,392/0. No exact hash or exit record. | Not verified |
| 123 | `dqn_vsl_adaptive_congestion_model_seed123.pth` — `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | 1,392 / 24; mean/final 0.7082 / 0.9137; epsilon 0.2562; buffer 1,392. | `dqn_evaluation_adaptive_congestion_seed123_log.csv`: speed 90.5773; vehicles 8.2752; reward 0.7913; actions 0/73/1,319/0. No exact hash or exit record. | **Verified compatible in F21** |

**Recommendation — seed 42, provisional.** Among these summaries, seed 42 has the highest mean speed and lowest mean vehicle count (both narrowly ahead of seed 21), and its within-family logged reward is also the highest. Thus it leads on all three displayed descriptive values, although reward is only a same-family diagnostic. Its tensor compatibility is unverified, and the evaluation log does not bind to a hash or prove completion. Seed 123’s F21 tensor pass is a safety/compatibility advantage but not a performance advantage in these logs.

## Original DQN: reward-v2 versus fresh reward-v3

| Version candidate | Checkpoint path and SHA-256 | Training evidence | Evaluation evidence | Linkage and compatibility |
|---|---|---|---|---|
| Prepared-run reward-v2, seed 42 | `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_vsl_reward_v2_model.pth` — `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Associated prepared-run log: 1,416 decisions / 24×59 blocks; mean/final logged training reward 0.4137 / 0.6595; epsilon 0.05; buffer 1,416; actions 72/190/842/312. The source `DT_GM_workday_dynamic_flow.py` sets training seed 42 and saves the reward-v2 basename. No run-exit record. | **No evaluation log is tied to this exact prepared-run path/hash.** | Source/log context supports candidate identity and seed, but F21 tensor verification was not authorized/performed for Original. Not verified. |
| Fresh reward-v3, seed 42 | `dqn_vsl_reward_v3_model_fresh_seed42.pth` — `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | `dqn_training_log_fresh_seed42.csv`: 1,392 / 24×58 blocks; mean/final 0.4034 / 0.7482; epsilon 0.0499; buffer 1,392; actions 75/212/735/370. Its training source sets seed 42 and saves this basename; no exit record. | `dqn_evaluation_fresh_seed42_log.csv`: 1,416 rows / 24 reset groups; mean speed 91.3992 km/h; mean vehicles 8.1123; within-log reward 0.4605; VSL 100 for all 1,416. The evaluation source names this fresh reward-v3 basename. | Source/log naming supports a likely file association, but the CSV contains no checkpoint hash or process-exit record. The apparent 24 groups do not prove full successful completion. F21 did not verify this Original checkpoint. |

**Reward-source check:** the F22 cross-check found the same visible reward equation in `DT_GM_workday_dynamic_flow.py` and `DT_GM_workday_dynamic_flow_before_formal_training.py`: `1 - abs(speed-target)/target - 0.7*min(vehicles/10,1)`, with a 90 km/h target. Thus the reviewed training sources do not establish a difference in that equation despite the v2/v3 names. That equality alone does not prove identical full training contracts, data, initialization, or checkpoint provenance.

The project-root `dqn_vsl_reward_v2_model.pth` is a separate file with SHA-256 `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b`, not the prepared-run reward-v2 candidate. The reward-v2 evaluation script names that root file, and its 1,418-row log is partial (one hour-local group has 38 records; final local time 2,280.25 seconds). Its mean speed 91.2339, mean vehicles 8.3592 and reward 0.4575 cannot be attributed to the prepared-run v2 checkpoint. It is not a fair basis for comparing the two principal candidates.

The fresh reward-v3 log has better mean vehicle count than the partial root-v2 log, but the comparison is invalid for selection: different exact checkpoint files, uncertain completion, no hash-bound linkage, and a partial v2 run. The prepared-run v2 file has stronger prepared-run training provenance but no linked evaluation. The observed v3 evaluation is not enough to establish the strongest Original candidate. **Recommendation: Original DQN remains PENDING; do not select v2 or v3 yet.**

## Candidate recommendation summary

| Family | Recommended candidate for owner review | Checkpoint path | SHA-256 | Evidence confidence | Selection status |
|---|---|---|---|---|---|
| Original DQN | **PENDING** — no reliable choice between prepared-run reward-v2 and fresh reward-v3 | — | — | Low | No recommendation; needs owner decision on intended reward/version and evaluation evidence bound to the exact approved checkpoint |
| Improved DQN | Seed 123 final model | `dqn_vsl_improved_model_seed123.pth` | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Moderate for static compatibility; low-to-moderate for performance evidence | Provisional owner-review recommendation; F21 compatible, evaluation hash/completion unverified |
| Stability-aware DQN | Seed 42 final model, **if speed-first rule is approved** | `dqn_vsl_stability_aware_model_seed42.pth` | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | Low-to-moderate | Conditional recommendation; highest logged speed, but seed 123 leads vehicle count/reward and seed 42 tensor check is outstanding |
| Adaptive-congestion DQN | Seed 42 final model | `dqn_vsl_adaptive_congestion_model_seed42.pth` | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | Low-to-moderate | Provisional owner-review recommendation; leads displayed within-family speed/count/reward means, but tensor and run-link verification are outstanding |

The stated confidence concerns the evidence supporting the recommendation, not statistical confidence intervals. None of the historical evaluation logs has enough run provenance to support claims of statistical significance.

## Registry approval readiness and owner decisions

**The four candidates are not ready for registry approval as a complete set.** Original remains unresolved. Stability seed 42 and Adaptive seed 42 require authorized safe tensor-compatibility checks before registry assignment. All performance-based recommendations need stronger run-bound evidence before being described as validated winners. Improved seed 123 and Stability seed 123 and Adaptive seed 123 have F21 strict tensor compatibility, but F21 verifies architecture compatibility only, not performance or historical evaluation linkage.

Before registry edits, the owner should:

1. Decide whether Original should use reward-v2 or fresh reward-v3 and approve one exact path/hash, or explicitly defer Original.
2. Approve the stated speed-first rule for Stability-aware, or specify another traffic-metric priority and choose between seed 42 and seed 123.
3. Approve one exact path/hash and training seed for each family; these recommendations are not assignments.
4. Authorize F21-style safe tensor verification for the selected Original and any selected modern candidates not already verified (in particular Stability 42 and Adaptive 42).
5. Require future evaluation runs to record checkpoint hashes, common demand/configuration provenance, final simulated time, completed sessions, and process exit/cleanup status before using their metrics for final selection.

## Evidence basis

Primary source for candidate paths, SHA-256 values, sizes, modification times, training/evaluation log metrics, source/log relationships, and limitations: `F22_all_seed_dqn_candidate_comparison.md` and its listed project artifacts. The Original reward formula comparison was statically checked in `DT_GM_workday_dynamic_flow.py` and `DT_GM_workday_dynamic_flow_before_formal_training.py`. Tensor compatibility status is taken from `F21_selected_checkpoint_tensor_compatibility_report.md`; only the three modern seed-123 final models passed there.

No checkpoint was loaded or deserialized for F23. No training, evaluation, SUMO, SUMO-GUI, TraCI, duarouter, test, simulation, or pipeline was run. No existing checkpoint, log, report, configuration, registry, model, or historical artifact was modified; this report is the only file created.
