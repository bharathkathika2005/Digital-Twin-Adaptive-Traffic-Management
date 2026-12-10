# F12 — Read-Only DQN Checkpoint Selection Audit

**Project:** `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`  
**Verdict:** **Candidates identified; explicit seed selection and tensor verification remain required.**

## Executive summary

Source and artifact provenance support one strong *candidate inference model* per family: the final `*_model_seed123.pth` produced by the corresponding family training script, plus the isolated generic reward-v2 run model for Original DQN. These are recommendations for owner review, not registry assignments. Seed 123 is used as a consistent, provenance-based recommendation because those family scripts explicitly save the named final model, each has a corresponding training log, and these are the most recently modified family model artifacts. This is not a claim that seed 123 has better performance. Multiple seed models exist for each of the three newer families, and no project policy chooses a seed; approval is required before any registry selection.

No checkpoint was deserialized. Model tensor names/shapes below are derived from the agent source architecture only. The files’ actual keys/tensors, and therefore tensor-level compatibility, remain unverified.

## Controller contracts

| Family | State, exact order and normalization | Network | Actions | Reward contract | Agent/training behavior |
|---|---|---|---|---|---|
| Original DQN | `[vehicle_count/10, mean_speed_kmh/120]` | 2 → 32 → 32 → 4 | Indices 0–3 map to 60, 80, 100, 120 km/h | `reward_v2`: source uses target speed 90 km/h and congestion penalty `min(vehicle_count/10,1)`; reward `1 - speed_error - 0.7*congestion_penalty` | `DQNAgent` in `dqn_agent.py`; epsilon-greedy during training; inference adapter is greedy with epsilon 0. |
| Improved DQN | `[vehicle_count/10, mean_speed_kmh/120, occupancy_raw/100, average_halting/10]` | 4 → 64 → 64 → 4 | Same four speeds | `reward_v2` | `dqn_agent_improved.py`; Double DQN target selection; family training scripts seed 21/42/123. |
| Stability-Aware DQN | Same four features/order as Improved | 4 → 64 → 64 → 4 | Same four speeds | `stability_aware`: speed error, congestion, speed-stability, VSL-change and VSL/congestion terms; weights in source are 0.35, 0.45, 0.15, 0.15 and 0.20 respectively | `dqn_agent_stability_aware.py`; separate family-specific training scripts. |
| Adaptive Congestion DQN | `[vehicle_count/23, mean_speed_kmh/120, occupancy_raw/0.1391, maximum_halting/10]` | 4 → 64 → 64 → 4 | Same four speeds | `stability_aware` | `dqn_agent_adaptive_congestion.py`; maximum, not average, halting is used in state. |

All networks are `nn.Sequential` MLPs with Linear/ReLU hidden layers and a final Linear layer named `network` in the agent classes. Expected state-dictionary keys are `network.0.weight/bias`, `network.2.weight/bias`, and `network.4.weight/bias`. Source-implied shapes are Original `(32,2),(32,32),(4,32)` and 4-input families `(64,4),(64,64),(4,64)`, with corresponding bias lengths 32/32/4 or 64/64/4. This is an architectural expectation, not an observation of the files.

The inference adapters in `dqn_evaluation_controllers.py` do not instantiate training agents. They set epsilon to zero and greedily select `argmax`. The verified-policy loader expects wrapper fields `model_state_dict`, `target_model_state_dict`, `optimizer_state_dict`, `epsilon`, `train_steps`; `buffer_size` is optional. Training scripts save periodic resumable checkpoints with `buffer_size`; final `*_model*` outputs omit `buffer_size` but retain the other wrapper fields. This format is source-derived only; no serialized wrapper was inspected.

## Recommended candidates

