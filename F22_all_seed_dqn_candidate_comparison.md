# F22 — All-Seed DQN Candidate Comparison

**Scope:** Read-only inventory of checkpoint artifacts and existing training/evaluation evidence. No checkpoint was loaded or deserialized. Candidate recommendations below are for owner review only; none is approved or activated.

## Executive summary

The repository contains named seed-21, seed-42 and seed-123 final-model/resumable-checkpoint pairs for Improved, Stability-aware, and Adaptive-congestion DQNs. Their exact training scripts save the matching filenames and have corresponding seed-labeled CSV logs and evaluation scripts/logs. F21 verified tensor compatibility **only** for the three seed-123 final model files; every other file, including all resumable checkpoints, remains tensor-unverified.

Original DQN has a more fragmented history: a prepared-run reward-v2 model with a useful training log; a different project-root reward-v2 file; older generic and reward-v3 artifacts; and a seed-42 reward-v3 fresh-training model with matching evaluation artifacts. These variants differ in provenance and reward history. The Original seed-21/seed-123 rows in summary CSVs do not have corresponding identifiable Original checkpoint files in this inventory.

No family has a fully controlled, hash-bound set of complete evaluation records across all seeds. Existing evaluation logs provide descriptive evidence, not a final comparative ranking. The Original F12 candidate has no evaluation log tied to its exact file hash. Owner approval is required before assigning any path, hash, or seed to the registry.

## 1. Inventory scope and seed interpretation

I searched the project recursively for `.pth`/`.pt` artifacts and source references to their save/load names. I found 42 `.pth` files in the project tree: 34 tied directly by exact filename/source to the four target families, two older `stable` artifacts treated separately because they are not the registered `stability_aware` family, and six `batch` DQN artifacts excluded from the four-family comparison. The two prepared-run Original artifacts are included in the 34.

For Improved, Stability-aware, and Adaptive-congestion, the 21/42/123 assignments are supported by the corresponding training source's explicit `SEED` value and exact model/checkpoint save basename, not merely by a filename. Their evaluation scripts also set their own matching Python/NumPy/Torch seed, while SUMO's command uses seed **28815**. Thus a `seed123` model/evaluation label is not evidence that SUMO used seed 123.

For the Original family, seed 42 is explicit in `DT_GM_workday_dynamic_flow.py` and the fresh reward-v3 training source. Some older files were written by source variants sharing generic output names or have no unique matching training record; those training seeds remain unknown or uncertain. A seed in an evaluation filename or SUMO command is not treated as the model's training seed.

## 2. Checkpoint inventory

All paths below are relative to the working directory `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`. SHA-256, size, and UTC modification time were read from each file. **F21** means the exact file passed safe tensor inspection and strict architecture loading in F21. `Not verified` means no tensor load was performed for that path.

### 2.1 Improved DQN candidates

Source chain `I-n`: `DT_GM_DQN_improved_training_seedN.py` sets training seed N and saves the named model and checkpoint; training log is `dqn_training_log_improved_seedN.csv`; the matching `DT_GM_DQN_improved_evaluation_seedN.py` names the model and writes `dqn_evaluation_improved_seedN_log.csv`.

| Exact checkpoint path | Role / seed | Bytes | Modified UTC | SHA-256 | Training/evaluation linkage | F21 tensor check |
|---|---|---:|---|---|---|---|
| `dqn_vsl_improved_model_seed21.pth` | final model / 21 | 86,433 | 2026-11-08 16:10:39.368 | `90c9a438e465ed32fb439fc30e7d5785c8737f065a0ea9c772ca4ccd617b05b5` | I-21 | Not verified |
| `dqn_vsl_improved_checkpoint_seed21.pth` | resumable checkpoint / 21 | 86,613 | 2026-11-08 16:10:03.417 | `d600cd91093f0d2a15a83fab9202170393ff2fbd4fd1ddc5882c0f3af03e99d3` | I-21 | Not verified |
| `dqn_vsl_improved_model_seed42.pth` | final model / 42 | 86,433 | 2026-11-07 13:40:19.344 | `b856958d73c6e4f94a7489ff6404ea8d5fe76027aad94356652a2224cc55fe24` | I-42; the main training CSV contains 48 time blocks (two 24-block runs); a separate “clean” CSV also exists without a source-bound checkpoint hash | Not verified |
| `dqn_vsl_improved_checkpoint_seed42.pth` | resumable checkpoint / 42 | 86,613 | 2026-11-07 13:39:55.104 | `2bb16f530c26d43e2b817ffdfea0ad8639c658b47df34b00cada304c0e415edf` | I-42 | Not verified |
| `dqn_vsl_improved_model_seed123.pth` | final model / 123 | 86,469 | 2026-11-08 18:14:13.164 | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | I-123 | **F21 compatible** |
| `dqn_vsl_improved_checkpoint_seed123.pth` | resumable checkpoint / 123 | 86,649 | 2026-11-08 18:13:37.836 | `27a5bf2b4eaf84519f4f32c14c99e1cd42a9e6880bab5eda323d9233d0ee3987` | I-123 | Not verified |

