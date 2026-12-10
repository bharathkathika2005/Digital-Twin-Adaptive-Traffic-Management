# F20 — DQN Training Evidence and Candidate Review

**Scope:** Read-only review of existing training/evaluation sources, CSV logs, report artifacts, file metadata, and checkpoint hashes. No checkpoint was deserialized and no project code was run.

## Executive summary

The four F12/F19 candidates have matching training sources and training logs. Each model file is present, and its modification time follows its corresponding training log by seconds. The seed-123 families also have evaluation scripts that explicitly name their matching seed-123 model file and evaluation CSVs with 24 repeated hourly time blocks. This is meaningful provenance evidence, but there is no saved execution transcript, run manifest, or checkpoint hash embedded in those evaluation logs. The CSV evidence therefore does not conclusively prove which bytes were loaded or that every SUMO session terminated normally.

The Original candidate in the F12 prepared-run directory has **no evaluation log attributable to that exact file**. The available reward-v2 evaluation script loads the project-root `dqn_vsl_reward_v2_model.pth`, whose current hash differs from the F12 candidate; the available evaluation log has 23 full 60-record blocks and one 38-record block, so it is incomplete or otherwise truncated relative to the script's 24-hour plan.

Existing evidence supports presenting the four candidates to the owner, but does not justify selecting one automatically or claiming a best model. The registry remains unassigned, and checkpoint tensor compatibility still requires the separate safe verification phase.

## Candidate identity, provenance, and training evidence

Sizes, modification times, and SHA-256 values below were rechecked from file metadata and hashing. CSV statistics are descriptive summaries of rows present in the files; they are not metrics for a complete training horizon unless stated as such.

| Family / F12 candidate | Training source and seed | Matching training CSV | Rows / time blocks | Logged training summary | Artifact evidence / completion |
|---|---|---|---:|---|---|
| **Original DQN** — `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_vsl_reward_v2_model.pth` | `DT_GM_workday_dynamic_flow.py`, seed 42 (`SEED=42`) | Same prepared-run directory: `simulation_outputs/dqn_training_reward_v2_log.csv` | 1,416 rows; 24 reset-separated blocks of 59 rows | Mean reward across logged rows 0.4137; final reward 0.6595; final epsilon 0.05; final replay buffer 1,416; VSL/action counts: 60:72, 80:190, 100:842, 120:312. No loss column. | 30,921 bytes; modified 2026-11-20 11:51:14.140 UTC; SHA-256 `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690`. Training log modified 2026-11-20 11:51:13 UTC. Script has a final model save. Evidence is consistent with that save having occurred, but there is no captured process-exit record. |
| **Improved DQN** — `dqn_vsl_improved_model_seed123.pth` | `DT_GM_DQN_improved_training_seed123.py`, seed 123 | `dqn_training_log_improved_seed123.csv` | 1,392 rows; 24 blocks × 58 rows | Mean logged reward 0.3762; final reward 0.7342; final epsilon 0.2562; final buffer 1,392; VSL counts: 60:178, 80:215, 100:629, 120:370. No loss column. | 86,469 bytes; modified 2026-11-08 18:14:13.164 UTC; SHA-256 `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602`. Training CSV modified 18:14:06 UTC. Script has an end-of-run model save; timestamps and 24 blocks support, but do not prove, normal completion. |
| **Stability-aware DQN** — `dqn_vsl_stability_aware_model_seed123.pth` | `DT_GM_DQN_stability_aware_training_seed123.py`, seed 123 | `dqn_training_log_stability_aware_seed123.csv` | 1,392 rows; 24 blocks × 58 rows | Mean logged reward 0.7146; final reward 0.9028; final epsilon 0.2562; final buffer 1,392; VSL counts: 60:178, 80:261, 100:713, 120:240. No loss column. | 86,721 bytes; modified 2026-11-10 08:12:19.269 UTC; SHA-256 `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf`. Training CSV modified 08:12:12 UTC. Script has an end-of-run model save; timestamps and 24 blocks support, but do not prove, normal completion. |
| **Adaptive-congestion DQN** — `dqn_vsl_adaptive_congestion_model_seed123.pth` | `DT_GM_DQN_adaptive_congestion_training_seed123.py`, seed 123 | `dqn_training_log_adaptive_congestion_seed123.csv` | 1,392 rows; 24 blocks × 58 rows | Mean logged reward 0.7082; final reward 0.9137; final epsilon 0.2562; final buffer 1,392; VSL counts: 60:194, 80:228, 100:718, 120:252. No loss column. | 86,865 bytes; modified 2026-11-10 13:27:46.869 UTC; SHA-256 `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49`. Training CSV modified 13:27:39 UTC. Script has an end-of-run model save; timestamps and 24 blocks support, but do not prove, normal completion. |