| Family | Recommendation | SHA-256 | Evidence and remaining uncertainty |
|---|---|---|---|
| Original DQN | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | `DT_GM_workday_dynamic_flow.py` specifies this final model output, uses `SEED=42`, state size 2/action size 4 and `dqn_agent.py`; same artifact directory has matching reward-v2 training log and resumable checkpoint. Training script requests 24 hourly sessions. Log has 1,416 data rows and ends at epsilon 0.05; the preserved run directory identifies the prepared generic-dataset run. Serialized tensor compatibility remains unknown. |
| Improved DQN | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_model_seed123.pth` | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | `DT_GM_DQN_improved_training_seed123.py` explicitly saves this final model, sets seed 123, uses the improved 4-state/64×64 agent and writes `dqn_training_log_improved_seed123.csv` (1,392 rows). The save statement follows the 24-hour loop, but source allows an early dataset-exhaustion break; the log alone does not prove 24 sessions. Tensor-level check remains required. |
| Stability-Aware DQN | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed123.pth` | `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | `DT_GM_DQN_stability_aware_training_seed123.py` explicitly saves this model and matching log (1,392 rows); uses the stability-aware agent and reward formula. The source loop permits early dataset exhaustion. Tensor-level check remains required. |
| Adaptive Congestion DQN | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_model_seed123.pth` | `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | `DT_GM_DQN_adaptive_congestion_training_seed123.py` explicitly saves this model and matching log (1,392 rows); source uses the adaptive state with maximum halting and stability-aware reward. The source loop permits early dataset exhaustion. Tensor-level check remains required. |

**Approval:** The paths above are candidate recommendations only. The active `evaluation_controller_registry.json` has null `checkpoint_path` and `checkpoint_sha256` for every family. The owner must approve each family/seed assignment before registry changes, and the explicitly authorized verified-policy phase must then validate wrappers and tensor dimensions before any SUMO process can start.

## Candidate inventory

Sizes and UTC modification times are filesystem observations. SHA-256 values were calculated directly from file bytes. Candidate classification is based on explicit source save targets, training scripts/logs and artifact co-location where available; no filename-only assignment is treated as proof.

### Original DQN / generic and reward-version candidates

| Exact absolute path | Bytes | Modified UTC | SHA-256 | Static association |
|---|---:|---|---|---|
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` | 30,921 | 2026-11-20 11:51:14 | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Original reward-v2 final model; exact source output name and matching run log. **Compatibility supported by metadata; tensor check pending.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_training_seed42_checkpoint.pth` | 31,317 | 2026-11-20 11:47:43 | `b86786cb5ec776ecf55cd1270b45c7530db91520a4e791521cea1f46258a8a83` | Original reward-v2 periodic/resumable checkpoint; same artifact run. Not preferred over final model for inference. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_checkpoint.pth` | 30,677 | 2026-09-25 17:34:41 | `f7314918905ff45d1f88020ee531c012a639af3422ecd2488d17c559b1f694bd` | Legacy generic DQN; no exact family training provenance/seed established. **Possible — insufficient evidence.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_model.pth` | 30,497 | 2026-09-25 17:20:01 | `2f1a4730f6c37f1b83bfa0a64d8ab3486fab3c9d34334be6eca2a74ca4a80558` | Legacy generic model; family/reward provenance not established. **Possible — insufficient evidence.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v2_model.pth` | 30,921 | 2026-10-24 04:22:33 | `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` | Script uses this output name, but current root-level associated reward-v2 log is header-only; provenance to the completed run is weaker than the prepared-run artifact. **Possible — insufficient evidence.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v3_checkpoint.pth` | 31,101 | 2026-10-27 03:41:31 | `596f6898d9f218e659ba4af977ecf22043c175abf2cac51b905ff90c75ad925c` | Reward-v3 variant; not the registry’s reward-v2 contract. **Incompatible contract.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v3_checkpoint_backup.pth` | 31,101 | 2026-10-27 03:41:31 | `596f6898d9f218e659ba4af977ecf22043c175abf2cac51b905ff90c75ad925c` | Byte-identical backup of reward-v3 checkpoint; not reward-v2. **Incompatible contract.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v3_checkpoint_fresh_seed42.pth` | 31,569 | 2026-11-03 08:47:45 | `e1826a37177c1400d50630565915930f9bccbe44ec15398bad2d9742b6402c2c` | Reward-v3 fresh seed-42 checkpoint; not reward-v2. **Incompatible contract.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v3_model.pth` | 30,921 | 2026-10-27 03:42:09 | `0e81bad254f3d73afc0223d57c31296130ed5c4ba9ab05ecd0505281595d4124` | Reward-v3 final model; not reward-v2. **Incompatible contract.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v3_model_backup.pth` | 30,921 | 2026-10-27 03:42:09 | `0e81bad254f3d73afc0223d57c31296130ed5c4ba9ab05ecd0505281595d4124` | Byte-identical reward-v3 backup; not reward-v2. **Incompatible contract.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v3_model_fresh_seed42.pth` | 31,389 | 2026-11-03 08:48:00 | `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | Reward-v3 final model; not reward-v2. **Incompatible contract.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_training_seed42_checkpoint.pth` | 31,317 | 2026-10-24 04:21:20 | `eac27d03bce4cf37b23fb2e17cc81113321a7210ec0557750da7ef28ce4d9239` | Generic reward-v2 periodic checkpoint referenced by `DT_GM_workday_dynamic_flow.py`; log at project root has 708 rows, while the 24-hour prepared-run log is in a distinct directory. **Possible — run provenance differs.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_training_seed42_checkpoint_backup.pth` | 31,317 | 2026-10-24 04:21:20 | `eac27d03bce4cf37b23fb2e17cc81113321a7210ec0557750da7ef28ce4d9239` | Byte-identical backup of generic periodic checkpoint. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_training_seed42_model.pth` | 31,137 | 2026-10-23 13:57:04 | `c7b3addd1abddc9c01819b97d6efcd424598022d10bd5ce648316fbb3b45e1cd` | Legacy generic model; source save target for the active reward-v2 script is instead `dqn_vsl_reward_v2_model.pth`. **Possible — insufficient evidence.** |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_training_seed42_model_backup.pth` | 31,137 | 2026-10-23 13:57:04 | `c7b3addd1abddc9c01819b97d6efcd424598022d10bd5ce648316fbb3b45e1cd` | Byte-identical backup of legacy generic model. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_training_seed42_model_before_reward_change.pth` | 31,317 | 2026-09-26 16:55:33 | `16ee9a24fa7c0c1a134590b972079a1b4d8cd313b8a01b93c08204999e92d48b` | Explicitly pre-reward-change artifact; **incompatible with reward-v2 selection absent contrary evidence.** |

