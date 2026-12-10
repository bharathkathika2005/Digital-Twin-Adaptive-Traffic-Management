# F34 — Original DQN Final Provenance Investigation

**Verdict: Original DQN remains pending, with exact reasons.** The current repository contains several distinct seed-42-era Original or legacy artifacts, but no evidence binds the three-seed Original evaluation rows to a specific checkpoint. Reward-v2 and reward-v3 are distinct training contracts; the configured Original family expects reward-v2. No Original checkpoint has had tensor compatibility verified.

## Scope and method

I reviewed F12, F19, F20, F22, F23, F24, F28, and F33; the current `evaluation_controller_registry.json`; Original training and evaluation source references; and the current recursive project checkpoint inventory. I recalculated hashes for the Original-related files from their bytes. This was static inspection only: no checkpoint was deserialized, and no scripts, tests, training, inference, evaluation, SUMO, TraCI, or pipeline were run. The project tree contains 42 `.pth`/`.pt` checkpoint files in total; the remaining checkpoint candidates are assigned to other DQN families, a separate batch/stable experiment, or lack evidence to identify them as Original.

Paths in the tables are relative to `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II` and therefore identify the exact current files.

## Original and legacy checkpoint inventory

| Artifact / role | Exact project-relative path | SHA-256 | Provenance assessment |
|---|---|---|---|
| Prepared-run reward-v2 final model | `prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Strongest source/run association: `DT_GM_workday_dynamic_flow.py` specifies this final filename and seed 42; the preserved prepared-run directory contains the matching reward-v2 training log and resumable checkpoint. It is a candidate, not a final selection. No evaluation output is linked to this exact path/hash. |
| Prepared-run reward-v2 resumable checkpoint | `prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_training_seed42_checkpoint.pth` | `b86786cb5ec776ecf55cd1270b45c7530db91520a4e791521cea1f46258a8a83` | Same run context; resumable training artifact, not preferred as an inference final model. |
| Root reward-v2 model | `dqn_vsl_reward_v2_model.pth` | `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` | The active reward-v2 script names this output, but the root reward-v2 training log was reported as header-only. Its hash differs from the prepared-run model despite the same basename and size. |
| Root reward-v2 resumable checkpoint | `dqn_vsl_training_seed42_checkpoint.pth` | `eac27d03bce4cf37b23fb2e17cc81113321a7210ec0557750da7ef28ce4d9239` | Seed-42 reward-v2 script names this periodic checkpoint. Root log evidence was reported as 708 records, unlike the prepared-run 1,416-record log; this is a different run artifact. |
| Root reward-v2 checkpoint backup | `dqn_vsl_training_seed42_checkpoint_backup.pth` | `eac27d03bce4cf37b23fb2e17cc81113321a7210ec0557750da7ef28ce4d9239` | Byte-identical to the preceding resumable checkpoint; not independent provenance. |
| Fresh reward-v3 final model | `dqn_vsl_reward_v3_model_fresh_seed42.pth` | `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | `DT_GM_workday_dynamic_flow_before_formal_training.py` explicitly sets seed 42 and saves this name. Matching fresh reward-v3 training/evaluation source and logs exist, but evaluation is not hash-bound and this is not the registry’s reward-v2 contract. |
| Fresh reward-v3 resumable checkpoint | `dqn_vsl_reward_v3_checkpoint_fresh_seed42.pth` | `e1826a37177c1400d50630565915930f9bccbe44ec15398bad2d9742b6402c2c` | Seed-42 reward-v3 training artifact; resumable, not an inference final model. |
| Root reward-v3 final model | `dqn_vsl_reward_v3_model.pth` | `0e81bad254f3d73afc0223d57c31296130ed5c4ba9ab05ecd0505281595d4124` | Generic reward-v3 evaluation source names this basename; producing training run/seed is not established. |
| Root reward-v3 model backup | `dqn_vsl_reward_v3_model_backup.pth` | `0e81bad254f3d73afc0223d57c31296130ed5c4ba9ab05ecd0505281595d4124` | Byte-identical copy; no additional evidence. |
| Root reward-v3 checkpoint | `dqn_vsl_reward_v3_checkpoint.pth` | `596f6898d9f218e659ba4af977ecf22043c175abf2cac51b905ff90c75ad925c` | Reward-v3 resumable artifact; exact seed/run link is not established. |
| Root reward-v3 checkpoint backup | `dqn_vsl_reward_v3_checkpoint_backup.pth` | `596f6898d9f218e659ba4af977ecf22043c175abf2cac51b905ff90c75ad925c` | Byte-identical copy. |
| Legacy seed-42 model | `dqn_vsl_training_seed42_model.pth` | `c7b3addd1abddc9c01819b97d6efcd424598022d10bd5ce648316fbb3b45e1cd` | Associated by F22/F24 with legacy evaluation/training source context; reward-version and link to the matched-seed results remain unclear. |
| Legacy seed-42 model backup | `dqn_vsl_training_seed42_model_backup.pth` | `c7b3addd1abddc9c01819b97d6efcd424598022d10bd5ce648316fbb3b45e1cd` | Byte-identical copy. |
| Pre-reward-change model | `dqn_vsl_training_seed42_model_before_reward_change.pth` | `16ee9a24fa7c0c1a134590b972079a1b4d8cd313b8a01b93c08204999e92d48b` | Explicitly predates a reward change; unsuitable to identify as the configured reward-v2 final model without contrary provenance. |
| Generic legacy model | `dqn_vsl_model.pth` | `2f1a4730f6c37f1b83bfa0a64d8ab3486fab3c9d34334be6eca2a74ca4a80558` | Multiple older sources use this generic basename; family, seed, and result linkage are not reliably established. |
| Generic legacy checkpoint | `dqn_vsl_checkpoint.pth` | `f7314918905ff45d1f88020ee531c012a639af3422ecd2488d17c559b1f694bd` | Multiple older sources use this generic basename; family, seed, and result linkage are not reliably established. |