### 2.2 Stability-aware DQN candidates

Source chain `S-n`: `DT_GM_DQN_stability_aware_training_seedN.py` sets seed N and saves the named model/checkpoint; training log is `dqn_training_log_stability_aware_seedN.csv`; the matching `DT_GM_DQN_stability_aware_evaluation_seedN.py` names the model and writes `dqn_evaluation_stability_aware_seedN_log.csv`.

| Exact checkpoint path | Role / seed | Bytes | Modified UTC | SHA-256 | Training/evaluation linkage | F21 tensor check |
|---|---|---:|---|---|---|---|
| `dqn_vsl_stability_aware_model_seed21.pth` | final model / 21 | 86,685 | 2026-11-09 14:10:59.035 | `1e89df08ed24b5f65e199fb22852ba1241f9cb2f18249cd0ea8ee2847a60cdf8` | S-21 | Not verified |
| `dqn_vsl_stability_aware_checkpoint_seed21.pth` | resumable checkpoint / 21 | 86,929 | 2026-11-09 14:10:09.245 | `10782dd083ecc4d3f2de48ee5f6df4da8ffd4a912718f80d046afeec3bf3a2c6` | S-21 | Not verified |
| `dqn_vsl_stability_aware_model_seed42.pth` | final model / 42 | 86,685 | 2026-11-07 19:36:40.940 | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | S-42 | Not verified |
| `dqn_vsl_stability_aware_checkpoint_seed42.pth` | resumable checkpoint / 42 | 86,929 | 2026-11-07 19:36:01.415 | `5bd165f7627760a72c443989d28c8097b69eb997bd4e986e89235dd9d5e363ec` | S-42 | Not verified |
| `dqn_vsl_stability_aware_model_seed123.pth` | final model / 123 | 86,721 | 2026-11-10 08:12:19.269 | `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | S-123 | **F21 compatible** |
| `dqn_vsl_stability_aware_checkpoint_seed123.pth` | resumable checkpoint / 123 | 86,965 | 2026-11-10 08:11:42.072 | `c50b99bfbd190279aa122eb15bab0a0613caf5f5499be18b2ec0224d91914999` | S-123 | Not verified |

### 2.3 Adaptive-congestion DQN candidates

Source chain `A-n`: `DT_GM_DQN_adaptive_congestion_training_seedN.py` sets seed N and saves the named model/checkpoint; training log is `dqn_training_log_adaptive_congestion_seedN.csv`; matching evaluation source/log are `DT_GM_DQN_adaptive_congestion_evaluation_seedN.py` and `dqn_evaluation_adaptive_congestion_seedN_log.csv`.

| Exact checkpoint path | Role / seed | Bytes | Modified UTC | SHA-256 | Training/evaluation linkage | F21 tensor check |
|---|---|---:|---|---|---|---|
| `dqn_vsl_adaptive_congestion_model_seed21.pth` | final model / 21 | 86,829 | 2026-11-09 18:08:19.935 | `5076ecd779547e3f04d5fb2e4692d78a030ad0b724b2c41fb0b0272823ee9894` | A-21 | Not verified |
| `dqn_vsl_adaptive_congestion_checkpoint_seed21.pth` | resumable checkpoint / 21 | 87,073 | 2026-11-09 18:07:40.877 | `3356f1f66af00817210c7903111c14fe15f111870311eea8582ef732dd253da2` | A-21 | Not verified |
| `dqn_vsl_adaptive_congestion_model_seed42.pth` | final model / 42 | 86,829 | 2026-11-08 05:54:53.132 | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | A-42 | Not verified |
| `dqn_vsl_adaptive_congestion_checkpoint_seed42.pth` | resumable checkpoint / 42 | 87,073 | 2026-11-08 05:54:19.571 | `4a76840e72d9d2e3fcbb9d111a602d078e5239b30c438eb197d9779f16622b5d` | A-42 | Not verified |
| `dqn_vsl_adaptive_congestion_model_seed123.pth` | final model / 123 | 86,865 | 2026-11-10 13:27:46.869 | `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | A-123 | **F21 compatible** |
| `dqn_vsl_adaptive_congestion_checkpoint_seed123.pth` | resumable checkpoint / 123 | 87,109 | 2026-11-10 13:26:58.106 | `9fca7426452ac61c891825855d2aa26699c3098a9319bcd0f3aefd1d56a71bd9` | A-123 | Not verified |

