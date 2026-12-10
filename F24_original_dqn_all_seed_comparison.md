# F24 — Original DQN All-Seed Comparison

## Executive conclusion

The current repository contains no Original DQN checkpoint whose filename, source save path, or recorded provenance establishes seed 21 or seed 123. The Original seed summary and action-distribution artifacts do contain 1,392 records for each of seeds 21, 42, and 123, and the owner-provided action counts exactly match `original_dqn_seed_actions.csv` and the grouped records in `original_dqn_matched_seeds.csv`. Those evaluation records are not bound to checkpoint paths or hashes, however.

Seed 21 has the strongest reported traffic summary (highest average speed, lowest average vehicle count) among the three seed labels, but no identifiable seed-21 Original model exists to select. Seed 42 has multiple distinct checkpoints across reward-v2, reward-v3, and legacy variants, while the seed-42 summary/action record does not identify which one it used. Seed 123 likewise has evaluation records but no identifiable checkpoint or corresponding Original training source/log. **Recommendation: Original DQN remains PENDING; do not assign a checkpoint.**

F23’s pending conclusion is unchanged. F24 adds evidence that the three-seed summary contains potentially useful seed-labeled results, but it does not resolve the checkpoint-to-result provenance gap. It also refines F23’s inventory statement: seed 21 and 123 labels are present in result artifacts, but no matching checkpoint identities were found.

## Scope and method

Static inspection covered Original-related `.pth`/`.pt` files under the project tree; the seed summary/action/matched-record CSVs; F22 and F23 reports; Original training and evaluation source variants; and associated CSV logs. Checkpoint files were hashed as bytes only; no checkpoint was deserialized or loaded. No project script, test, training, evaluation, SUMO, TraCI, duarouter, or pipeline was executed.

The result files `original_dqn_seed_summary.csv`, `original_dqn_seed_actions.csv`, and `original_dqn_matched_seeds.csv` are consistent with one another for the three seed labels. The matched-record CSV has 4,176 records: 1,392 per seed, with 24 session groups per seed. Recounted actions equal the owner-provided table exactly. This establishes what those CSV artifacts contain; without a generator manifest or checkpoint hash in each record, it does not establish which model file produced them.

## Checkpoint inventory

The following Original-family and legacy candidate artifacts were found. Hashes are SHA-256. “Seed 42” is used only where the source/configuration explicitly sets 42 or the F22 provenance review supports that association; a seed-like filename alone is not treated as proof. The root and prepared-run reward-v2 files have the same size but different hashes and are distinct checkpoints.

