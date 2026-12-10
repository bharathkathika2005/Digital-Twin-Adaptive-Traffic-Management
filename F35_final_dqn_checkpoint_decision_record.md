# F35 — Final DQN Checkpoint Decision Record

## Decision summary

This is a consolidated evidence record, not an approval or registry update. Paths below are relative to `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`.

| DQN family | Proposed checkpoint | Decision status | Selection confidence / key concern |
|---|---|---|---|
| Original DQN | **Preferred technical candidate:** prepared-run seed-42 reward-v2 model, pending owner approval. The project-root reward-v2 model remains a separate technically compatible candidate with weaker provenance. | `VERIFIED_COMPATIBLE` + `PENDING_OWNER_APPROVAL` | Moderate for training provenance and tensor compatibility; its historical evaluation is not hash-bound. Reward-v3 remains outside the current `reward_v2` registry contract. |
| Improved DQN | `dqn_vsl_improved_model_seed123.pth` | `VERIFIED_COMPATIBLE` | Moderate static compatibility. F21 strict tensor load passed; owner has not approved assignment, and historical evaluation is not hash-bound. |
| Stability-aware DQN | `dqn_vsl_stability_aware_model_seed42.pth` | `PROPOSED_REQUIRES_VERIFICATION` | Low to moderate. Conditional speed-first candidate; tensor compatibility is unverified. Seed 123 is the verified alternative with different metric trade-offs. |
| Adaptive-congestion DQN | `dqn_vsl_adaptive_congestion_model_seed42.pth` | `PROPOSED_REQUIRES_VERIFICATION` | Low to moderate. Best descriptive same-family means by a narrow margin; tensor compatibility is unverified and evaluation is not hash-bound. |

No candidate is finally approved. The Improved seed-123 and the preferred Original prepared-run reward-v2 candidates have existing tensor compatibility evidence. `PENDING_OWNER_APPROVAL` applies to all family assignments, including technically compatible candidates; it is recorded separately from technical compatibility so that compatibility is not mistaken for approval.

## Candidate records

### Original DQN — preferred prepared-run reward-v2 candidate, pending owner approval

The active registry contract is Original DQN, 2 inputs → 32 → 32 → 4, `reward_v2`, 60-second decisions. The prepared-run seed-42 reward-v2 file is the preferred technical candidate from the latest provenance comparison. This remains a recommendation for owner review only, not a registry assignment or approval.

