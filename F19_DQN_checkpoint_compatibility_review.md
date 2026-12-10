# F19 — DQN Checkpoint Compatibility and Selection Review

**Scope:** Read-only source, metadata, log-reference, and file-hash review. Checkpoint contents were not deserialized. No checkpoint, model, registry, script, configuration, or historical artifact was modified.

## Executive summary

All four F12 candidate files exist at the specified paths. Their current SHA-256 values match the previously recorded values supplied for this review. The source-to-adapter comparison supports the intended family mapping for each candidate: state dimensions/features, four-action mapping, network layer dimensions, and inference behavior agree at source level.

This is **not tensor-level verification**. No checkpoint was opened with `torch.load`, `pickle`, or another deserializer, so actual wrapper keys, state-dictionary names/shapes/dtypes, and strict-load success are unknown. The production registry still has null checkpoint paths and hashes for all four families. Therefore, no candidate is active or approved, and the four DQN policies remain blocked from evaluation pending explicit selection and the framework's authorized safe policy-verification phase.

## A. Candidate provenance and file integrity

Current file existence, size, modification time, and SHA-256 were checked from filesystem metadata and byte hashing only. All current hashes match the F12 values.

| Family | Candidate (project-relative) | Exists | Size | Modified (UTC) | Current SHA-256 | F12 hash match |
|---|---|---:|---:|---|---|---|
| Original DQN | `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_vsl_reward_v2_model.pth` | Yes | 30,921 bytes | 2026-11-20 11:51:14.140 UTC | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Yes |
| Improved DQN | `dqn_vsl_improved_model_seed123.pth` | Yes | 86,469 bytes | 2026-11-08 18:14:13.164 UTC | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Yes |
| Stability-aware DQN | `dqn_vsl_stability_aware_model_seed123.pth` | Yes | 86,721 bytes | 2026-11-10 08:12:19.269 UTC | `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | Yes |
| Adaptive-congestion DQN | `dqn_vsl_adaptive_congestion_model_seed123.pth` | Yes | 86,865 bytes | 2026-11-10 13:27:46.869 UTC | `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | Yes |

### Provenance evidence and limits

- **Original:** `DT_GM_workday_dynamic_flow.py` sets training seed 42 and saves `dqn_vsl_reward_v2_model.pth`. F12 associated this candidate with that script, its reward-v2 training log, and the prepared-run `simulation_outputs` location. F12 reported 1,416 log data rows and epsilon reaching 0.05, but did not establish completion conclusively. The path and source/log association provide the best available provenance; the filename alone is not the basis for the association.
- **Improved:** `DT_GM_DQN_improved_training_seed123.py` sets seed 123 and saves the seed-123 model name. F12 associates it with `dqn_training_log_improved_seed123.csv` (1,392 data rows). The source includes a possible early dataset-exhaustion break, so the log row count does not independently prove the intended full training horizon completed.
- **Stability-aware:** `DT_GM_DQN_stability_aware_training_seed123.py` sets seed 123 and saves the corresponding stability-aware model. F12 associates it with `dqn_training_log_stability_aware_seed123.csv` (1,392 data rows); the source also permits early dataset-exhaustion termination.
- **Adaptive-congestion:** `DT_GM_DQN_adaptive_congestion_training_seed123.py` sets seed 123 and saves the corresponding adaptive model. F12 associates it with `dqn_training_log_adaptive_congestion_seed123.csv` (1,392 data rows); the source permits early dataset-exhaustion termination.
- These associations are supported by training-source save destinations, explicit seed settings, and the F12 training-log inventory. They are not cryptographic provenance embedded in the checkpoint files because checkpoint metadata was deliberately not read.
- F12 identified other seed-21/seed-42 candidates for the improved, stability-aware, and adaptive families, with different hashes. There is therefore no unique seed choice implied by the repository. F12 also recorded other original-family artifacts, including alternatives with weaker or incompatible provenance. Those are not substituted here.
- The four candidates in this table are distinct files with distinct hashes. This review does not establish that no other candidate exists elsewhere in the repository, nor does it assign any alternative candidate.

## B. Source-derived controller contracts

All four adapters use the four action indices `0, 1, 2, 3` mapped in order to `60, 80, 100, 120` km/h. The adapters use epsilon `0.0` for inference and select the maximum-scoring action; they do not train or update weights. Their state construction uses the family-specific observation fields and normalization below.