### Training configuration notes

- All four scripts set a 24-hour outer run plan, use 0.25-second simulation steps and 60-second VSL decision intervals, and log decisions in hour-local simulation time. The 24 time resets in each candidate's CSV agree with repeated hourly sessions. The CSV record counts (59 or 58 per session) are decision records, **not episode counts**; no episode identifier or wall-clock duration is recorded.
- Original `dqn_agent.py` uses a 2-state, 4-action policy with 32/32 hidden layers. Its defaults include gamma 0.95, learning rate 0.001, epsilon decay 0.995, minimum epsilon 0.05, batch size 32, and target update frequency 50. `DT_GM_workday_dynamic_flow.py` sets seed 42 and trains with batch size 32.
- Improved, Stability-aware, and Adaptive agents use 4-state, 4-action policies with 64/64 hidden layers, gamma 0.95, Adam learning rate 0.0005, epsilon start 1.0, decay 0.999, minimum 0.05, replay capacity 10,000, batch size 32, and target update frequency 100. Each corresponding training script sets Python, NumPy and Torch seed 123.
- The seed-123 training scripts contain dataset-exhaustion paths that can end a loop early. Their final-save statements execute after the outer loop if control reaches them. Current log counts, block patterns, and file timestamps are consistent with the end-save path, but no saved console output or process exit status proves it.
- None of the four training CSV schemas includes a loss field. No reliable wall-clock training duration is available. The final epsilon/replay size are logged; optimizer internals and actual serialized checkpoint values were not inspected.
- The original run's reward-v2 and the improved run's reward-v2 use a related reward formula. Stability-aware and adaptive use the stability-aware reward contract. These logged rewards describe training behavior only; they are not evaluation performance and should not be ranked across families.

## Existing evaluation evidence

The four direct evaluation CSVs were read as data only. Reported speed/count/reward figures below are arithmetic means of the respective logged rows (`avg_speed`, `avg_vehicles`, `reward`); they are descriptive of the files, not claims of full-day matched performance. The action distribution is counted from the logged `vsl` column.

| Candidate family | Evaluation script's model selection | Existing CSV evidence | Row means and recorded VSL distribution | Coverage / attribution assessment |
|---|---|---|---|---|
| **Original** | `DT_GM_DQN_evaluation_reward_v2.py` sets `EVALUATION_MODEL="dqn_vsl_reward_v2_model.pth"` and loads that relative path. | `dqn_evaluation_reward_v2_log.csv` | 1,418 rows; mean speed 91.2339 km/h, mean vehicles 8.3592, mean logged reward 0.4575; VSL 100:1,418. | 24 time blocks, but 23 have 60 rows and the final block has 38; last local timestamp is 2,280.25 s. This is partial/truncated relative to a 24-hour plan. The script's relative model name resolves to the project-root file when run from the project directory. That current root file has SHA-256 `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b`, different from the F12 candidate's `416491...`. Root model and evaluation log are dated 2026-10-24; the F12 candidate is dated 2026-11-20. Thus this log does not establish evaluation of the current F12 candidate. |
| **Improved** | `DT_GM_DQN_improved_evaluation_seed123.py` explicitly names `dqn_vsl_improved_model_seed123.pth`; sets epsilon to 0.0. | `dqn_evaluation_improved_seed123_log.csv` | 1,392 rows; mean speed 94.4514 km/h, mean vehicles 7.3968, mean logged reward 0.4120; VSL 80:302 (21.70%), 100:500 (35.92%), 120:590 (42.39%), 60:0. | 24 time-reset blocks of 58 records, local timestamps 120.25–3,540.25 s per block. The matching source names the candidate, and the CSV timestamp follows the model timestamp; however, there is no runtime checkpoint hash or process-completion record. This is consistent with a full 24-session evaluation, not conclusive proof of successful completion. |
| **Stability-aware** | `DT_GM_DQN_stability_aware_evaluation_seed123.py` explicitly names `dqn_vsl_stability_aware_model_seed123.pth`; sets epsilon to 0.0. | `dqn_evaluation_stability_aware_seed123_log.csv` | 1,392 rows; mean speed 91.3351 km/h, mean vehicles 8.1183, mean logged reward 0.7914; VSL 100:1,392 (100%). | 24 blocks × 58 records, same local time span. Script/log naming and timestamps support attribution, but no run-bound hash or exit record exists. Full completion is consistent with, but not proven by, the artifacts. |
| **Adaptive-congestion** | `DT_GM_DQN_adaptive_congestion_evaluation_seed123.py` explicitly names `dqn_vsl_adaptive_congestion_model_seed123.pth`; sets epsilon to 0.0. | `dqn_evaluation_adaptive_congestion_seed123_log.csv` | 1,392 rows; mean speed 90.5773 km/h, mean vehicles 8.2752, mean logged reward 0.7913; VSL 80:73 (5.24%), 100:1,319 (94.76%), 60/120:0. | 24 blocks × 58 records, same local time span. Script/log naming and timestamps support attribution, but no run-bound hash or exit record exists. Full completion is consistent with, but not proven by, the artifacts. |