### Improved DQN candidates

| Exact absolute path | Bytes | Modified UTC | SHA-256 | Source/log mapping |
|---|---:|---|---|---|
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_checkpoint_seed123.pth` | 86,649 | 2026-11-08 18:13:37 | `27a5bf2b4eaf84519f4f32c14c99e1cd42a9e6880bab5eda323d9233d0ee3987` | `DT_GM_DQN_improved_training_seed123.py`; matching log `dqn_training_log_improved_seed123.csv`; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_checkpoint_seed21.pth` | 86,613 | 2026-11-08 16:10:03 | `d600cd91093f0d2a15a83fab9202170393ff2fbd4fd1ddc5882c0f3af03e99d3` | Seed-21 improved training script/log; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_checkpoint_seed42.pth` | 86,613 | 2026-11-07 13:39:55 | `2bb16f530c26d43e2b817ffdfea0ad8639c658b47df34b00cada304c0e415edf` | Seed-42 improved training script/log; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_model_seed123.pth` | 86,469 | 2026-11-08 18:14:13 | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Final output target of seed-123 improved script; matching training log. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_model_seed21.pth` | 86,433 | 2026-11-08 16:10:39 | `90c9a438e465ed32fb439fc30e7d5785c8737f065a0ea9c772ca4ccd617b05b5` | Final output target of seed-21 improved script; matching training log. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_model_seed42.pth` | 86,433 | 2026-11-07 13:40:19 | `b856958d73c6e4f94a7489ff6404ea8d5fe76027aad94356652a2224cc55fe24` | Final output target of seed-42 improved script; matching training log. |

### Stability-Aware DQN candidates

