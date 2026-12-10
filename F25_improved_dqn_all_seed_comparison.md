# F25 — Improved DQN All-Seed Comparison

## Executive summary

Among the three Improved DQN seeds, **seed 123 is the strongest candidate for owner review** on the available evidence. Its existing evaluation log has the highest mean vehicle speed (94.4514 km/h) and lowest mean vehicle count (7.3968) of the three. Its final model is also the only Improved seed checkpoint whose tensor compatibility was verified in F21. The logged mean reward is lower than seeds 21 and 42, so this is a traffic-metric-first recommendation, not an across-the-board win.

The recommendation remains provisional. The evaluation script names the seed-123 checkpoint, but its CSV contains neither the checkpoint hash nor process-exit/final-time evidence. The 1,392 records across 24 hour-local groups match the expected record pattern, but do not prove a clean, complete 24-hour execution. The seed-42 training CSV has two concatenated 24-group runs, and the separate clean CSV’s provenance is not established. **Selection status: recommended for owner review; not registry-approved or fully evaluation-verified.**

## Checkpoint inventory and identity

SHA-256 hashes and sizes below were recalculated from the current files. Checkpoint contents were not loaded or deserialized. Family identity is supported by the Improved-specific training scripts saving the seed-named files; resumable checkpoints are distinguished from final inference models.

| Seed | Final model path | Bytes | SHA-256 | Resumable checkpoint path | Bytes | SHA-256 | Improved-family evidence | F21 tensor status |
|---:|---|---:|---|---|---:|---|---|---|
| 21 | `dqn_vsl_improved_model_seed21.pth` | 86,433 | `90c9a438e465ed32fb439fc30e7d5785c8737f065a0ea9c772ca4ccd617b05b5` | `dqn_vsl_improved_checkpoint_seed21.pth` | 86,613 | `d600cd91093f0d2a15a83fab9202170393ff2fbd4fd1ddc5882c0f3af03e99d3` | `DT_GM_DQN_improved_training_seed21.py` sets seed 21 and saves these names | Not verified |
| 42 | `dqn_vsl_improved_model_seed42.pth` | 86,433 | `b856958d73c6e4f94a7489ff6404ea8d5fe76027aad94356652a2224cc55fe24` | `dqn_vsl_improved_checkpoint_seed42.pth` | 86,613 | `2bb16f530c26d43e2b817ffdfea0ad8639c658b47df34b00cada304c0e415edf` | `DT_GM_DQN_improved_training_seed42.py` sets seed 42 and saves these names | Not verified |
| 123 | `dqn_vsl_improved_model_seed123.pth` | 86,469 | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | `dqn_vsl_improved_checkpoint_seed123.pth` | 86,649 | `27a5bf2b4eaf84519f4f32c14c99e1cd42a9e6880bab5eda323d9233d0ee3987` | `DT_GM_DQN_improved_training_seed123.py` sets seed 123 and saves these names | **Final model compatible in F21; resumable checkpoint not checked** |

Paths are relative to `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`. The family/seed association is source-based; the model file itself was not deserialized here. The three final model files were also present in F22’s project inventory with matching hashes.

## Training evidence

The training CSVs record decision-level rows. Final epsilon and buffer size are the last logged values. “Mean/final reward” below is from the training log only and must not be interpreted as evaluation performance.

| Seed | Training source and log | Decision records / time-reset groups | Mean / final logged training reward | Final epsilon | Final buffer | Training action counts (60 / 80 / 100 / 120) | Completion evidence |
|---:|---|---:|---|---:|---:|---|---|
| 21 | `DT_GM_DQN_improved_training_seed21.py`; `dqn_training_log_improved_seed21.csv` | 1,392 / 24 | 0.3814 / 0.7525 | 0.2562 | 1,392 | 201 / 232 / 706 / 253 | Source has a final save and the log has 24 blocks; no process exit or normal-completion record was found. |
| 42 | `DT_GM_DQN_improved_training_seed42.py`; `dqn_training_log_improved_seed42.csv` | 2,784 / 48 | 0.3818 / 0.7225 (last row) | 0.2562 | 1,392 | 404 / 462 / 1,458 / 460 | Main CSV appears to contain two concatenated 24-block runs. `dqn_training_log_improved_seed42_clean.csv` has 1,392 rows / 24 groups but its provenance is not source-bound. A unique run’s training metrics/completion cannot be established from the combined CSV. |
| 123 | `DT_GM_DQN_improved_training_seed123.py`; `dqn_training_log_improved_seed123.csv` | 1,392 / 24 | 0.3762 / 0.7342 | 0.2562 | 1,392 | 178 / 215 / 629 / 370 | Source has a final save and the log has 24 blocks; no process exit or normal-completion record was found. |

The 24 groups for seeds 21 and 123, and 48 groups for seed 42, describe CSV time resets; they do not independently prove the training process completed normally. No wall-clock training duration or loss field was available in these logs. The seed-42 clean CSV is not substituted for the main log because its origin cannot be confirmed.

## Evaluation evidence

The Improved-specific evaluation scripts set the corresponding evaluation seed and explicitly name the matching final model basename. Their logs have matching seed-specific names. The script-to-file relationship is therefore supported by source configuration, but no CSV records the checkpoint’s SHA-256, so the exact bytes used at the time of evaluation are not proven. The reviewed sources use SUMO seed 28815; the training/evaluation seed label is not the SUMO seed.

