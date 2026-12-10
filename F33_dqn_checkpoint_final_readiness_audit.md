# F33 — DQN Checkpoint Final Readiness Audit

**Review type:** Read-only file/hash and evidence review. No checkpoint deserialization or inference was performed.  
**Conclusion:** **Checkpoint registry is not ready for approval.** Improved DQN has a clear F28 owner-review candidate with F21 tensor verification. Stability-aware and Adaptive have conditional F28 seed-42 recommendations, but those files have not passed tensor verification. Original DQN remains pending with multiple incompatible-provenance candidates and no reliable selection.

## Candidate status by family

| Family | Current recommendation | Exact path and current SHA-256 | File exists? | Tensor compatibility / expected architecture | Evaluation linked to exact checkpoint bytes? | Remaining approval or verification |
|---|---|---|---|---|---|---|
| **Original DQN** | **No recommendation — pending** | No selected checkpoint. Plausible but competing seed-42 files include: prepared-run reward-v2 `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` — `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690`; project-root reward-v2 `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v2_model.pth` — `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b`; fresh reward-v3 seed-42 `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_reward_v3_model_fresh_seed42.pth` — `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4`. | Yes, all three current files exist; current hashes match F28/F23 values. | **Not verified.** Expected registry contract: 2 inputs → 32 → 32 → 4, reward_v2 for the configured family. No Original checkpoint was loaded in F21. The reward-v3 candidate also differs in reward version from the configured reward-v2 contract and cannot be treated as interchangeable. | **No.** The three-seed summary rows do not bind to a path/hash. F28 reports no reliable evaluation-to-checkpoint linkage for these candidates. | Owner must identify the intended Original reward version and exact file/seed. If choosing reward-v3, resolve the mismatch with the registered reward_v2 family contract rather than silently substituting it. Obtain explicit approval for a specific path/hash, then verify architecture compatibility under separate loading authorization. |
| **Improved DQN** | **Seed 123 — recommended for owner review** | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_model_seed123.pth` — `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Yes; current hash matches F21/F28. | **Verified compatible in F21.** Strict state-dictionary load succeeded. Expected architecture 4 → 64 → 64 → 4; four features and action dimension match the Improved adapter. | **Not hash-bound.** F28 says the seed-123 evaluation source names the model, but its CSV does not record the checkpoint digest or process completion evidence. | Owner must approve this exact path/hash/seed. Recheck hash at preflight and bind it to the operational manifest. F21 compatibility alone is not owner approval or performance verification. |
| **Stability-aware DQN** | **Seed 42, conditional speed-first candidate** | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed42.pth` — `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | Yes; current hash matches F28/F23. | **Not tensor-verified.** Expected architecture 4 → 64 → 64 → 4 with the Stability-aware state/reward contract. F21 verified only seed 123. | **Not hash-bound.** Evaluation source/log identify seed 42 by filename but have no checkpoint digest or successful-exit proof. | Owner must decide whether speed-first seed 42 or the seed-123 trade-off is preferable. If seed 42 is selected, perform authorized tensor compatibility verification, then pin the exact hash. Do not replace it with seed 123 automatically. |
| **Adaptive-congestion DQN** | **Seed 42 — recommended for owner review** | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_model_seed42.pth` — `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | Yes; current hash matches F28/F23. | **Not tensor-verified.** Expected architecture 4 → 64 → 64 → 4 with Adaptive-congestion normalization/state contract. F21 verified only seed 123. | **Not hash-bound.** Evaluation source/log identify seed 42 by filename, but contain no digest or successful-exit proof. | Owner must approve this exact path/hash/seed if selected. Then run authorized tensor verification and pin the path/hash. F28 reports a narrow descriptive lead over seed 21, not a final evaluation result. |

The exact paths/hashes above were read from prior reports; the file existence and SHA-256 values were independently checked again for this audit. No checkpoint bytes were deserialized.

## Original DQN candidate detail