| Exact absolute path | Bytes | Modified UTC | SHA-256 | Source/log mapping |
|---|---:|---|---|---|
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_checkpoint_seed123.pth` | 86,965 | 2026-11-10 08:11:42 | `c50b99bfbd190279aa122eb15bab0a0613caf5f5499be18b2ec0224d91914999` | Seed-123 stability-aware training script/log; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_checkpoint_seed21.pth` | 86,929 | 2026-11-09 14:10:09 | `10782dd083ecc4d3f2de48ee5f6df4da8ffd4a912718f80d046afeec3bf3a2c6` | Seed-21 stability-aware training script/log; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_checkpoint_seed42.pth` | 86,929 | 2026-11-07 19:36:01 | `5bd165f7627760a72c443989d28c8097b69eb997bd4e986e89235dd9d5e363ec` | Seed-42 stability-aware training script/log; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed123.pth` | 86,721 | 2026-11-10 08:12:19 | `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | Final output target of seed-123 stability-aware script; matching log. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed21.pth` | 86,685 | 2026-11-09 14:10:59 | `1e89df08ed24b5f65e199fb22852ba1241f9cb2f18249cd0ea8ee2847a60cdf8` | Final output target of seed-21 stability-aware script; matching log. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed42.pth` | 86,685 | 2026-11-07 19:36:40 | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | Final output target of seed-42 stability-aware script; matching log. |

### Adaptive Congestion DQN candidates

| Exact absolute path | Bytes | Modified UTC | SHA-256 | Source/log mapping |
|---|---:|---|---|---|
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_checkpoint_seed123.pth` | 87,109 | 2026-11-10 13:26:58 | `9fca7426452ac61c891825855d2aa26699c3098a9319bcd0f3aefd1d56a71bd9` | Seed-123 adaptive training script/log; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_checkpoint_seed21.pth` | 87,073 | 2026-11-09 18:07:40 | `3356f1f66af00817210c7903111c14fe15f111870311eea8582ef732dd253da2` | Seed-21 adaptive training script/log; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_checkpoint_seed42.pth` | 87,073 | 2026-11-08 05:54:19 | `4a76840e72d9d2e3fcbb9d111a602d078e5239b30c438eb197d9779f16622b5d` | Seed-42 adaptive training script/log; resumable. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_model_seed123.pth` | 86,865 | 2026-11-10 13:27:46 | `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | Final output target of seed-123 adaptive script; matching log. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_model_seed21.pth` | 86,829 | 2026-11-09 18:08:19 | `5076ecd779547e3f04d5fb2e4692d78a030ad0b724b2c41fb0b0272823ee9894` | Final output target of seed-21 adaptive script; matching log. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_model_seed42.pth` | 86,829 | 2026-11-08 05:54:53 | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | Final output target of seed-42 adaptive script; matching log. |

### Batch and “stable” family-named but not selected candidates