All three seed-123 evaluation scripts set `hours=24`, use the Scenario-II configuration and SUMO seed 28815, and write the corresponding CSV named above. Their source has a 3,600-second per-session loop and a 60-second VSL interval. The 24 time-reset groups are consistent with those hourly sessions. The CSV records decision events only; the final local decision timestamp is not itself the final SUMO simulation time. No saved SUMO summary, output manifest, stdout/exit code, or cleanup report was found alongside these candidate-specific CSVs in this review, so complete terminal simulation and cleanup are not independently verified.

The row-mean traffic results are not a fair final comparison by themselves: there is no common run manifest binding payload hash, flow hash, network configuration, and checkpoint hash, and the Original candidate's available evaluation is mismatched/partial. Do not rank the three seed-123 numbers against each other as a final result without verifying common inputs and completion.

### Other reports and evaluation artifacts

Existing files include `dqn_matched_summary_seed42.csv`, `dqn_matched_evaluation_seed42.csv`, `dqn_matched_action_distribution_seed42.csv`, `original_dqn_seed_summary.csv`, `improved_dqn_three_seed_summary.csv`, `master_dqn_results.csv`, `master_dqn_seed_summary.csv`, `master_dqn_matched_records.csv`, and `master_dqn_action_distribution.csv`. They contain broader seed-21/42/123 or matched-summary results. Their schemas and records establish that prior result aggregation exists, but no report/script linkage or per-run checkpoint hash in those files was found to prove that they belong to the four exact F12 candidate bytes. They are therefore contextual artifacts only and are not used to recommend a candidate or claim evaluation performance.

## Candidate comparison and recommendation

| DQN family | Candidate | Seed | Training evidence | Evaluation evidence | Evidence quality | Outstanding concerns |
|---|---|---:|---|---|---|---|
| Original | Prepared-run reward-v2 candidate, SHA-256 `4164919e…d4690` | 42 | 1,416 records, 24 time blocks; final epsilon 0.05, buffer 1,416; file timestamp closely follows log | No evaluation tied to this exact candidate. Available reward-v2 evaluation uses the root model path/hash and is partial | Training provenance strong, normal exit inferred; evaluation missing/mismatched | Must verify exact candidate binary and obtain complete candidate-pinned evaluation |
| Improved | Seed-123 candidate, SHA-256 `5d9c3aec…34602` | 123 | 1,392 records / 24 blocks; final epsilon 0.2562; saved file follows log | Named by matching seed-123 eval source; 1,392 records / 24 blocks; completion and loaded hash not proven | Moderate-to-strong source/log association; evaluation attribution inferred | Alternative seeds exist; no runtime hash or complete-run manifest |
| Stability-aware | Seed-123 candidate, SHA-256 `01b45db9…56bcf` | 123 | 1,392 records / 24 blocks; final epsilon 0.2562; saved file follows log | Named by matching seed-123 eval source; 1,392 records / 24 blocks; completion and loaded hash not proven | Moderate-to-strong source/log association; evaluation attribution inferred | Alternative seeds exist; no runtime hash or complete-run manifest |
| Adaptive-congestion | Seed-123 candidate, SHA-256 `4342d66b…181a49` | 123 | 1,392 records / 24 blocks; final epsilon 0.2562; saved file follows log | Named by matching seed-123 eval source; 1,392 records / 24 blocks; completion and loaded hash not proven | Moderate-to-strong source/log association; evaluation attribution inferred | Alternative seeds exist; no runtime hash or complete-run manifest |