| Candidate | Seed / version | SHA-256 | Training evidence | Evaluation evidence and linkage | Tensor status |
|---|---|---|---|---|---|
| `prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` | 42 / reward-v2 | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | `DT_GM_workday_dynamic_flow.py`; colocated `dqn_training_reward_v2_log.csv` (1,416 records / 24 groups) and resumable checkpoint. The model timestamp follows the training log by one second, and the preserved final-session SUMO log records TraCI-requested termination at 3,600.25 seconds. | No evaluation log identified that binds to this exact file/hash. | **Verified compatible:** safe `weights_only=True` inspection found the required wrapper and policy tensors; strict load against the current 2-to-32-to-32-to-4 policy passed. |
| `dqn_vsl_reward_v2_model.pth` (project-root reward-v2) | 42 / reward-v2 source target | `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` | Separate candidate; root training evidence is weaker and partial. | The root evaluation script names this basename, but its partial CSV is not hash-bound. | **Verified compatible:** safe wrapper/tensor inspection and strict policy load passed. This technical result does not strengthen its weaker provenance. |
| `dqn_vsl_reward_v3_model_fresh_seed42.pth` | 42 / fresh reward-v3 | `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | `DT_GM_workday_dynamic_flow_before_formal_training.py`; `dqn_training_log_fresh_seed42.csv` (1,392 rows / 24 groups per F23/F24). | `DT_GM_DQN_evaluation_fresh_seed42.py`; `dqn_evaluation_fresh_seed42_log.csv`. Source/log naming supports an intended link, not exact-byte linkage; no digest or normal-exit evidence. Also not the configured reward-v2 contract. | Not verified. |

The prepared-run reward-v2 candidate is the strongest-provenance Original DQN candidate and is preferred for an eventual owner decision. The project-root reward-v2 candidate remains separate: it is technically compatible, but its root training log is empty and its evaluation log is partial and not hash-bound. F24 found Original result rows labelled seeds 21, 42, and 123, but no seed-21/123 Original checkpoint, training script/log, or matching evaluation script/log. The aggregate rows have no model path/hash or reward-version binding. Seed 21’s better descriptive speed/count therefore cannot identify a model for selection. F34 also inventories older generic and resumable artifacts; none resolves those unlinked result rows. Do not substitute either reward-v2 candidate for them. The reward-v3 candidate remains separate and outside the active `reward_v2` registry contract.

### Improved DQN — seed 123

- **Proposed file:** `dqn_vsl_improved_model_seed123.pth`
- **SHA-256:** `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602`
- **Seed:** 123.
- **Training:** `DT_GM_DQN_improved_training_seed123.py`; `dqn_training_log_improved_seed123.csv` (1,392 records / 24 groups in F25).
- **Evaluation:** `DT_GM_DQN_improved_evaluation_seed123.py`; `dqn_evaluation_improved_seed123_log.csv` (1,392 records / 24 groups in F25). The source names the matching model basename, but the CSV does not include its hash or process completion evidence.
- **Tensor compatibility:** F21 verified this seed-123 final checkpoint with safe loading and strict model state-dictionary compatibility. No other Improved checkpoint is covered by that F21 result.
- **Status:** `VERIFIED_COMPATIBLE`; **selection status:** `PENDING_OWNER_APPROVAL`.
- **Confidence / concerns:** Family identity, current hash, and tensor compatibility are supported. Evaluation linkage is source/name based, not hash-bound; historical full-run completion is not proven. The seed is a recommendation for owner review, not an approved registry selection.

### Stability-aware DQN — conditional seed-42 proposal

- **Proposed file:** `dqn_vsl_stability_aware_model_seed42.pth`
- **SHA-256:** `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554`
- **Seed:** 42.
- **Training:** `DT_GM_DQN_stability_aware_training_seed42.py`; `dqn_training_log_stability_aware_seed42.csv` (1,392 records / 24 groups per F26).
- **Evaluation:** `DT_GM_DQN_stability_aware_evaluation_seed42.py`; `dqn_evaluation_stability_aware_seed42_log.csv` (1,392 records / 24 groups per F26). Source names this seed’s model, but the CSV has no checkpoint digest or successful-exit/final-time proof.
- **Tensor compatibility:** Not verified. F21 verified only the seed-123 final model, `dqn_vsl_stability_aware_model_seed123.pth` (hash `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf`).
- **Status:** `PROPOSED_REQUIRES_VERIFICATION`; **selection status:** `PENDING_OWNER_APPROVAL`.
- **Confidence / concerns:** Seed 42 is a conditional speed-first choice from F26. Seed 123 has lower mean vehicle count, higher within-family logged reward, and F21 compatibility, while its mean speed is slightly lower. Owner must choose the trade-off before the proposed seed-42 checkpoint is verified.

### Adaptive-congestion DQN — seed-42 proposal

- **Proposed file:** `dqn_vsl_adaptive_congestion_model_seed42.pth`
- **SHA-256:** `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e`
- **Seed:** 42.
- **Training:** `DT_GM_DQN_adaptive_congestion_training_seed42.py`; `dqn_training_log_adaptive_congestion_seed42.csv` (1,392 records / 24 groups per F27).
- **Evaluation:** `DT_GM_DQN_adaptive_congestion_evaluation_seed42.py`; `dqn_evaluation_adaptive_congestion_seed42_log.csv` (1,392 records / 24 groups per F27). Source names the matching seed model; the log contains no checkpoint digest, final-time, process-exit, or cleanup evidence.
- **Tensor compatibility:** Not verified. F21 verified only the seed-123 final model, `dqn_vsl_adaptive_congestion_model_seed123.pth` (hash `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49`).
- **Status:** `PROPOSED_REQUIRES_VERIFICATION`; **selection status:** `PENDING_OWNER_APPROVAL`.
- **Confidence / concerns:** F27 reports seed 42 narrowly leading the available same-family mean speed, vehicle-count, and reward summaries. The margin over seed 21 is small; descriptive logs are not hash-bound and do not prove full-run completion. This supports owner review only.

## Status definitions

- `VERIFIED_COMPATIBLE`: existing tensor-level evidence establishes compatibility for the exact proposed file. It does not mean owner approval, verified performance, or registry assignment.
- `PROPOSED_REQUIRES_VERIFICATION`: a candidate is identified for owner review, but required tensor-level compatibility work remains.
- `PENDING_PROVENANCE`: the result/checkpoint relationship or intended artifact cannot be established well enough to propose one file.
- `PENDING_OWNER_APPROVAL`: a human decision on exact family/seed/path/hash is still required before registry assignment. This approval state applies to all four families.

## Registry and readiness

The current `evaluation_controller_registry.json` uses explicit-selection policy and keeps `checkpoint_path` and `checkpoint_sha256` null for all four families. No registry change is recommended now. In addition to checkpoint decisions, F28/F33 report the research-approved demand route remains unresolved; the final eight-controller evaluation is therefore not ready even if checkpoint selections are later completed.

## Decisions and actions required before final evaluation

1. **Owner approval, each family:** approve an exact path, hash, and seed for Improved, Stability-aware, and Adaptive; approve or reject the preferred Original prepared-run reward-v2 candidate. In particular, do not infer seed 21/123 Original checkpoints from result labels.
2. **Tensor verification:** authorize and verify the proposed Stability-aware seed-42 and Adaptive seed-42 files if those are selected. The preferred Original prepared-run reward-v2 file and Improved seed 123 already have tensor compatibility evidence, but their approved path/hash still need to be pinned when selected.
3. **Original provenance:** retain the preferred prepared-run reward-v2 candidate separately from the weaker project-root reward-v2 candidate. Obtain a trustworthy hash-bound evaluation record if evaluation provenance is required for approval; do not treat current training linkage and tensor compatibility as proof of evaluation performance.
4. **Research-owner demand decision:** resolve the Scenario-II route issue and approve a research-valid demand; then validate it through the shared session path. An engineering candidate is not research approval.
5. **Solver-seed policy:** confirm the evaluation/controller solver seed policy for the suite and record it in the manifest before execution.
6. **Only after these steps:** update the operational registry/manifest with approved path/hash values, pass fail-closed preflight, and separately authorize the full evaluation.

## Evidence base and safety

Consolidated from `F12_dqn_checkpoint_selection_audit.md`, `F19_DQN_checkpoint_compatibility_review.md`, `F20_DQN_training_evidence_and_candidate_review.md`, `F22_all_seed_dqn_candidate_comparison.md`, `F23_final_dqn_seed_and_checkpoint_selection_report.md`, `F24_original_dqn_all_seed_comparison.md`, `F25_improved_dqn_all_seed_comparison.md`, `F26_stability_aware_all_seed_comparison.md`, `F27_adaptive_congestion_all_seed_comparison.md`, `F28_consolidated_dqn_selection_and_readiness_report.md`, `F33_dqn_checkpoint_final_readiness_audit.md`, and `F34_original_dqn_final_provenance_investigation.md`, plus the subsequent safe Original reward-v2 tensor-compatibility and provenance comparisons and the current registry.

The subsequent authorized Original reward-v2 compatibility checks used safe `weights_only=True` loading only; no inference, training, evaluation, test, SUMO, TraCI, or pipeline execution occurred. No checkpoint, registry entry, or operational manifest was modified. This report does not approve any candidate.

## Final readiness verdict

**NOT READY FOR FINAL EVALUATION.** The preferred Original DQN candidate is technically compatible and has the strongest available training provenance, but its assignment still requires owner approval and its evaluation linkage is not hash-bound. Two proposed seed-42 checkpoints still require tensor verification; all four assignments still need owner approval; the research-approved demand route and solver-seed policy also remain outstanding.