| Seed | Evaluation source and log | Records / hour-local groups | Mean speed (km/h) | Mean vehicle count (`avg_vehicles`) | Mean logged reward | Actions 60 / 80 / 100 / 120 | Completeness/link assessment |
|---:|---|---:|---:|---:|---:|---|---|
| 21 | `DT_GM_DQN_improved_evaluation_seed21.py`; `dqn_evaluation_improved_seed21_log.csv` | 1,392 / 24 | 91.2022 | 8.1868 | 0.4606 | 0 / 0 / 1,392 / 0 | Script names `dqn_vsl_improved_model_seed21.pth`; no hash or exit/final-time record. Row count is consistent with 24×58 decisions, but successful full completion is unverified. |
| 42 | `DT_GM_DQN_improved_evaluation_seed42.py`; `dqn_evaluation_improved_seed42_log.csv` | 1,392 / 24 | 91.5769 | 8.1569 | 0.4573 | 0 / 0 / 1,353 / 39 | Script names `dqn_vsl_improved_model_seed42.pth`; no hash or exit/final-time record. Row count matches expected pattern, but completion is unverified. |
| 123 | `DT_GM_DQN_improved_evaluation_seed123.py`; `dqn_evaluation_improved_seed123_log.csv` | 1,392 / 24 | **94.4514** | **7.3968** | 0.4120 | 0 / 302 / 500 / 590 | Script names `dqn_vsl_improved_model_seed123.pth`; no hash or exit/final-time record. Row count matches expected pattern, but completion is unverified. |

Means are arithmetic means of the existing logged decision records. The speed and vehicle-count values are log metrics, not independently rederived traffic-performance outcomes. Mean reward is included for within-family context only; it is not combined with results from other DQN families.

## Comparison and recommendation

Using mean speed as the primary traffic metric and mean vehicle count as corroboration, seed 123 leads both: its logged speed is 2.8745 km/h above seed 42 and 3.2492 km/h above seed 21; its mean vehicle count is 0.7601 below seed 42 and 0.7900 below seed 21. It also has the only final-model tensor compatibility pass among the three.

Seed 123’s mean logged reward (0.4120) is lower than seed 21 (0.4606) and seed 42 (0.4573). That is a real tradeoff in the logs, although rewards remain training/evaluation objective diagnostics rather than a directly interchangeable traffic metric. All action distributions differ: seed 123 uses 80 and 120 km/h in addition to 100, while seeds 21 and 42 overwhelmingly use 100 km/h. No controller behavior was normalized for this comparison.

**Recommendation:** consider the exact seed-123 final model for owner approval. This recommendation is stronger than “seed 123 by convention”: it follows the observed speed/count lead and F21 compatibility evidence. It remains provisional because historical evaluation completion and exact checkpoint-byte linkage are not recorded. Do not treat it as a proven statistically significant winner or an approved registry assignment.

| Family | Selected candidate for owner review | Exact checkpoint | SHA-256 | Evidence confidence | Selection status |
|---|---|---|---|---|---|
| Improved DQN | Seed 123 | `dqn_vsl_improved_model_seed123.pth` | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Moderate for static identity/compatibility; low-to-moderate for performance | **RECOMMENDED — OWNER APPROVAL PENDING** |

## Missing evidence and next action

- No evaluation process exit code, final simulation time, session cleanup evidence, or run-bound input manifest is preserved for these three logs. Their 24 hourly groups and expected row counts are supportive but not conclusive completion evidence.
- No evaluation CSV contains the checkpoint SHA-256. The scripts name the corresponding checkpoint, but cannot prove which exact file bytes were read when the old evaluation ran.
- Seed 42’s training log is concatenated; its separate clean CSV is not provenance-linked. This weakens the comparison’s training-history evidence for seed 42.
- F21 established strict tensor compatibility only for the seed-123 final model. The seed-21/42 final models and all resumable checkpoints remain tensor-unverified.
- No confidence intervals or repeated controlled evaluations are available; the differences are descriptive, not evidence of statistical significance.

For final registry use, the owner should approve the exact seed-123 path/hash. The approved file should be re-hashed and verified through the existing safe inference-policy verification path before any evaluation suite is authorized. Future evaluation outputs should record checkpoint and input hashes plus completion/cleanup evidence.

## Files inspected

- Final models and resumable checkpoints: the six paths in the inventory table.
- Training sources: `DT_GM_DQN_improved_training_seed21.py`, `DT_GM_DQN_improved_training_seed42.py`, `DT_GM_DQN_improved_training_seed123.py`.
- Training logs: `dqn_training_log_improved_seed21.csv`, `dqn_training_log_improved_seed42.csv`, `dqn_training_log_improved_seed42_clean.csv`, `dqn_training_log_improved_seed123.csv`.
- Evaluation sources: `DT_GM_DQN_improved_evaluation_seed21.py`, `DT_GM_DQN_improved_evaluation_seed42.py`, `DT_GM_DQN_improved_evaluation_seed123.py`.
- Evaluation logs: `dqn_evaluation_improved_seed21_log.csv`, `dqn_evaluation_improved_seed42_log.csv`, `dqn_evaluation_improved_seed123_log.csv`.
- Context reports: `F21_selected_checkpoint_tensor_compatibility_report.md`, `F22_all_seed_dqn_candidate_comparison.md`, and `F23_final_dqn_seed_and_checkpoint_selection_report.md`.

No checkpoint was loaded or deserialized. No training, evaluation, SUMO, SUMO-GUI, TraCI, duarouter, pipeline, or tests were run. No existing project file was modified; this report is the only file created.