The prepared-run paths above are under the exact `prepared_dataset_runs\...\simulation_outputs` directory shown in the path column. Hashes were confirmed against the prior inventories (F12/F24/F33) and current file hashing. The seed-42 final reward-v2 prepared model and root reward-v2 model are different byte sequences, so their evaluations cannot be conflated.

## Source-to-training and evaluation trace

### Reward-v2

`DT_GM_workday_dynamic_flow.py` sets `SEED = 42`, names `dqn_vsl_training_seed42_checkpoint.pth` as its resumable checkpoint, records to `dqn_training_reward_v2_log.csv`, and saves the final model as `dqn_vsl_reward_v2_model.pth`. The preserved prepared-run output contains a reward-v2 log with 1,416 data rows, 24 session groups, and final epsilon 0.05, alongside the prepared-run model and resumable checkpoint. The source requests 24 hourly sessions; the existing report notes the log alone does not prove normal process completion. This supports a run-level provenance association for that prepared-run candidate, but does not establish tensor compatibility or identify the exact checkpoint used by any later evaluation.

`DT_GM_DQN_evaluation_reward_v2.py` references the **root** `dqn_vsl_reward_v2_model.pth`, not the prepared-run path. Its associated log was reported with 1,418 rows and a short final session group (38 records), so it is not full, clean completion evidence. It is not linked to a checkpoint digest. F24 also found its all-100-km/h action distribution differs from the three-seed Original result row labelled seed 42.

### Reward-v3

`DT_GM_workday_dynamic_flow_before_formal_training.py` sets seed 42, saves `dqn_vsl_reward_v3_checkpoint_fresh_seed42.pth`, writes `dqn_training_log_fresh_seed42.csv`, and saves `dqn_vsl_reward_v3_model_fresh_seed42.pth`. The matching training log was reported as 1,392 records across 24 groups. `DT_GM_DQN_evaluation_fresh_seed42.py` names the fresh reward-v3 model and writes `dqn_evaluation_fresh_seed42_log.csv`; F23/F24 report 1,416 records across 24 groups. The evaluation CSV carries no checkpoint hash or process-exit evidence. This is a plausible script/log association, not proof that those exact bytes generated the results.

The generic `DT_GM_DQN_evaluation.py` names root `dqn_vsl_reward_v3_model.pth`, but the producing training run/seed is not established. Legacy source `DT_GM_DQN_evaluation_backup.py` and its log concern older generic/seed-42 files and do not resolve the reward version or matched-result identity.

## Seed 21, 42, and 123 evidence

F24 reviewed `original_dqn_seed_summary.csv`, `original_dqn_seed_actions.csv`, and `original_dqn_matched_seeds.csv`. These contain 1,392 records and 24 group labels for each seed label; the action counts reconcile across the result artifacts. Their reported metrics are:

| Result seed label | Mean speed (km/h) | Mean vehicle count | Mean reward label | VSL decisions 60 / 80 / 100 / 120 | Original checkpoint and evaluation linkage |
|---:|---:|---:|---:|---|---|
| 21 | 99.3557 | 7.1063 | 0.3683 | 0 / 341 / 9 / 1,042 | No seed-21 Original checkpoint, training source/log, or evaluation-to-checkpoint link was found. |
| 42 | 90.6009 | 8.1625 | 0.4620 | 0 / 82 / 1,310 / 0 | No link to any specific seed-42 artifact; these actions differ from version-specific evaluation logs. |
| 123 | 84.4199 | 8.3685 | 0.4435 | 0 / 543 / 849 / 0 | No seed-123 Original checkpoint, training source/log, or evaluation-to-checkpoint link was found. |