### 2.4 Original DQN and related legacy artifacts

The first five entries are the principal reward-v2/source-linked candidates. The remaining entries are legacy/variant files with weaker, duplicate, or reward-mismatched provenance. They are included so they are not silently confused with the F12 candidate.

| Exact checkpoint path | Role / seed | Bytes | Modified UTC | SHA-256 | Source/log/evaluation relationship | F21 tensor check |
|---|---|---:|---|---|---|---|
| `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_vsl_reward_v2_model.pth` | reward-v2 final / 42 | 30,921 | 2026-11-20 11:51:14.140 | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | `DT_GM_workday_dynamic_flow.py`; prepared-run `dqn_training_reward_v2_log.csv`. No evaluation bound to this path/hash. | Not verified; Original was not approved in F21 |
| `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_vsl_training_seed42_checkpoint.pth` | resumable reward-v2 / 42 | 31,317 | 2026-11-20 11:47:43.318 | `b86786cb5ec776ecf55cd1270b45c7530db91520a4e791521cea1f46258a8a83` | Same prepared-run context; no tensor load or exact evaluation binding | Not verified |
| `dqn_vsl_reward_v2_model.pth` | reward-v2 final / source seed 42 | 30,921 | 2026-10-24 04:22:33.808 | `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` | `DT_GM_workday_dynamic_flow.py` saves this basename; root `dqn_training_reward_v2_log.csv` currently contains only a header. `DT_GM_DQN_evaluation_reward_v2.py` loads this basename and has `dqn_evaluation_reward_v2_log.csv`; no run-bound hash, and that log is partial. This is not the F12 prepared-run file (hash differs). | Not verified |
| `dqn_vsl_training_seed42_checkpoint.pth` | resumable original / 42 | 31,317 | 2026-10-24 04:21:20.340 | `eac27d03bce4cf37b23fb2e17cc81113321a7210ec0557750da7ef28ce4d9239` | `DT_GM_workday_dynamic_flow.py` uses this checkpoint basename; training log/run association is not complete | Not verified |
| `dqn_vsl_training_seed42_checkpoint_backup.pth` | duplicate resumable / 42 | 31,317 | 2026-10-24 04:21:20.340 | `eac27d03bce4cf37b23fb2e17cc81113321a7210ec0557750da7ef28ce4d9239` | Byte-identical hash to preceding checkpoint; same source-name association | Not verified |
| `dqn_vsl_training_seed42_model.pth` | legacy final / likely 42; source sets seed 42 | 31,137 | 2026-10-23 13:57:04.424 | `c7b3addd1abddc9c01819b97d6efcd424598022d10bd5ce648316fbb3b45e1cd` | `DT_GM_DQN_evaluation_backup.py` writes this name and logs `dqn_training_seed42_log.csv` (708 records/12 time blocks); evaluation scripts later name it, including Dataset-2 paths. Exact eval run/hash not pinned. | Not verified |
| `dqn_vsl_training_seed42_model_backup.pth` | duplicate legacy final / likely 42 | 31,137 | 2026-10-23 13:57:04.424 | `c7b3addd1abddc9c01819b97d6efcd424598022d10bd5ce648316fbb3b45e1cd` | Same hash as preceding model | Not verified |
| `dqn_vsl_training_seed42_model_before_reward_change.pth` | older reward variant / seed not conclusively linked | 31,317 | 2026-09-26 16:55:33.331 | `16ee9a24fa7c0c1a134590b972079a1b4d8cd313b8a01b93c08204999e92d48b` | Nearby before-reward-change source/log artifacts exist; no unambiguous exact save provenance established | Not verified |
| `dqn_vsl_reward_v3_model_fresh_seed42.pth` | reward-v3 final / 42 | 31,389 | 2026-11-03 08:48:00.283 | `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | `DT_GM_workday_dynamic_flow_before_formal_training.py`; `dqn_training_log_fresh_seed42.csv`; matching `DT_GM_DQN_evaluation_fresh_seed42.py` and `dqn_evaluation_fresh_seed42_log.csv` name it | Not verified; reward contract differs from reward-v2 candidate |
| `dqn_vsl_reward_v3_checkpoint_fresh_seed42.pth` | resumable reward-v3 / 42 | 31,569 | 2026-11-03 08:47:45.201 | `e1826a37177c1400d50630565915930f9bccbe44ec15398bad2d9742b6402c2c` | Same fresh seed-42 training source/log | Not verified |
| `dqn_vsl_reward_v3_model.pth` | reward-v3 legacy final / training seed unknown | 30,921 | 2026-10-27 03:42:09.829 | `0e81bad254f3d73afc0223d57c31296130ed5c4ba9ab05ecd0505281595d4124` | `DT_GM_DQN_evaluation.py` names it as evaluation input; no exact training save/log provenance found | Not verified |
| `dqn_vsl_reward_v3_model_backup.pth` | duplicate reward-v3 legacy / seed unknown | 30,921 | 2026-10-27 03:42:09.829 | `0e81bad254f3d73afc0223d57c31296130ed5c4ba9ab05ecd0505281595d4124` | Same hash as preceding model | Not verified |
| `dqn_vsl_reward_v3_checkpoint.pth` | reward-v3 checkpoint / seed unknown | 31,101 | 2026-10-27 03:41:31.628 | `596f6898d9f218e659ba4af977ecf22043c175abf2cac51b905ff90c75ad925c` | `DT_GM_DQN_evaluation.py` references this basename for checkpoint continuation; no complete linked training record | Not verified |
| `dqn_vsl_reward_v3_checkpoint_backup.pth` | duplicate reward-v3 checkpoint / seed unknown | 31,101 | 2026-10-27 03:41:31.628 | `596f6898d9f218e659ba4af977ecf22043c175abf2cac51b905ff90c75ad925c` | Same hash as preceding checkpoint | Not verified |
| `dqn_vsl_checkpoint.pth` | generic legacy resumable checkpoint / seed uncertain | 30,677 | 2026-09-25 17:34:41.585 | `f7314918905ff45d1f88020ee531c012a639af3422ecd2488d17c559b1f694bd` | Multiple pre-seed/pre-final source variants save/load this generic name; not uniquely attributable to one run | Not verified |
| `dqn_vsl_model.pth` | generic legacy final / seed uncertain | 30,497 | 2026-09-25 17:20:01.640 | `2f1a4730f6c37f1b83bfa0a64d8ab3486fab3c9d34334be6eca2a74ca4a80558` | Multiple older scripts save this generic name; `train_dqn.py`/`evaluate_dqn.py` also use it, but no exact candidate training log mapping is established | Not verified |
| `dqn_vsl_stable_model_seed42.pth` | older “stable” variant / 42 | 86,361 | 2026-11-07 17:29:36.597 | `07126c9d8796ee60734529293dc32dafe53c21b0dbe64cc430757c3bde7e77e1` | `DT_GM_DQN_stable_training_seed42.py` and `DT_GM_DQN_stable_evaluation_seed42.py`; log naming overlaps Improved-seed42 artifacts. Distinct legacy `stable` contract; not interchangeable with registered Stability-aware family without approval. | Not verified |
| `dqn_vsl_stable_checkpoint_seed42.pth` | older “stable” resumable / 42 | 86,541 | 2026-11-07 17:29:01.532 | `73797180fa4d6d4cc5277f2566fc970f418aecf3608499f898eab49dd282b531` | Same legacy stable source; no distinct clean training/evaluation provenance | Not verified |

### Other discovered checkpoint files not assigned to these four families

`dqn_vsl_batch_model_seed{21,42,123}.pth` and `dqn_vsl_batch_checkpoint_seed{21,42,123}.pth` (six files) are emitted by `DT_GM_DQN_batch_training_seedN.py` and evaluated by `DT_GM_DQN_evaluation_batch_seedN.py`. They belong to a separate batch-DQN experiment and are not silently mapped to Original or another target family.

## 3. Training evidence by family and seed

Training CSVs contain decision records, not episode identifiers, and no wall-clock duration or loss field. “Mean reward” below is the arithmetic mean of the recorded training `reward` rows. It is training-only and must not be reported as evaluation performance. Action counts are grouped by logged VSL km/h.

| Family / seed | Training log | Records / time blocks | Mean / final logged reward | Final epsilon / buffer | Training action counts (60 / 80 / 100 / 120) | Completion evidence |
|---|---|---:|---|---|---|---|
| Original reward-v2 / 42 F12 run | prepared-run `dqn_training_reward_v2_log.csv` | 1,416 / 24×59 | 0.4137 / 0.6595 | 0.05 / 1,416 | 72 / 190 / 842 / 312 | Final model exists seconds after log update; source has end save; 24 groups consistent with plan; no run exit record |
| Original project-root reward-v2 / 42 | root `dqn_training_reward_v2_log.csv` | header only / 0 | Not available | Not available | Not available | Cannot establish training evidence from this log |
| Original legacy `training_seed42_model` / likely 42 | `dqn_training_seed42_log.csv` | 708 / 12 blocks | 0.6153 / 0.2986 | 0.0499 / 708 | 63 / 49 / 155 / 441 | 12 time blocks; incomplete/uncertain against 24-hour plans; end status not recorded |
| Original reward-v3 fresh / 42 | `dqn_training_log_fresh_seed42.csv` | 1,392 / 24×58 | 0.4034 / 0.7482 | 0.0499 / 1,392 | 75 / 212 / 735 / 370 | Matching final model/checkpoint timestamps and 24 groups support final save; no process exit record |
| Improved / 21 | `dqn_training_log_improved_seed21.csv` | 1,392 / 24×58 | 0.3814 / 0.7525 | 0.2562 / 1,392 | 201 / 232 / 706 / 253 | Script, 24 blocks, model/checkpoint files present; no exit trace |
| Improved / 42 | `dqn_training_log_improved_seed42.csv` | 2,784 / 48×58 | 0.3818 / 0.7225 (last row) | 0.2562 / 1,392 | 404 / 462 / 1,458 / 460 | CSV appears to contain two concatenated 24-block runs; candidate's unique run cannot be isolated. `dqn_training_log_improved_seed42_clean.csv` has 1,392 rows but its provenance is not established by the training source |
| Improved / 123 | `dqn_training_log_improved_seed123.csv` | 1,392 / 24×58 | 0.3762 / 0.7342 | 0.2562 / 1,392 | 178 / 215 / 629 / 370 | Matching model file follows log by seconds; source has end save and 24 blocks; no exit trace |
| Stability-aware / 21 | `dqn_training_log_stability_aware_seed21.csv` | 1,392 / 24×58 | 0.7090 / 0.9052 | 0.2562 / 1,392 | 201 / 298 / 658 / 235 | 24 blocks and source-linked output; no exit trace |
| Stability-aware / 42 | `dqn_training_log_stability_aware_seed42.csv` | 1,392 / 24×58 | 0.7094 / 0.8300 | 0.2562 / 1,392 | 202 / 258 / 726 / 206 | 24 blocks and source-linked output; no exit trace |
| Stability-aware / 123 | `dqn_training_log_stability_aware_seed123.csv` | 1,392 / 24×58 | 0.7146 / 0.9028 | 0.2562 / 1,392 | 178 / 261 / 713 / 240 | Matching model file follows log by seconds; source has end save and 24 blocks; no exit trace |
| Adaptive-congestion / 21 | `dqn_training_log_adaptive_congestion_seed21.csv` | 1,392 / 24×58 | 0.7016 / 0.9183 | 0.2562 / 1,392 | 201 / 276 / 657 / 258 | 24 blocks and source-linked output; no exit trace |
| Adaptive-congestion / 42 | `dqn_training_log_adaptive_congestion_seed42.csv` | 1,392 / 24×58 | 0.7075 / 0.8423 | 0.2562 / 1,392 | 202 / 251 / 706 / 233 | 24 blocks and source-linked output; no exit trace |
| Adaptive-congestion / 123 | `dqn_training_log_adaptive_congestion_seed123.csv` | 1,392 / 24×58 | 0.7082 / 0.9137 | 0.2562 / 1,392 | 194 / 228 / 718 / 252 | Matching model file follows log by seconds; source has end save and 24 blocks; no exit trace |

The three modern families share training frameworks but their reward/state contracts are not all identical. Improved uses reward-v2; Stability-aware and Adaptive use stability-aware reward, and Adaptive has a distinct max-halting state feature. Training rewards are therefore not pooled or ranked across families. Even within a family, these summaries describe different stochastic training runs, not controlled model evaluations.

## 4. Evaluation evidence by candidate seed

The candidate-specific seed-21/42/123 evaluation scripts explicitly set the matching model basename and write the matching evaluation CSV. They use the Scenario-II SUMO config and a fixed SUMO seed 28815 in the sources reviewed. The CSVs contain 24 hour-local time-reset groups (1,392 rows × 58 decisions per group) for the Improved/Stability-aware/Adaptive cases. This is consistent with the 24-hour source loop, but there is no saved process exit, final-time record, input hash manifest, or checkpoint hash in the CSV. Therefore, **24 completed sessions and exact checkpoint bytes loaded are not independently proven**.

Values below are arithmetic means of existing log rows only. They are descriptive; absent a run-bound manifest they do not establish a fair final cross-seed comparison. VSL entries are counts among logged decisions.

| Family / seed | Existing evaluation log | Rows / reset groups | Mean speed (km/h) | Mean vehicles | Mean logged reward | VSL counts (60 / 80 / 100 / 120) | Link/completeness |
|---|---|---:|---:|---:|---:|---|---|
| Improved / 21 | `dqn_evaluation_improved_seed21_log.csv` | 1,392 / 24 | 91.2022 | 8.1868 | 0.4606 | 0 / 0 / 1,392 / 0 | Script names seed-21 model; no hash/exit record |
| Improved / 42 | `dqn_evaluation_improved_seed42_log.csv` | 1,392 / 24 | 91.5769 | 8.1569 | 0.4573 | 0 / 0 / 1,353 / 39 | Script names seed-42 model; no hash/exit record |
| Improved / 123 | `dqn_evaluation_improved_seed123_log.csv` | 1,392 / 24 | 94.4514 | 7.3968 | 0.4120 | 0 / 302 / 500 / 590 | Script names seed-123 model; F21 verified that file's tensors, but this CSV does not record the hash or exit status |
| Stability-aware / 21 | `dqn_evaluation_stability_aware_seed21_log.csv` | 1,392 / 24 | 90.8278 | 8.1885 | 0.7889 | 0 / 39 / 1,353 / 0 | Script names seed-21 model; no hash/exit record |
| Stability-aware / 42 | `dqn_evaluation_stability_aware_seed42_log.csv` | 1,392 / 24 | 91.5769 | 8.1569 | 0.7869 | 0 / 0 / 1,353 / 39 | Script names seed-42 model; no hash/exit record |
| Stability-aware / 123 | `dqn_evaluation_stability_aware_seed123_log.csv` | 1,392 / 24 | 91.3351 | 8.1183 | 0.7914 | 0 / 0 / 1,392 / 0 | Script names seed-123 model; F21 verified that file's tensors, but this CSV does not record the hash or exit status |
| Adaptive-congestion / 21 | `dqn_evaluation_adaptive_congestion_seed21_log.csv` | 1,392 / 24 | 91.2022 | 8.1868 | 0.7927 | 0 / 0 / 1,392 / 0 | Script names seed-21 model; no hash/exit record |
| Adaptive-congestion / 42 | `dqn_evaluation_adaptive_congestion_seed42_log.csv` | 1,392 / 24 | 91.2251 | 8.1580 | 0.7934 | 0 / 0 / 1,392 / 0 | Script names seed-42 model; no hash/exit record |
| Adaptive-congestion / 123 | `dqn_evaluation_adaptive_congestion_seed123_log.csv` | 1,392 / 24 | 90.5773 | 8.2752 | 0 / 73 / 1,319 / 0 | Script names seed-123 model; F21 verified that file's tensors, but this CSV does not record the hash or exit status |

### Original DQN evaluation files

- `dqn_evaluation_reward_v2_log.csv`: 1,418 rows, mean logged speed 91.2339 km/h, mean vehicles 8.3592, mean reward 0.4575, action VSL 100 for all rows. It has 24 hour-local groups, but 23 groups have 60 rows and one has 38; the final logged local time is 2,280.25 seconds. It is partial/truncated relative to the 24-hour plan. `DT_GM_DQN_evaluation_reward_v2.py` names `dqn_vsl_reward_v2_model.pth`, which points to the root file under the project working directory, not the F12 prepared-run file. The log contains no checkpoint hash. It cannot be attributed to the F12 candidate.
- `dqn_evaluation_fresh_seed42_log.csv`: 1,416 rows, 24 reset groups, mean speed 91.3992 km/h, mean vehicles 8.1123, mean logged reward 0.4605, action VSL 100 throughout. The fresh reward-v3 evaluation source explicitly names `dqn_vsl_reward_v3_model_fresh_seed42.pth`; link is source/log-based, not hash-bound. The log pattern is consistent with a complete set of hourly sessions, but no exit record or run manifest proves successful completion.
- `dqn_evaluation_seed42_log.csv`: 3,664 rows and 63 local-time reset groups, mean speed 90.8219 km/h, mean vehicles 6.8974, mean reward 0.5110, VSL 100:3,658 and 120:6. This is not a single clean 24-hour run and is not used to compare candidates.
- Dataset-2 logs also exist for Original-like models, but they are outside the intended evaluation dataset/configuration and are not suitable evidence for the final Scenario-II comparison. `original_dqn_seed_summary.csv` includes seed 21/42/123 rows, but corresponding Original seed-21 and seed-123 checkpoint files are not established by this inventory; those summary labels are not enough to assign checkpoint provenance.

## 5. Fair comparison and evidence quality

- **Within-family training:** the CSVs provide logged reward, epsilon, action, and replay-buffer summaries. They do not provide loss or wall-clock duration. Record counts and time resets suggest planned hourly runs but do not prove normal termination. Improved seed-42 has a concatenated 48-block log; its individual run is ambiguous.
- **Within-family evaluation:** the seed-labeled outputs provide descriptive means and action counts. Scripts point to matching filenames, but logs do not pin checkpoint hashes or record full input hashes. The 24 time-reset groups are evidence of 24 hourly chunks, not proof of 24 completed SUMO processes or final cleanup.
- **Cross-family reward:** Improved/Original reward-v2 and Stability/Adaptive stability-aware contracts differ. Raw evaluation rewards across these families must not be compared as if they shared one objective. Rewards are omitted from any winner recommendation.
- **Cross-seed fairness:** the model training seeds differ by design, while sources use a common SUMO seed 28815 for the examined seed-specific evaluation scripts. No run manifest proves the exact same flow/network/config bytes were used across all those historical sessions. The Original log is partial/mismatched, so there is no complete four-family seed-matched evidence set.
- **Training versus evaluation:** higher or lower training reward, epsilon, or training action distribution is not evidence of better traffic performance. Evaluation metrics are descriptive legacy log summaries and are not treated as a validated benchmark.
- **F21:** only the exact Improved/Stability-aware/Adaptive seed-123 *final model* files were safely loaded and passed strict tensor compatibility. No other file in this inventory has that status. Original was explicitly not loaded in F21.

## 6. Family recommendations for owner review

| Family | Strongest evidence-backed candidate to consider | Confidence | Why / uncertainty |
|---|---|---|---|
| Original DQN | F12 prepared-run reward-v2 candidate, seed 42: `..._3b82da.../simulation_outputs/dqn_vsl_reward_v2_model.pth`, SHA-256 `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Low-to-moderate | Strongest current reward-v2 training-log association (1,416 records/24 blocks) and explicit seed-42 source. It has no candidate-bound evaluation and no F21 tensor verification. Root reward-v2 and reward-v3 variants are different artifacts/contracts. No Original seed-21/123 candidate is established. |
| Improved DQN | Seed-123 final model `dqn_vsl_improved_model_seed123.pth`, SHA-256 `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Moderate | F21 strict tensor compatibility passed; corresponding training/evaluation sources and logs exist. Other seed candidates also exist. Evaluation lacks run-bound hash/completion manifest; seed-42 training log is ambiguous. Recommendation is based on strongest verification evidence, not a declaration of best performance. |
| Stability-aware DQN | Seed-123 final model `dqn_vsl_stability_aware_model_seed123.pth`, SHA-256 `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | Moderate | F21 strict tensor compatibility passed; matching training/evaluation script and logs exist. Seed-21/42 alternatives exist but were not tensor-checked. Evaluation lacks run-bound hash/completion manifest. |
| Adaptive-congestion DQN | Seed-123 final model `dqn_vsl_adaptive_congestion_model_seed123.pth`, SHA-256 `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | Moderate | F21 strict tensor compatibility passed; matching training/evaluation source and logs exist. Seed-21/42 alternatives exist but were not tensor-checked. Evaluation lacks run-bound hash/completion manifest. |

These are candidate recommendations to put before the owner, not automatic selections. No winner is declared from the row means: runs lack a run-bound manifest and complete recorded process status, and the Original candidate has no exact linked evaluation.

## 7. Owner decision table

| Family | Candidate to consider for final approval | Required owner decision | What must happen before suite use |
|---|---|---|---|
| Original DQN | Prepared-run reward-v2 seed-42 file above, or explicitly choose another Original variant | Confirm intended reward version and approve/reject this exact path/hash. Decide whether seed 42 is acceptable; do not infer seed 21/123 from summary rows. | Separate authorized F21-style safe tensor verification; ideally obtain evaluation evidence bound to this exact file and approved demand/configuration. |
| Improved DQN | Seed-123 compatible model, or choose seed 21/42 alternative | Approve one seed/path/hash; confirm seed-42's concatenated log issue does not drive an unintended choice. | If choosing seed21/42, safe tensor verification; require common-input evaluation manifests for final comparison. |
| Stability-aware DQN | Seed-123 compatible model, or choose seed 21/42 alternative | Approve one seed/path/hash and its training-seed policy. | If choosing seed21/42, safe tensor verification; require common-input evaluation manifests. |
| Adaptive-congestion DQN | Seed-123 compatible model, or choose seed 21/42 alternative | Approve one seed/path/hash and its training-seed policy. | If choosing seed21/42, safe tensor verification; require common-input evaluation manifests. |

## Evidence paths reviewed

- Checkpoint inventory: all project `.pth`/`.pt` paths, including the prepared-run Original reward-v2 directory.
- Family training: `DT_GM_DQN_improved_training_seed{21,42,123}.py`, `DT_GM_DQN_stability_aware_training_seed{21,42,123}.py`, `DT_GM_DQN_adaptive_congestion_training_seed{21,42,123}.py`; their matching `dqn_training_log_*_seed*.csv` files.
- Original training/evaluation variants: `DT_GM_workday_dynamic_flow.py`, `DT_GM_workday_dynamic_flow_before_formal_training.py`, `DT_GM_DQN_evaluation_backup.py`, `DT_GM_DQN_evaluation_reward_v2.py`, `DT_GM_DQN_evaluation_fresh_seed42.py`; corresponding logs named in the report.
- Seed-specific evaluation sources/logs for the three modern families, plus Original reward-v2/fresh-seed42 and older evaluation logs.
- Summary artifacts including `original_dqn_seed_summary.csv`, `improved_dqn_three_seed_summary.csv`, `master_dqn_results.csv`, `master_dqn_seed_summary.csv`, and matched seed-42 CSVs. These are not treated as checkpoint-provenance records where they lack a path/hash link.
- F21 tensor-verification report and the active registry were read to establish the limited compatibility status and unchanged null assignments.

## Final conclusion

There are credible, owner-reviewable candidates in all four families, but only the three seed-123 modern-family final models have verified tensor compatibility. Original candidate provenance/evaluation is weaker, and the historical evaluation logs do not provide checkpoint hashes or definitive successful-completion evidence. No automatic seed choice or winner is justified. Before final eight-controller use, the owner must approve one exact path/hash per family; any newly selected file must pass safe family-specific tensor verification, and final comparative evaluation should bind checkpoint hashes and common demand/configuration provenance in its run manifest.

No checkpoint was loaded or deserialized for this task. No training, evaluation, SUMO, TraCI, duarouter, tests, simulation, or pipeline was run. No checkpoint, script, log, registry, manifest, model, or historical artifact was modified. Only this requested report was created.