| Family | State dimension and ordered state features | Action dimension / meaning | Policy architecture from source | Training reward contract |
|---|---|---|---|---|
| Original | 2: `vehicle_count / 10`, `mean_speed_kmh / 120` (upper-clipped at 1 by adapter) | 4: 60/80/100/120 km/h | Linear(2,32) → ReLU → Linear(32,32) → ReLU → Linear(32,4) | `reward_v2`: `1 - abs(speed-target)/target - 0.7*min(vehicle_count/10,1)`; target speed 90 km/h |
| Improved | 4: `vehicle_count / 10`, `mean_speed_kmh / 120`, `avg_occupancy / 100`, `avg_halting / 10` | 4: same mapping | Linear(4,64) → ReLU → Linear(64,64) → ReLU → Linear(64,4) | `reward_v2`, same formula as Original |
| Stability-aware | 4: same ordered four features as Improved | 4: same mapping | Linear(4,64) → ReLU → Linear(64,64) → ReLU → Linear(64,4) | `stability_aware`: speed error, congestion, speed stability, VSL-change and VSL/congestion penalties with source weights `0.35`, `0.45`, `0.15`, `0.15`, `0.20`; congestion combines normalized vehicles, occupancy, and halting using `0.45`, `0.35`, `0.20` |
| Adaptive-congestion | 4: `vehicle_count / 23`, `mean_speed_kmh / 120`, `avg_occupancy / 0.1391`, `maximum_halting / 10` | 4: same mapping | Linear(4,64) → ReLU → Linear(64,64) → ReLU → Linear(64,4) | `stability_aware` reward contract; training state uses maximum halting accumulated over the decision interval |

The stability-aware and adaptive reward calculations are training contracts, not cross-controller comparison metrics. The evaluation adapter only needs to construct observations and choose actions; source inspection shows it does not calculate these rewards during inference. The adaptive adapter's use of interval maximum halting matches the adaptive training state's fourth feature. Stability-aware training's extra previous-speed/VSL data is used by its reward calculation; the evaluation action state itself uses the four current observation features.

### Expected state-dictionary structure inferred from source

`dqn_evaluation_controllers.py` builds an `nn.Sequential` policy with indexed Linear layers. From that architecture, the expected policy parameter names and shapes are:

- **Original:** `network.0.weight (32,2)`, `network.0.bias (32)`, `network.2.weight (32,32)`, `network.2.bias (32)`, `network.4.weight (4,32)`, `network.4.bias (4)`.
- **Improved, Stability-aware, Adaptive-congestion:** `network.0.weight (64,4)`, `network.0.bias (64)`, `network.2.weight (64,64)`, `network.2.bias (64)`, `network.4.weight (4,64)`, `network.4.bias (4)`.

These names and dimensions are source-derived expectations only. The files' actual tensor names, shapes, or dtypes were not inspected. Source uses PyTorch `nn.Linear` layers and the training code saves `model.state_dict()`; this does not prove the candidate contains matching tensors.

## C. Adapter and checkpoint-format compatibility

The adapter class specifications in `dqn_evaluation_controllers.py` match the family dimensions, feature order, hidden layers, and reward-contract IDs in `evaluation_controller_registry.json`. Their inference actions are compatible with the four training action meanings.

The loader source requires a wrapper containing `model_state_dict`, `target_model_state_dict`, `optimizer_state_dict`, `epsilon`, and `train_steps`; `buffer_size` is optional. The four training scripts' save statements use these required fields and omit the optional field. The loader hashes the file, performs safe `weights_only=True` loading, validates the policy state-dictionary keys/shapes against the selected family, and then uses strict state-dictionary loading. This describes what a future authorized verification would check. **This review did not invoke that loader or inspect the files' serialized wrappers.** Actual wrapper membership, tensor compatibility, dtype acceptance, and successful strict loading remain unknown for every candidate.

| Family / candidate | Source contract correspondence | Wrapper compatibility | Tensor-level compatibility | Overall static classification |
|---|---|---|---|---|
| Original / prepared-run reward-v2 candidate | Supported by source/log provenance and matching family architecture contract | Unknown; training save source matches loader's expected field names | Unknown; not deserialized | POSSIBLE CANDIDATE — metadata supports mapping, tensor check pending |
| Improved / seed-123 candidate | Supported by script seed/save target and matching family contract | Unknown; source save fields match loader contract | Unknown; not deserialized | POSSIBLE CANDIDATE — metadata supports mapping, tensor check pending |
| Stability-aware / seed-123 candidate | Supported by script seed/save target and matching family contract | Unknown; source save fields match loader contract | Unknown; not deserialized | POSSIBLE CANDIDATE — metadata supports mapping, tensor check pending |
| Adaptive-congestion / seed-123 candidate | Supported by script seed/save target and matching family contract | Unknown; source save fields match loader contract | Unknown; not deserialized | POSSIBLE CANDIDATE — metadata supports mapping, tensor check pending |