F23–F28 do not support selecting one Original checkpoint. The F28 summary says the seed-21 and seed-123 result rows lack identifiable Original checkpoint files; seed-42 has distinct reward-v2 and reward-v3 artifacts and a separate root reward-v2 file. Their evaluation evidence is not equivalent:

- The prepared-run reward-v2 model has a colocated training log, but no evaluation log is linked to that exact path/hash.
- The project-root reward-v2 model is named by a reward-v2 evaluation script, but that output does not match the seed-42 action distribution in the three-seed summary.
- The fresh reward-v3 model is named by its evaluation script, but the run lacks a checkpoint digest/exit proof and belongs to a different reward version than the registry’s configured reward_v2 contract.
- Aggregate Original seed rows contain no checkpoint path/hash and cannot establish which candidate produced the measurements.

All three files exist and their present hashes match F28, but existence and filename/provenance do not establish tensor compatibility or justify selection. F21 explicitly did not open the Original checkpoint.

## What the evidence establishes

- **Improved seed 123:** file exists and current hash matches; F21 used safe `weights_only=True` loading, verified all expected tensors, and passed strict architecture loading. It remains an owner-review candidate, not an approved registry assignment. Historical evaluation linkage is by script/source naming, not exact hash.
- **Stability-aware seed 42:** file exists and hash matches the F28 candidate record. F21 did not verify this seed. It was recommended only under a speed-first comparison; seed 123 has a different speed/count/reward trade-off and is the F21-compatible file. Neither historical evaluation log is hash-bound.
- **Adaptive seed 42:** file exists and hash matches the F28 candidate record. F21 did not verify this seed. It is a descriptive owner-review candidate, not tensor-verified, and its historical evaluation is not hash-bound.
- **Original:** no selection is supported. The configured architecture is 2→32→32→4, but tensor compatibility was not tested for any Original candidate. Candidate reward versions and evaluation provenance differ.

For all four families, current `evaluation_controller_registry.json` still has `checkpoint_path: null` and `checkpoint_sha256: null`. That is the correct fail-closed state until choices and checks are complete.

## Exact actions before registry approval

1. Obtain owner approval of one exact model version and seed for each family. Original requires a separate reward-version decision and a defensible path/provenance link; do not infer it from aggregate CSVs.
2. For every selected file, recalculate SHA-256 and confirm the exact path is a regular file. Reject any mismatch or ambiguous path.
3. Obtain explicit authorization for safe tensor compatibility verification of selected candidates that have not been verified. This includes Original and the conditional seed-42 Stability-aware and Adaptive candidates if chosen. Use only the corresponding family architecture; do not resave or alter weights.
4. Confirm registry family contract, state features, action map, reward contract, and decision interval match the selected model’s training source. Resolve Original reward-v3 versus registry reward_v2 before assignment.
5. Only after owner decisions and compatibility checks, assign path/hash in the registry and a new operational suite manifest. Preserve the existing draft and its null fields; do not silently substitute seeds.
6. Bind any future evaluation output to the exact checkpoint digest in the suite manifest. Existing legacy evaluation CSVs without hashes cannot be promoted to exact-checkpoint performance evidence.

This audit does not clear the separate research-demand route blocker identified in F29/F30. Even after checkpoint registry approval, the final suite remains blocked until the demand is research-approved and validated through the shared session path.

## Evidence inspected

- `F21_selected_checkpoint_tensor_compatibility_report.md`
- `F23_final_dqn_seed_and_checkpoint_selection_report.md`
- `F24_original_dqn_all_seed_comparison.md`
- `F25_improved_dqn_all_seed_comparison.md`
- `F26_stability_aware_all_seed_comparison.md`
- `F27_adaptive_congestion_all_seed_comparison.md`
- `F28_consolidated_dqn_selection_and_readiness_report.md`
- Current `evaluation_controller_registry.json` and the eight checkpoint candidate files enumerated above

No checkpoint was loaded or deserialized; no inference, training, evaluation, SUMO, TraCI, pipeline, or tests were run. No registry entry or checkpoint file was modified. Only this requested report was created.
