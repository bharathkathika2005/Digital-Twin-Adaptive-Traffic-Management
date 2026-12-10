# F27 — Adaptive-congestion DQN All-Seed Comparison

## Executive summary

Seed 42 is the strongest Adaptive-congestion candidate in the available descriptive evidence: it has the highest logged mean speed (91.2251 km/h), lowest mean vehicle count (8.1580), and highest within-family mean logged reward (0.7934). It narrowly leads seed 21 on all three displayed averages. Seed 123 is lower on speed and reward and higher on vehicle count, but its final model is the only one with tensor compatibility verified in F21.

**Recommendation: seed 42 for owner review, conditional on performance being the selection goal and pending tensor verification.** The observed advantage over seed 21 is very small, and the logs do not bind to checkpoint hashes or prove complete successful runs. Seed 123’s F21 pass establishes architecture compatibility, not superior performance. No seed is ready for registry assignment from this audit alone.

## Checkpoint inventory

Hashes and file sizes were recalculated from the current files. Source identity is established by the family-specific training scripts, which set each seed and save the corresponding model and resumable checkpoint names. No checkpoint was loaded or deserialized.

| Seed | Final model path | Bytes | SHA-256 | Resumable checkpoint path | Bytes | SHA-256 | F21 tensor status |
|---:|---|---:|---|---|---:|---|---|
| 21 | `dqn_vsl_adaptive_congestion_model_seed21.pth` | 86,829 | `5076ecd779547e3f04d5fb2e4692d78a030ad0b724b2c41fb0b0272823ee9894` | `dqn_vsl_adaptive_congestion_checkpoint_seed21.pth` | 87,073 | `3356f1f66af00817210c7903111c14fe15f111870311eea8582ef732dd253da2` | Not verified |
| 42 | `dqn_vsl_adaptive_congestion_model_seed42.pth` | 86,829 | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | `dqn_vsl_adaptive_congestion_checkpoint_seed42.pth` | 87,073 | `4a76840e72d9d2e3fcbb9d111a602d078e5239b30c438eb197d9779f16622b5d` | Not verified |
| 123 | `dqn_vsl_adaptive_congestion_model_seed123.pth` | 86,865 | `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | `dqn_vsl_adaptive_congestion_checkpoint_seed123.pth` | 87,109 | `9fca7426452ac61c891825855d2aa26699c3098a9319bcd0f3aefd1d56a71bd9` | **Final model compatible in F21; resumable checkpoint not checked** |

All paths are relative to `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`.

## Training evidence

The training logs are decision-level records. Training rewards are not evaluation outcomes. The three seed-specific sources set the corresponding seeds and save the named final and resumable artifacts. A final save in source and 24 log time groups support the intended run structure, but there is no saved process-exit record proving normal completion. No wall-clock training duration or loss field was available.

| Seed | Training source / log | Records / hourly time-reset groups | Mean / final logged training reward | Final epsilon | Final replay buffer | Training actions 60 / 80 / 100 / 120 | Completion evidence |
|---:|---|---:|---|---:|---:|---|---|
| 21 | `DT_GM_DQN_adaptive_congestion_training_seed21.py` / `dqn_training_log_adaptive_congestion_seed21.csv` | 1,392 / 24 | 0.7016 / 0.9183 | 0.2562 | 1,392 | 201 / 276 / 657 / 258 | 24 groups and final-save source code; no normal-exit artifact. |
| 42 | `DT_GM_DQN_adaptive_congestion_training_seed42.py` / `dqn_training_log_adaptive_congestion_seed42.csv` | 1,392 / 24 | 0.7075 / 0.8423 | 0.2562 | 1,392 | 202 / 251 / 706 / 233 | 24 groups and final-save source code; no normal-exit artifact. |
| 123 | `DT_GM_DQN_adaptive_congestion_training_seed123.py` / `dqn_training_log_adaptive_congestion_seed123.csv` | 1,392 / 24 | 0.7082 / 0.9137 | 0.2562 | 1,392 | 194 / 228 / 718 / 252 | 24 groups and final-save source code; no normal-exit artifact. |

## Evaluation evidence

Each seed-specific Adaptive-congestion evaluation source names the corresponding model basename and writes its matching seed-specific log. This establishes intended source-to-path linkage, not exact checkpoint-byte linkage: the CSVs do not store a model hash. The reviewed evaluation scripts use SUMO seed 28815; that is separate from the training seed.

| Seed | Evaluation source / log | Decision records / hourly groups | Mean speed (km/h) | Mean vehicle count (`avg_vehicles`) | Mean reward (within-family only) | Actions 60 / 80 / 100 / 120 | Linkage and completeness |
|---:|---|---:|---:|---:|---:|---|---|
| 21 | `DT_GM_DQN_adaptive_congestion_evaluation_seed21.py` / `dqn_evaluation_adaptive_congestion_seed21_log.csv` | 1,392 / 24 | 91.2022 | 8.1868 | 0.7927 | 0 / 0 / 1,392 / 0 | Script names seed-21 model; no checkpoint hash, final-time, process exit, or cleanup evidence. |
| 42 | `DT_GM_DQN_adaptive_congestion_evaluation_seed42.py` / `dqn_evaluation_adaptive_congestion_seed42_log.csv` | 1,392 / 24 | **91.2251** | **8.1580** | **0.7934** | 0 / 0 / 1,392 / 0 | Script names seed-42 model; no checkpoint hash, final-time, process exit, or cleanup evidence. |
| 123 | `DT_GM_DQN_adaptive_congestion_evaluation_seed123.py` / `dqn_evaluation_adaptive_congestion_seed123_log.csv` | 1,392 / 24 | 90.5773 | 8.2752 | 0.7913 | 0 / 73 / 1,319 / 0 | Script names seed-123 model; no checkpoint hash, final-time, process exit, or cleanup evidence. |

Each evaluation log has the expected 1,392 decision rows and 24 hour-local time-reset groups, matching 24×58 records. This is consistent with the planned schedule, but not proof that each of 24 sessions completed successfully. The logs do not include a final-time or exit/cleanup ledger.

## Comparison and trade-offs

| Seed | Speed | Vehicle-count comparison | Within-family reward | Action behavior | Tensor evidence |
|---:|---|---|---|---|---|
| 21 | 91.2022 km/h; 0.0229 below seed 42 | 8.1868; 0.0288 above seed 42 | 0.7927; 0.0007 below seed 42 | All decisions at 100 km/h | Not verified |
| 42 | **Highest: 91.2251 km/h** | **Lowest: 8.1580** | **Highest: 0.7934** | All decisions at 100 km/h | Not verified |
| 123 | 90.5773 km/h; lowest | 8.2752; highest | 0.7913; lowest | 73 decisions at 80, 1,319 at 100 | Final model verified compatible in F21 |

The average speed and vehicle-count summaries favor seed 42 over seed 21, but only narrowly. Seed 42 also has the slightly higher same-family mean reward. Seed 123’s action policy uses 80 km/h for 73 records, yet its logged average speed and vehicle count are worse than the other two. The action difference alone does not establish a cause or safety advantage. No result is statistically significant based on the available single-log summaries.

### Recommendation

**Select seed 42 as the leading performance candidate for owner review, not as an approved checkpoint.** Under a speed-first comparison, it ranks first; it also leads seed 21 slightly on the reported vehicle count and within-family reward. The advantage is too small and the run provenance too weak to claim a reliable performance win. Seed 123 remains the strongest compatibility-verified alternative, but its displayed traffic metrics are lower. Before registry assignment, the owner should confirm that performance evidence outweighs the tensor-verification advantage of seed 123 and authorize safe tensor verification of the exact seed-42 model if selected.

| Family | Candidate | Final-model path | SHA-256 | Evidence confidence | Selection status |
|---|---|---|---|---|---|
| Adaptive-congestion DQN | Seed 42 | `dqn_vsl_adaptive_congestion_model_seed42.pth` | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | Low-to-moderate: strongest descriptive metrics, but marginal lead and no hash-bound/completion evidence | **RECOMMENDED FOR OWNER REVIEW — approval and tensor verification pending** |

## Missing evidence and limitations

- Historical evaluation logs identify a checkpoint basename through their corresponding source, but do not record the exact checkpoint SHA-256.
- No process exit code, full final simulation time, completed-session status, or cleanup evidence is preserved. Row count and 24 time groups do not prove successful full-day completion.
- Differences are descriptive; there are no repeated evaluation runs or uncertainty intervals.
- Seed 42/21 final models and all resumable checkpoints lack F21 tensor verification. Only the seed-123 final model passed that check.
- Same-family reward values may be compared descriptively, but do not support a cross-family ranking.

## Files inspected

- Adaptive final models and resumable checkpoints listed above.
- Training sources: `DT_GM_DQN_adaptive_congestion_training_seed21.py`, `DT_GM_DQN_adaptive_congestion_training_seed42.py`, `DT_GM_DQN_adaptive_congestion_training_seed123.py`.
- Training logs: `dqn_training_log_adaptive_congestion_seed21.csv`, `dqn_training_log_adaptive_congestion_seed42.csv`, `dqn_training_log_adaptive_congestion_seed123.csv`.
- Evaluation sources: `DT_GM_DQN_adaptive_congestion_evaluation_seed21.py`, `DT_GM_DQN_adaptive_congestion_evaluation_seed42.py`, `DT_GM_DQN_adaptive_congestion_evaluation_seed123.py`.
- Evaluation logs: `dqn_evaluation_adaptive_congestion_seed21_log.csv`, `dqn_evaluation_adaptive_congestion_seed42_log.csv`, `dqn_evaluation_adaptive_congestion_seed123_log.csv`.
- `F21_selected_checkpoint_tensor_compatibility_report.md` and `F22_all_seed_dqn_candidate_comparison.md`.

No checkpoint was loaded or deserialized. No training, evaluation, SUMO, SUMO-GUI, TraCI, duarouter, pipeline, or tests were run. No existing project file or registry entry was modified; this report is the only file created.