No definite source-level architecture incompatibility was found for the four proposed mappings. That finding must not be upgraded to a claim that the binary checkpoint is compatible.

## D. Candidate recommendation

| Family | Best-supported candidate | Confidence in provenance mapping | Compatibility conclusion | Seed approval |
|---|---|---|---|---|
| Original DQN | `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_vsl_reward_v2_model.pth` — SHA-256 `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Moderate; source output name, seed 42, training log association and run location align; completion and embedded provenance not established | Candidate only; binary compatibility unverified | Owner approval required; seed 42 is source-indicated, not approved |
| Improved DQN | `dqn_vsl_improved_model_seed123.pth` — SHA-256 `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Moderate to strong metadata association; source explicitly sets 123 and saves this name, with corresponding log | Candidate only; binary compatibility unverified | Owner approval required; alternatives with other seeds exist |
| Stability-aware DQN | `dqn_vsl_stability_aware_model_seed123.pth` — SHA-256 `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | Moderate to strong metadata association; source explicitly sets 123 and saves this name, with corresponding log | Candidate only; binary compatibility unverified | Owner approval required; alternatives with other seeds exist |
| Adaptive-congestion DQN | `dqn_vsl_adaptive_congestion_model_seed123.pth` — SHA-256 `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | Moderate to strong metadata association; source explicitly sets 123 and saves this name, with corresponding log | Candidate only; binary compatibility unverified | Owner approval required; alternatives with other seeds exist |

These are the strongest F12 candidates for their corresponding families, **not approved selections**. The seed-123 assignment for three families is not a project-wide seed policy, and the Original candidate is seed 42. No automatic substitution is warranted.

## E. Registry and F17–F18 draft manifest

The active `evaluation_controller_registry.json` still declares `checkpoint_path_policy` as `explicit_selection_required; null means unconfigured`. Each of `original`, `improved`, `stability_aware`, and `adaptive_congestion` has both `checkpoint_path: null` and `checkpoint_sha256: null`.

`F17_F18_eight_controller_manifest_draft.json` remains marked `draft_only: true`, `operational_manifest: false`, and `suite_status: blocked`. Its checkpoint-selection fields remain null; candidate metadata is expressly unapproved. The draft itself warns against passing it to suite execution. No discrepancy requiring correction was found, and neither registry nor draft manifest was changed.

## Decisions and remaining blockers

The project owner must:

1. Approve or reject each of the four proposed family-to-file mappings.
2. Approve the training seed for each family (including whether Original seed 42 and the three seed-123 candidates are the intended comparison set); choose alternatives explicitly if desired.
3. Authorize the separate checkpoint-verification phase. That phase must verify each approved file's pinned hash and safely load all four policies, checking wrapper fields and strict family-specific state-dictionary compatibility before any SUMO session starts.
4. Keep the production registry unchanged until the selection policy and approved paths/hashes are settled; if the project process calls for registry activation, perform that as a separate explicitly authorized change.

Until those decisions and verification are complete, all four DQN controllers are blocked for the final suite. Fixed-VSL controllers do not resolve the DQN checkpoint blocker.

## Evidence inspected

- `evaluation_controller_registry.json` and `dqn_evaluation_controllers.py`.
- `dqn_agent.py`, `dqn_agent_improved.py`, `dqn_agent_stability_aware.py`, `dqn_agent_adaptive_congestion.py`.
- `DT_GM_workday_dynamic_flow.py`, `DT_GM_DQN_improved_training_seed123.py`, `DT_GM_DQN_stability_aware_training_seed123.py`, `DT_GM_DQN_adaptive_congestion_training_seed123.py`.
- The four candidate checkpoint files listed above, using existence, size, modification metadata, and SHA-256 only.
- F12 candidate-selection evidence/report and associated training log inventory as previously recorded there.
- `F17_F18_eight_controller_manifest_draft.json` and `F17_F18_final_evaluation_readiness_report.md`.

## Safety statement

No checkpoint was deserialized or loaded. No SUMO, TraCI, duarouter, training, simulation, evaluation, test, or pipeline was run. No registry entry, model, checkpoint, training log, script, configuration, or historical result was modified. Only this requested report was created.