**Owner-review recommendation, not a selection:** present these four F12 candidates as the best-documented family-matched options. The three seed-123 candidates have corresponding evaluation artifacts; the Original candidate has the strongest current training association but lacks candidate-bound evaluation evidence. This does not make the seed-123 set or Original seed 42 the scientifically correct seed selection. No model can be called best from the available evidence: evaluation completeness/attribution is incomplete, and single-run legacy metrics do not establish a controlled final comparison.

## Exact owner decisions before checkpoint verification

1. Approve or reject each path/hash mapping individually.
2. Approve the seed choice for each family. In particular, decide whether Original seed 42 and seed 123 for the other three families is an acceptable comparison set; alternatives exist and must not be substituted automatically.
3. Decide whether the seed-123 legacy evaluation logs are acceptable context only or whether candidate-pinned evaluation evidence is required before selection. A fresh evaluation would be a separate authorization and is not part of this audit.
4. Authorize the separate safe checkpoint verification phase for all approved candidates. That phase must check hashes, wrapper schema, strict family-specific tensor names/shapes, and inference-policy construction before any SUMO session is allowed.
5. Separately authorize any registry activation after verification; no registry fields were changed here.

## Evidence paths inspected

**Training sources and logs**

- `DT_GM_workday_dynamic_flow.py`; `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_training_reward_v2_log.csv`.
- `DT_GM_DQN_improved_training_seed123.py`; `dqn_training_log_improved_seed123.csv`.
- `DT_GM_DQN_stability_aware_training_seed123.py`; `dqn_training_log_stability_aware_seed123.csv`.
- `DT_GM_DQN_adaptive_congestion_training_seed123.py`; `dqn_training_log_adaptive_congestion_seed123.csv`.
- `dqn_agent.py`, `dqn_agent_improved.py`, `dqn_agent_stability_aware.py`, `dqn_agent_adaptive_congestion.py`.

**Evaluation sources and logs**

- `DT_GM_DQN_evaluation_reward_v2.py`; `dqn_evaluation_reward_v2_log.csv`.
- `DT_GM_DQN_improved_evaluation_seed123.py`; `dqn_evaluation_improved_seed123_log.csv`.
- `DT_GM_DQN_stability_aware_evaluation_seed123.py`; `dqn_evaluation_stability_aware_seed123_log.csv`.
- `DT_GM_DQN_adaptive_congestion_evaluation_seed123.py`; `dqn_evaluation_adaptive_congestion_seed123_log.csv`.

**Other summary artifacts and selection state**

- `dqn_matched_summary_seed42.csv`, `dqn_matched_evaluation_seed42.csv`, `dqn_matched_action_distribution_seed42.csv`.
- `original_dqn_seed_summary.csv`, `original_dqn_seed_actions.csv`, `improved_dqn_three_seed_summary.csv`, `improved_dqn_three_seed_actions.csv`.
- `master_dqn_results.csv`, `master_dqn_seed_summary.csv`, `master_dqn_matched_records.csv`, `master_dqn_action_distribution.csv`.
- `evaluation_summary_seed42.csv`, `stability_adaptive_seed42_action_distribution.csv`.
- `F12_dqn_checkpoint_selection_audit.md`, `F19_DQN_checkpoint_compatibility_review.md`, `evaluation_controller_registry.json`.

## Final assessment

**Ready for owner review:** all four candidate files have source/log associations and verified current hashes. **Insufficient for final selection or evaluation:** Original has no evaluation evidence bound to the F12 candidate; seed-123 evaluation logs lack checkpoint hashes and completion records; logs do not prove normal end-of-run status; alternative seed candidates exist; and tensor-level compatibility remains unverified. Training rewards are not evaluation performance and are not ranked here.

No checkpoint was loaded or deserialized. No training, evaluation, SUMO, TraCI, duarouter, test, simulation, or pipeline execution occurred. No existing logs, models, checkpoints, scripts, configurations, registry entries, manifests, or historical results were modified. Only this requested report was created.
