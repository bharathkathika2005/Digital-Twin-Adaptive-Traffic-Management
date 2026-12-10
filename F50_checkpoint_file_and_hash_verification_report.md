# F50 — Checkpoint File and Hash Verification Report

## Scope and method

Read-only verification of every exact checkpoint candidate listed in F49. SHA-256 values below were recalculated directly from the existing files using file hashing. No checkpoint was loaded, deserialized, or inspected at tensor level. A matching hash establishes byte identity with the recorded digest; it does not approve a checkpoint or establish runtime compatibility.

## Direct file verification

All paths are relative to `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`.

| Family / candidate | Relative path | Exists | Size (bytes) | Modified (local filesystem time) | Calculated SHA-256 | F49 expected SHA-256 | Result | Training seed evidence |
|---|---|---:|---:|---|---|---|---|---|
| Original — prepared-run reward-v2 | `prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` | Yes | 30,921 | 2026-11-20 17:21:14 | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | **MATCH** | 42, associated with the reward-v2 training source/run evidence cited in F12/F22/F49; not derived from filename. |
| Original — project-root reward-v2 | `dqn_vsl_reward_v2_model.pth` | Yes | 30,921 | 2026-10-24 09:52:33 | `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` | `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` | **MATCH** | 42 is associated by the source cited in F12/F22; root-level training/evaluation evidence is weaker/partial. |
| Original — fresh reward-v3 | `dqn_vsl_reward_v3_model_fresh_seed42.pth` | Yes | 31,389 | 2026-11-03 14:18:00 | `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | **MATCH** | 42 is associated with the fresh reward-v3 training source/log cited in F22/F49. This is a different reward/model version from reward-v2. |
| Improved — seed-123 recommendation | `dqn_vsl_improved_model_seed123.pth` | Yes | 86,469 | 2026-11-08 23:44:13 | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | **MATCH** | 123, supported by the family-specific training source/log cited in F12/F22/F25/F49. |
| Stability-aware — seed-42 recommendation | `dqn_vsl_stability_aware_model_seed42.pth` | Yes | 86,685 | 2026-11-08 01:06:40 | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | **MATCH** | 42, supported by the family-specific training source/log cited in F22/F26/F49. |
| Adaptive-congestion — seed-42 recommendation | `dqn_vsl_adaptive_congestion_model_seed42.pth` | Yes | 86,829 | 2026-11-08 11:24:53 | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | **MATCH** | 42, supported by the family-specific training source/log cited in F22/F27/F49. |

## Comparison with historical records

- Every existing candidate listed in F49 was present as a regular file at the inspected path, and each calculated digest matches the corresponding F49 expected digest.
- The three Original candidates remain distinct: the two reward-v2 files have different hashes despite equal sizes; the reward-v3 candidate has a different size and hash and must not be conflated with reward-v2.
- The prepared-run reward-v2 digest `416491…d4690`, root reward-v2 digest `d6f6cf…9c7b`, and reward-v3 digest `91c68e…96b4` agree with the candidate records in F12/F22/F49. Historical reports also describe other Original artifacts, but they were not candidates listed in F49 and were not included in this verification.
- The Improved seed-123, Stability-aware seed-42, and Adaptive-congestion seed-42 digests agree with F22 and F49. F21's tensor-compatibility report applies to the exact Improved seed-123 file and to different seed-123 Stability-aware and Adaptive-congestion files; it does not verify either seed-42 candidate.
- F19/F21/F22/F49 contain historical provenance and compatibility claims; the direct hash calculation in this report verifies current bytes only. It does not independently reproduce old training/evaluation provenance.

## Compatibility and selection status

| Family/candidate | Compatibility evidence | Selection status |
|---|---|---|
| Original reward-v2 prepared-run, root reward-v2, and reward-v3 | No Original candidate was tensor-verified in F21. Reward-v3 is a different reward contract from the configured reward-v2 contract. | **Pending** — no candidate selected; provenance/reward-version decision remains unresolved. |
| Improved seed 123 | F21 reports safe loading and strict architecture compatibility for this exact candidate. | **Pending owner approval**; historical evaluation is not bound to this file's digest. |
| Stability-aware seed 42 | Not tensor-verified. F21 checked the seed-123 file instead. | **Pending owner approval and compatibility verification**. |
| Adaptive-congestion seed 42 | Not tensor-verified. F21 checked the seed-123 file instead. | **Pending owner approval and compatibility verification**. |

No checkpoint was approved or selected by this verification. A hash match does not resolve provenance questions or replace the required compatibility check for a selected file.

## Evidence sources

- `F49_supervisor_final_evaluation_review_handover.md` — exact candidate list and expected hashes.
- `F12_dqn_checkpoint_selection_audit.md`, `F19_dqn_checkpoint_compatibility_review.md`, `F21_selected_checkpoint_tensor_compatibility_report.md`, and `F22_all_seed_dqn_candidate_comparison.md` — historical candidate, provenance, and compatibility context.
- Current checkpoint files at the six paths listed above — direct existence, size, modification-time, and SHA-256 checks.

No checkpoint was loaded or deserialized. No registry, manifest, configuration, checkpoint, or historical report was modified. No inference, training, evaluation, SUMO, or TraCI process was run.
