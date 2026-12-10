# F26 — Stability-aware DQN All-Seed Comparison

## Executive summary

No seed is an unqualified winner across the available evidence. Seed 42 has the highest historical mean vehicle speed (91.5769 km/h). Seed 123 has the lowest mean vehicle count (8.1183), the highest same-family logged mean reward (0.7914), and is the only final model with verified tensor compatibility (F21). Seed 21 trails on the displayed speed and vehicle-count metrics.

Using **mean speed as the primary traffic metric**, the provisional recommendation is **seed 42 for owner review**. This is a conditional selection rule: seed 123 is a credible alternative if lower mean vehicle count, same-family reward, and already verified tensor compatibility receive greater weight. The speed gap between seeds 42 and 123 is only 0.2418 km/h in these logs; there are no uncertainty intervals, repeated controlled runs, run-bound checkpoint hashes, or conclusive completion evidence. Thus confidence in a performance ranking is low. No registry assignment is made.

## Checkpoint inventory

SHA-256 values and sizes were recalculated from the current checkpoint files. Model files are the final inference candidates; checkpoint files are resumable training artifacts. Family and seed identities are supported by the seed-specific Stability-aware training source setting `SEED` and saving the corresponding names. Checkpoints were not deserialized.

| Seed | Final model | Bytes | SHA-256 | Resumable checkpoint | Bytes | SHA-256 | Tensor compatibility |
|---:|---|---:|---|---|---:|---|---|
| 21 | `dqn_vsl_stability_aware_model_seed21.pth` | 86,685 | `1e89df08ed24b5f65e199fb22852ba1241f9cb2f18249cd0ea8ee2847a60cdf8` | `dqn_vsl_stability_aware_checkpoint_seed21.pth` | 86,929 | `10782dd083ecc4d3f2de48ee5f6df4da8ffd4a912718f80d046afeec3bf3a2c6` | Neither file verified in F21 |
| 42 | `dqn_vsl_stability_aware_model_seed42.pth` | 86,685 | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | `dqn_vsl_stability_aware_checkpoint_seed42.pth` | 86,929 | `5bd165f7627760a72c443989d28c8097b69eb997bd4e986e89235dd9d5e363ec` | Neither file verified in F21 |
| 123 | `dqn_vsl_stability_aware_model_seed123.pth` | 86,721 | `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | `dqn_vsl_stability_aware_checkpoint_seed123.pth` | 86,965 | `c50b99bfbd190279aa122eb15bab0a0613caf5f5499be18b2ec0224d91914999` | **Final model passed F21 strict tensor compatibility; resumable file not checked** |

All paths are relative to `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`.

## Training evidence

Training metrics below come from each seed’s training CSV, not evaluation. The CSVs contain decision records with time resets. “Training reward” is only compared within the Stability-aware family. Source code sets the stated seed and names the final model and resumable checkpoint; no captured process exit record proves normal completion.

| Seed | Training source / log | Decision records / time-reset groups | Mean / final logged training reward | Final epsilon | Final replay buffer | Training actions 60 / 80 / 100 / 120 | Completion assessment |
|---:|---|---:|---|---:|---:|---|---|
| 21 | `DT_GM_DQN_stability_aware_training_seed21.py` / `dqn_training_log_stability_aware_seed21.csv` | 1,392 / 24 | 0.7090 / 0.9052 | 0.2562 | 1,392 | 201 / 298 / 658 / 235 | 24 groups and source final-save code support intended training completion; no process exit/completion artifact. |
| 42 | `DT_GM_DQN_stability_aware_training_seed42.py` / `dqn_training_log_stability_aware_seed42.csv` | 1,392 / 24 | 0.7094 / 0.8300 | 0.2562 | 1,392 | 202 / 258 / 726 / 206 | 24 groups and source final-save code; no process exit/completion artifact. |
| 123 | `DT_GM_DQN_stability_aware_training_seed123.py` / `dqn_training_log_stability_aware_seed123.csv` | 1,392 / 24 | 0.7146 / 0.9028 | 0.2562 | 1,392 | 178 / 261 / 713 / 240 | 24 groups and source final-save code; no process exit/completion artifact. |

The CSV schema does not provide wall-clock duration or loss. Twenty-four time groups are consistent with the intended hourly structure but do not by themselves prove successful full training termination.

## Evaluation evidence

Each seed-specific Stability-aware evaluation source sets the corresponding seed, names the corresponding final model basename as its evaluation model, and writes the seed-specific CSV. This is a source-level link to a path/name, not proof that the exact current bytes were loaded: logs do not record checkpoint SHA-256. The reviewed evaluation sources use SUMO seed 28815, which is distinct from the model/training seed.

| Seed | Evaluation source / log | Decisions / hour-local groups | Mean speed (km/h) | Mean vehicle count (`avg_vehicles`) | Mean logged reward | Actions 60 / 80 / 100 / 120 | Exact checkpoint and completion evidence |
|---:|---|---:|---:|---:|---:|---|---|
| 21 | `DT_GM_DQN_stability_aware_evaluation_seed21.py` / `dqn_evaluation_stability_aware_seed21_log.csv` | 1,392 / 24 | 90.8278 | 8.1885 | 0.7889 | 0 / 39 / 1,353 / 0 | Script names `dqn_vsl_stability_aware_model_seed21.pth`; no hash, final-time, exit, or cleanup record. Full-run completion unverified. |
| 42 | `DT_GM_DQN_stability_aware_evaluation_seed42.py` / `dqn_evaluation_stability_aware_seed42_log.csv` | 1,392 / 24 | **91.5769** | 8.1569 | 0.7869 | 0 / 0 / 1,353 / 39 | Script names `dqn_vsl_stability_aware_model_seed42.pth`; no hash, final-time, exit, or cleanup record. Full-run completion unverified. |
| 123 | `DT_GM_DQN_stability_aware_evaluation_seed123.py` / `dqn_evaluation_stability_aware_seed123_log.csv` | 1,392 / 24 | 91.3351 | **8.1183** | **0.7914** | 0 / 0 / 1,392 / 0 | Script names `dqn_vsl_stability_aware_model_seed123.pth`; no hash, final-time, exit, or cleanup record. Full-run completion unverified. |

Each CSV has the expected 1,392 decision rows and 24 hour-local groups. That is consistent with the intended 24×58 record pattern. Since the artifacts do not record successful session completion, final simulation time, process exit, or cleanup, they are **coverage-shaped but not verified complete**.

## Comparison and recommendation

| Seed | Speed rank | Vehicle-count rank (lower) | Same-family reward rank (higher) | Tensor-check advantage | Overall evidence |
|---:|---:|---:|---:|---|---|
| 21 | 3 | 3 | 2 | None; not checked | No displayed traffic metric leads; not recommended over 42/123. |
| 42 | **1** | 2 | 3 | None; not checked | Highest logged speed. Recommendation follows the declared speed-first rule, but its tensor compatibility is unverified. |
| 123 | 2 | **1** | **1** | **F21-compatible final model** | Strong alternative: best count/reward and verified tensor structure, with speed 0.2418 km/h below seed 42. |

**Provisional recommendation: seed 42, conditional on speed being the primary selection metric.** This is not a robust overall winner: seed 123 performs better on mean vehicle count and same-family logged reward and has the only tensor-verified file. If the owner does not approve speed-first selection, the evidence supports keeping the choice open rather than inventing a weighted score. In particular, F21’s compatibility check is not performance validation.

**Selection status:** seed 42 is recommended for owner review, not ready for registry approval. Before any assignment, the owner should confirm the metric priority and authorize tensor verification of the exact seed-42 model if selected. Alternatively, seed 123’s existing F21 tensor result can be considered alongside improved run-bound evaluation evidence.

## Missing evidence and limitations

- Evaluation logs do not record checkpoint hashes. Their scripts point to the matching filenames, but exact checkpoint bytes used at evaluation time cannot be proven.
- No evaluation process exit code, final simulation time, completed-session ledger, or cleanup evidence is preserved. The 24 groups/1,392 rows are not proof of clean full-day completion.
- The speed/count/reward differences are descriptive values from one available log per seed. No repeated trials or uncertainty intervals support statistical significance.
- Mean reward is shown only within this family; it should not be compared with rewards from Original, Improved, or Adaptive-congestion DQNs.
- Only seed 123’s final model has been tensor-verified. Seed 21/42 models and all three resumable checkpoints remain unverified at tensor level.

## Files inspected

- Checkpoints: the six final/resumable paths in the inventory table.
- Training sources: `DT_GM_DQN_stability_aware_training_seed21.py`, `DT_GM_DQN_stability_aware_training_seed42.py`, `DT_GM_DQN_stability_aware_training_seed123.py`.
- Training logs: `dqn_training_log_stability_aware_seed21.csv`, `dqn_training_log_stability_aware_seed42.csv`, `dqn_training_log_stability_aware_seed123.csv`.
- Evaluation sources: `DT_GM_DQN_stability_aware_evaluation_seed21.py`, `DT_GM_DQN_stability_aware_evaluation_seed42.py`, `DT_GM_DQN_stability_aware_evaluation_seed123.py`.
- Evaluation logs: `dqn_evaluation_stability_aware_seed21_log.csv`, `dqn_evaluation_stability_aware_seed42_log.csv`, `dqn_evaluation_stability_aware_seed123_log.csv`.
- Context: `F21_selected_checkpoint_tensor_compatibility_report.md` and `F22_all_seed_dqn_candidate_comparison.md`.

No checkpoint was loaded or deserialized. No training, evaluation, SUMO, SUMO-GUI, TraCI, duarouter, simulation, pipeline, or tests were run. No existing file or registry entry was modified; this report is the only file created.