These summary rows establish that the CSVs contain those values, not which model produced them, which reward implementation was used for each row, or whether 24 SUMO sessions completed successfully. The attractive seed-21 summary metrics cannot support selection without an identifiable model artifact.

## Reward-version and selection implications

The active registry configures Original as a 2-input, 32×32-hidden, 4-output DQN with `reward_contract_id: reward_v2`, actions `[60, 80, 100, 120]`, and a 60-second decision interval. Its checkpoint path and SHA-256 are both `null` under the explicit-selection policy.

Reward-v3 artifacts cannot be silently substituted for reward-v2. Even where one visible reward equation appears similar, the source/training histories and reward-version contracts differ, and no evidence establishes equivalence of training state or checkpoint. The root reward-v2 file and prepared-run reward-v2 file also differ by hash. The evaluation logs do not bind the three-seed results to either file. Finally, none of the Original candidates was tensor-checked in F21; F21 deliberately loaded only the three separately authorized seed-123 checkpoints from other families.

## Overlooked-artifact check

F12 and F24 performed recursive `.pth`/`.pt` inventories; the current tree again contains 42 such files. The Original-like/legacy set is enumerated above. Other seed-specific files are associated in the earlier inventories with Improved, Stability-aware, Adaptive-congestion, Batch, or separate `stable` experiments, or have generic names without defensible family identity. No seed-21 or seed-123 Original checkpoint or corresponding Original training script/log was identified. The three-seed summary/action/matched CSVs are additional result artifacts, but they do not supply checkpoint identity. No evidence in the reviewed F12/F19/F20/F22/F23/F24/F28/F33 record establishes an omitted Original checkpoint outside the scanned project tree; an external or archived file cannot be ruled out without an owner-provided path.

## Conclusion and exact remaining reasons

**Original DQN remains pending, with exact reasons:**

1. There is no identifiable Original checkpoint for the seed-21 or seed-123 result rows.
2. Seed 42 has multiple distinct candidates: two reward-v2 final models with different hashes, fresh and generic reward-v3 models, resumable checkpoints, and legacy/pre-reward-change files.
3. The three-seed evaluation rows are not bound to a checkpoint path or hash and do not identify the reward version. Their seed-42 action counts conflict with the separate reward-v2 and reward-v3 evaluation logs.
4. The strongest prepared-run reward-v2 candidate has a corresponding training log but no evaluation linked to its exact hash; the root reward-v2 evaluation references a different file and is partial.
5. The fresh reward-v3 model has a plausible script/log association but conflicts with the configured reward-v2 registry contract and lacks hash-bound evaluation evidence.
6. Tensor compatibility has not been verified for any Original candidate.
7. `evaluation_controller_registry.json` correctly remains unconfigured for Original (`checkpoint_path: null`, `checkpoint_sha256: null`).

The next step is an owner decision on the intended Original reward contract and exact checkpoint path/hash. If the owner intends the prepared-run reward-v2 model, approve that specific artifact and separately authorize safe tensor-compatibility verification. If the owner expects seed 21 or 123, provide the actual checkpoint and its training/evaluation provenance. Do not update the registry until identity, reward contract, and compatibility are resolved.

## Evidence reviewed

- Prior reports: `F12_dqn_checkpoint_selection_audit.md`, `F19_DQN_checkpoint_compatibility_review.md`, `F20_DQN_training_evidence_and_candidate_review.md`, `F22_all_seed_dqn_candidate_comparison.md`, `F23_final_dqn_seed_and_checkpoint_selection_report.md`, `F24_original_dqn_all_seed_comparison.md`, `F28_consolidated_dqn_selection_and_readiness_report.md`, `F33_dqn_checkpoint_final_readiness_audit.md`.
- Source/configuration: `DT_GM_workday_dynamic_flow.py`, `DT_GM_workday_dynamic_flow_before_formal_training.py`, the reward-v2, fresh reward-v3, generic reward-v3, and legacy evaluation source files, `simulation_config.json`, and `evaluation_controller_registry.json`.
- Artifact evidence: current 42-file `.pth`/`.pt` inventory; Original-related checkpoint hashes above; F24’s seed summary, action and matched-record tables; associated training/evaluation CSVs as identified in the prior reports.

No checkpoint was loaded or deserialized, no inference/training/evaluation or simulator was run, and no existing project file was modified. This requested report is the only new file.