| Candidate | Exact path (project-relative) | SHA-256 | Established identity |
|---|---|---|---|
| Prepared-run reward-v2 model | `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_vsl_reward_v2_model.pth` | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Source-associated reward-v2, seed 42; F12/F22 candidate. No seed-21/123 identity. |
| Root reward-v2 model | `dqn_vsl_reward_v2_model.pth` | `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` | Root source destination for `DT_GM_workday_dynamic_flow.py`, seed 42. Distinct from prepared-run file. |
| Fresh reward-v3 model | `dqn_vsl_reward_v3_model_fresh_seed42.pth` | `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | Source-associated fresh reward-v3, seed 42. |
| Legacy Original model | `dqn_vsl_training_seed42_model.pth` | `c7b3addd1abddc9c01819b97d6efcd424598022d10bd5ce648316fbb3b45e1cd` | Legacy model emitted by `DT_GM_DQN_evaluation_backup.py` source variant, seed-42 context; reward-version/evaluation link is not established. |
| Legacy duplicate | `dqn_vsl_training_seed42_model_backup.pth` | `c7b3addd1abddc9c01819b97d6efcd424598022d10bd5ce648316fbb3b45e1cd` | Byte-identical duplicate of preceding legacy model. |
| Pre-reward-change legacy checkpoint | `dqn_vsl_training_seed42_model_before_reward_change.pth` | `16ee9a24fa7c0c1a134590b972079a1b4d8cd313b8a01b93c08204999e92d48b` | Explicitly older/pre-change variant; exact seed and relationship to the three-seed result rows not established. |
| Root reward-v3 model | `dqn_vsl_reward_v3_model.pth` | `0e81bad254f3d73afc0223d57c31296130ed5c4ba9ab05ecd0505281595d4124` | Evaluation source references basename; training seed and exact producing source not established. |
| Root reward-v3 duplicate | `dqn_vsl_reward_v3_model_backup.pth` | `0e81bad254f3d73afc0223d57c31296130ed5c4ba9ab05ecd0505281595d4124` | Byte-identical duplicate; provenance remains unknown. |
| Generic model | `dqn_vsl_model.pth` | `2f1a4730f6c37f1b83bfa0a64d8ab3486fab3c9d34334be6eca2a74ca4a80558` | Multiple old sources use this generic name; no reliable family/seed/result assignment. |
| Generic checkpoint | `dqn_vsl_checkpoint.pth` | `f7314918905ff45d1f88020ee531c012a639af3422ecd2488d17c559b1f694bd` | Multiple old sources use this generic name; no reliable family/seed/result assignment. |

Resumable checkpoints also found include `dqn_vsl_training_seed42_checkpoint.pth` and its byte-identical `_backup` (SHA-256 `eac27d03bce4cf37b23fb2e17cc81113321a7210ec0557750da7ef28ce4d9239`), the prepared-run resumable checkpoint (SHA-256 `b86786cb5ec776ecf55cd1270b45c7530db91520a4e791521cea1f46258a8a83`), root reward-v3 checkpoint and its identical backup (SHA-256 `596f6898d9f218e659ba4af977ecf22043c175abf2cac51b905ff90c75ad925c`), and fresh reward-v3 seed-42 checkpoint (SHA-256 `e1826a37177c1400d50630565915930f9bccbe44ec15398bad2d9742b6402c2c`). These are training/resume artifacts, not additional independently established final inference models for seeds 21 or 123.

The recursive project checkpoint inventory found **no Original checkpoint named or source-linked as seed 21 or seed 123**. The registered modern Improved, Stability-aware, Adaptive, and separate Batch family seed-21/42/123 files were not reassigned to Original.

## Original three-seed result artifacts

The values below are copied from `original_dqn_seed_summary.csv`; action counts are verified against both `original_dqn_seed_actions.csv` and direct group counts in `original_dqn_matched_seeds.csv`. The `CommonReward` column is the CSV’s label; it is not enough to identify each seed’s training reward version.

| Result seed label | Evaluation records | Session groups | Mean speed (km/h) | Mean vehicle count | Mean `CommonReward` | VSL 60 / 80 / 100 / 120 counts | Evaluation-to-checkpoint link |
|---:|---:|---:|---:|---:|---:|---|---|
| 21 | 1,392 | 24 | 99.3557 | 7.1063 | 0.3683 | 0 / 341 / 9 / 1,042 | Not established; no seed-21 Original checkpoint/source/log found |
| 42 | 1,392 | 24 | 90.6009 | 8.1625 | 0.4620 | 0 / 82 / 1,310 / 0 | Not established to a specific seed-42 checkpoint; these counts differ from the separately preserved reward-v2 and fresh-v3 evaluation logs |
| 123 | 1,392 | 24 | 84.4199 | 8.3685 | 0.4435 | 0 / 543 / 849 / 0 | Not established; no seed-123 Original checkpoint/source/log found |

These three records are internally complete as CSV rows and each has 24 session labels. That is not proof that 24 SUMO sessions completed successfully, that the results came from one consistent configuration, or that the logged seed maps to a particular checkpoint. No final-time, process-exit, checkpoint hash, or full-input manifest is present in these summary artifacts.

## Training and evaluation provenance by seed

| Seed label | Training sources/logs found | Evaluation sources/logs found | Assessment |
|---:|---|---|---|
| 21 | No Original seed-21 training script, training CSV, or model save target was found. | `original_dqn_seed_summary.csv`, `original_dqn_seed_actions.csv`, and `original_dqn_matched_seeds.csv` contain seed 21 results; no matching Original evaluation script/log or checkpoint hash was found. | Result metrics exist, but checkpoint, training history, reward version, and evaluation-to-model linkage are unknown. |
| 42 | `DT_GM_workday_dynamic_flow.py` sets `SEED=42`, writes root `dqn_vsl_reward_v2_model.pth`, and has the prepared-run reward-v2 training log (1,416 records, 24 groups). `DT_GM_workday_dynamic_flow_before_formal_training.py` also sets seed 42 and writes the fresh reward-v3 model; `dqn_training_log_fresh_seed42.csv` has 1,392 records/24 groups. `DT_GM_DQN_evaluation_backup.py` and `dqn_training_seed42_log.csv` describe an older 708-record/12-group legacy run. | `DT_GM_DQN_evaluation_reward_v2.py` explicitly names the **root** reward-v2 model and writes `dqn_evaluation_reward_v2_log.csv` (1,418 rows, 24 local-time groups but one has only 38 records; actions all 100 km/h). `DT_GM_DQN_evaluation_fresh_seed42.py` names the fresh reward-v3 model and writes `dqn_evaluation_fresh_seed42_log.csv` (1,416 rows, 24 groups; actions all 100 km/h). Separately, the 1,392-row three-seed summary gives action counts 82/1,310. | Exact model names are set in the two version-specific evaluation sources, but their CSVs have no checkpoint hash or process exit. Neither version-specific CSV has the owner table’s seed-42 action distribution. The three-seed seed-42 metrics therefore cannot be assigned to either version. |
| 123 | No Original seed-123 training script, training CSV, or model save target was found. | Three-seed summary/action/matched records contain seed 123, but no matching Original evaluation script/log or checkpoint hash was found. | Same limitation as seed 21; seed number is present in results, not established for a checkpoint. |

### Reward-version separation

The reward-v2 and fresh reward-v3 seed-42 evidence must remain separate. Their source files use the same visible equation in the reviewed versions (target 90 km/h and the same vehicle-count penalty), but filenames and surrounding training histories differ. Equality of this one formula does not establish that all training inputs, initial weights, data, or saved tensors are equivalent.

- **Reward-v2:** the F12 prepared-run model has stronger matching training provenance (seed 42, 1,416 records/24 groups), but no evaluation log linked to its exact path/hash. The separately logged reward-v2 evaluation names the different root model hash and is partial; it reports mean speed 91.2339 km/h, mean vehicles 8.3592, mean reward 0.4575, and all 1,418 actions at 100 km/h. It is not the owner table’s 1,392-record result.
- **Fresh reward-v3:** the matching source/log names seed-42 fresh model. Its evaluation log reports 1,416 rows, 24 reset groups, mean speed 91.3992 km/h, mean vehicles 8.1123, mean reward 0.4605, and all 1,416 actions at 100 km/h. There is no checkpoint hash/exit record, and it is not the owner table’s seed-42 action distribution.
- **Three-seed matched summary:** the seed-42 row is 1,392 records, 24 session groups, speed 90.6009 km/h, 8.1625 vehicles, reward 0.462, and actions 82 at 80 km/h plus 1,310 at 100 km/h. Its model/reward version is not identified. Seeds 21 and 123 are similarly unassigned.

Consequently, do not use the three-seed summary to rank reward-v2 against reward-v3, and do not merge it with either version-specific log. Raw reward values are only comparable when their exact reward design and data contract are established; the summary does not establish that for seeds 21 and 123.

## Recommendation and confidence

**Final recommendation: Original DQN PENDING — no checkpoint selected.** The reported summary would make seed 21 the descriptive traffic-metric leader, but no seed-21 Original checkpoint can be identified. Seed 42 has multiple distinct version candidates and conflicting, nonmatching evaluation records. Seed 123 has result records but no matching checkpoint or training provenance. Selecting seed 21 from the result table would select a label without an identifiable model artifact; selecting one of the seed-42 files would arbitrarily attach an evaluation to a checkpoint.

| Candidate/result | Performance evidence | Checkpoint identity/link | Tensor compatibility | Confidence / disposition |
|---|---|---|---|---|
| Seed 21 result label | Best summary speed and vehicle count | No corresponding Original file or source/log link | Not verified | Low; not selectable |
| Seed 42 reward-v2 prepared-run | Training record exists; no linked evaluation | Exact file/hash known, but no result match | Not verified | Low; owner may review, not selected |
| Seed 42 reward-v2 root | Partial evaluation exists; owner table does not match it | Evaluation source names this distinct root path, but no hash recorded in log | Not verified | Low; not selected |
| Seed 42 fresh reward-v3 | Evaluation source names the fresh model; separate 1,416-row log exists | Likely source/log association, not hash-bound; owner table does not match it | Not verified | Low; not selected |
| Seed 42 legacy / pre-change variants | Incomplete or ambiguous training/evaluation lineage | Exact files exist, but no reliable match to owner table | Not verified | Very low; exclude from selection |
| Seed 123 result label | Lowest summary speed and highest vehicle count among the three labels | No corresponding Original file or source/log link | Not verified | Low; not selectable |

The owner-provided action distribution strengthens confidence that the **three-seed result artifact** is the intended source for the table, because all counts exactly reconcile. It does not increase confidence that any particular checkpoint produced those results. The result’s 24 session labels are not proof of full-run completion.

## What would resolve the blocker

The project owner or experiment record must identify the exact Original model path/hash used for each of the three matched-seed result rows, plus the matching training source/log and reward version. If the seed-21/123 checkpoints were stored outside the scanned project tree, provide their paths and provenance for read-only hash and source review. Then separately verify the selected checkpoint’s tensor compatibility under explicit authorization and produce a hash-bound evaluation record with completion evidence. Until then, keep Original checkpoint selection null/pending in the registry.

## Effect on F23

F23’s Original status remains pending; its other-family recommendations are unchanged. New evidence establishes that seed-21 and seed-123 **result rows** exist and that seed 21 has the best descriptive summary metrics. It does not establish seed-21/123 Original checkpoint files, nor does it link the three-seed seed-42 row to reward-v2 or reward-v3. Therefore F23 should not be revised to select an Original checkpoint.

## Files inspected

- `original_dqn_seed_summary.csv`
- `original_dqn_seed_actions.csv`
- `original_dqn_matched_seeds.csv`
- `dqn_matched_summary_seed42.csv`, `dqn_matched_action_distribution_seed42.csv`, and `dqn_matched_evaluation_seed42.csv`
- Original candidate checkpoint files listed above and the recursive project `.pth`/`.pt` inventory
- `DT_GM_workday_dynamic_flow.py`
- `DT_GM_workday_dynamic_flow_before_formal_training.py`
- `DT_GM_DQN_evaluation_reward_v2.py`
- `DT_GM_DQN_evaluation_fresh_seed42.py`
- `DT_GM_DQN_evaluation_backup.py`
- `dqn_training_reward_v2_log.csv`, prepared-run `dqn_training_reward_v2_log.csv`, `dqn_training_log_fresh_seed42.csv`, `dqn_training_seed42_log.csv`
- `dqn_evaluation_reward_v2_log.csv`, `dqn_evaluation_fresh_seed42_log.csv`, `dqn_evaluation_seed42_log.csv`
- `F12_dqn_checkpoint_selection_audit.md`, `F20_DQN_training_evidence_and_candidate_review.md`, `F22_all_seed_dqn_candidate_comparison.md`, `F23_final_dqn_seed_and_checkpoint_selection_report.md`

No checkpoint was loaded or deserialized. No training, evaluation, SUMO, SUMO-GUI, TraCI, duarouter, project script, test, simulation, or pipeline was run. No existing checkpoint, log, source, registry, or report was modified; this F24 report is the only file created.