| Exact absolute path | Bytes | Modified UTC | SHA-256 | Assessment |
|---|---:|---|---|---|
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_batch_checkpoint_seed123.pth` | 31,245 | 2026-11-04 17:21:29 | `f74c6ac2af11873debe0e14a92aee816a27db1e33d4ab292daba60d9094e5b5f` | Batch training branch; no direct assignment to one of four current family contracts. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_batch_checkpoint_seed21.pth` | 31,209 | 2026-11-04 05:56:19 | `2e13334ca9ffe6ed5a774f90a41db2720f095ccabaa3c788c66e0f3d39264038` | Batch branch checkpoint. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_batch_checkpoint_seed42.pth` | 31,209 | 2026-11-03 17:45:23 | `1a9117b34a28ec1cf48a66e1c6ac826b1cf615a0b2635d3ef4b4d5d2a52f37d9` | Batch branch checkpoint. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_batch_model_seed123.pth` | 31,065 | 2026-11-04 17:21:46 | `0d1fe776b71a77cc22515d0357f21b431a45c9188f8bb58273f21b2d2b863354` | Batch branch final model. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_batch_model_seed21.pth` | 31,029 | 2026-11-04 05:56:35 | `321ff39106d9f8ce4f0e3b8ddf81c3de5773989bd015667e90d06946b4a60ef8` | Batch branch final model. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_batch_model_seed42.pth` | 31,029 | 2026-11-03 17:45:40 | `6cbb1636b328b6b485efa7dfa5b6f2cf4786e8ae1b734c8af4697e574c2b8542` | Batch branch final model. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stable_checkpoint_seed42.pth` | 86,541 | 2026-11-07 17:29:01 | `73797180fa4d6d4cc5277f2566fc970f418aecf3608499f898eab49dd282b531` | `stable` script uses improved agent and the simpler reward-v2 formula; not the current stability-aware reward contract. |
| `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stable_model_seed42.pth` | 86,361 | 2026-11-07 17:29:36 | `07126c9d8796ee60734529293dc32dafe53c21b0dbe64cc430757c3bde7e77e1` | Final output of the same distinct `stable` branch; incompatible evidence for current stability-aware contract. |

## Training logs and completion evidence

The family-seed scripts explicitly set `SEED=21`, `42`, or `123`, use `hours=24`, write family/seed-specific logs, periodically save `*_checkpoint_seed*.pth`, and save `*_model_seed*.pth` after the loop. Corresponding family logs inspected had 1,392 rows for each of the seed-specific improved, stability-aware and adaptive logs; improved seed 42 also has a 2,784-row log and a one-run `clean` copy. Final log rows show buffer count 1,392 and epsilon `0.2562` for many family runs. This is evidence of logged decisions, not a definitive proof of 24 completed hours; the scripts may break early on dataset exhaustion. Seed-123 final model files were written shortly after their log files according to filesystem timestamps.

The generic reward-v2 prepared-run log contains 1,416 data rows, begins at simulation time 120.25, ends at 3600.25, and records epsilon 0.05. The corresponding script specifies 24 hours and logs completed training-hour messages, but the preserved log itself does not encode an explicit final completed-hour count. Its paired output model and checkpoint are the strongest Original DQN provenance pair, but model tensor compatibility remains unverified.

Training log names and seeds are not sufficient to prove that any model achieves better performance. No ranking among seeds was performed.

## Missing/ambiguous evidence and next action

1. **Original:** Owner should confirm that the prepared-run reward-v2 final model is the intended Original DQN checkpoint, rather than the root-level historical copy or another 2-state model. Then record explicit path and computed SHA-256 in the registry after approval.
2. **Improved:** Confirm which seed to use. The seed-123 final model has a direct script/log mapping; seeds 21 and 42 are also source-mapped candidates. If selecting seed 123, approve the exact path/hash above.
3. **Stability-Aware:** Confirm seed selection and distinguish the true `stability_aware` files from the separate `stable` branch, whose training script uses a different reward formula.
4. **Adaptive Congestion:** Confirm seed selection among 21/42/123; then approve the exact final model path/hash.
5. After those approvals, separately authorize the inference-policy verification phase. It must inspect wrapper keys and state-dictionary tensor names/shapes without changing the artifacts; do not start SUMO unless all four policies verify.

No checkpoint path or hash was written to `evaluation_controller_registry.json`.

## Sources inspected

- `evaluation_controller_registry.json`, `dqn_evaluation_controllers.py`.
- `dqn_agent.py`, `dqn_agent_improved.py`, `dqn_agent_stability_aware.py`, `dqn_agent_adaptive_congestion.py`.
- `DT_GM_workday_dynamic_flow.py` and family training sources `DT_GM_DQN_improved_training_seed{21,42,123}.py`, `DT_GM_DQN_stability_aware_training_seed{21,42,123}.py`, and `DT_GM_DQN_adaptive_congestion_training_seed{21,42,123}.py`.
- Batch and legacy `stable` training branches for candidate disambiguation.
- Matching `dqn_training_log_*` CSVs, including prepared-run `dqn_training_reward_v2_log.csv`.
- All 42 `.pth`/`.pt` files found recursively in the project, plus file sizes, modification timestamps, and SHA-256 hashes.

## Safety statement

This is static source/metadata and raw-file-hash inspection only. No `.pth`/`.pt` file was loaded or deserialized, no training/evaluation/SUMO/TraCI/pipeline or legacy simulation script was run, and the existing registry, checkpoints, logs and other project artifacts were not modified.
