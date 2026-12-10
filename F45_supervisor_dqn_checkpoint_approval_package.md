# F45 — Supervisor DQN Checkpoint Approval Package

## Purpose and status

This package consolidates the existing recommendations for supervisor review. Recommendations are not approvals, registry assignments, or validated performance findings. **All four approval statuses remain PENDING.** Existing evaluation logs do not demonstrate linkage to the exact checkpoint SHA-256 for any family.

Paths below are relative to `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II`.

## Candidate summaries

### Original DQN — no recommendation; pending provenance

No single checkpoint is recommended. The configured Original contract is reward-v2, but the available seed-42 candidates have conflicting identities and the aggregate seed-labeled results are not linked to a path or hash.

| Candidate evidence only—not a proposed assignment | Seed / model version | SHA-256 | Tensor check | Evaluation link to exact hash |
|---|---|---|---|---|
| `prepared_dataset_runs\600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5\simulation_outputs\dqn_vsl_reward_v2_model.pth` | 42 / reward-v2 | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Not verified | No evaluation bound to this file/hash |
| `dqn_vsl_reward_v2_model.pth` | 42 / reward-v2 | `d6f6cf906b251e08cd420857a69aad6dad1b44239411ca52408bbf3043fa9c7b` | Not verified | Script names root model, but log is partial and not hash-bound; its actions disagree with the seed-42 aggregate row |
| `dqn_vsl_reward_v3_model_fresh_seed42.pth` | 42 / fresh reward-v3 | `91c68ee7c495cb14b430727ec4cae1afc1e86f6a1b425941ace9c04b983996b4` | Not verified | Source/log naming suggests intended association; no exact digest link or normal-exit evidence; reward-v3 is not the configured reward-v2 contract |

**Supporting evidence:** the prepared-run reward-v2 file has the strongest reported training-provenance association, but no evaluation is linked to it. The root reward-v2 file differs in hash. The reward-v3 file is a different model/reward version. F24's seed-21/42/123 result rows lack exact checkpoint identity and reward-version binding. F21 did not load an Original checkpoint.

**Supervisor decision needed:** identify the intended Original reward contract and exact checkpoint, or provide the missing checkpoint/result provenance. Until then, leave Original unassigned.

### Improved DQN — seed-123 recommendation

- **Recommended filename:** `dqn_vsl_improved_model_seed123.pth`
- **SHA-256:** `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602`
- **Training seed / model:** 123 / Improved DQN family-specific model and reward design; the cited comparisons do not label it as Original reward-v2/reward-v3.
- **Tensor compatibility:** **Verified compatible** in F21 using safe loading and strict architecture loading for this exact seed-123 candidate.
- **Evaluation hash linkage:** **Not demonstrated.** The seed-specific evaluation script names the matching basename, but the CSV contains no checkpoint digest and lacks process-exit/final-time proof.
- **Evidence for recommendation:** F25/F23 report the highest logged mean speed (94.4514 km/h) and lowest logged mean vehicle count (7.3968) among Improved seeds 21/42/123; seed 123 is also the only Improved seed with F21 tensor verification. Its mean logged reward is lower than the other two, and is not treated as cross-family comparable.
- **Uncertainty:** historical evaluation completion and exact checkpoint-byte linkage remain unverified; the recommendation is not an owner-approved selection.
- **Approval status:** **PENDING**.

### Stability-aware DQN — conditional seed-42 recommendation

- **Recommended filename:** `dqn_vsl_stability_aware_model_seed42.pth`
- **SHA-256:** `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554`
- **Training seed / model:** 42 / Stability-aware DQN family-specific model and reward design; no cross-family reward comparison is implied.
- **Tensor compatibility:** **Not verified** for seed 42. F21 verified the seed-123 Stability-aware model instead: `dqn_vsl_stability_aware_model_seed123.pth`, hash `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf`.
- **Evaluation hash linkage:** **Not demonstrated.** The seed-specific source names the seed-42 model, but the log has no checkpoint digest or successful-exit/final-time proof.
- **Evidence for recommendation:** F26's existing logs show the highest mean speed for seed 42 (91.5769 km/h), the report's stated speed-first criterion. The margin over seed 123 is only 0.2418 km/h. Seed 123 has lower mean vehicle count, higher within-family logged reward, and verified tensor compatibility.
- **Uncertainty:** performance difference is descriptive and small; completion and file-to-log digest linkage are absent. This recommendation is conditional on supervisor agreement that speed is primary.
- **Approval status:** **PENDING**.

### Adaptive-congestion DQN — seed-42 recommendation

- **Recommended filename:** `dqn_vsl_adaptive_congestion_model_seed42.pth`
- **SHA-256:** `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e`
- **Training seed / model:** 42 / Adaptive-congestion DQN family-specific model and reward design; reward values are only described within this family.
- **Tensor compatibility:** **Not verified** for seed 42. F21 verified the seed-123 Adaptive-congestion model instead: `dqn_vsl_adaptive_congestion_model_seed123.pth`, hash `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49`.
- **Evaluation hash linkage:** **Not demonstrated.** The seed-specific evaluation source names the matching model basename, but the log contains no digest or process-exit/final-time/cleanup evidence.
- **Evidence for recommendation:** F27 reports seed 42 leading the available same-family descriptive mean speed (91.2251 km/h), mean vehicle count (8.1580), and logged reward (0.7934). Its lead over seed 21 is narrow. Seed 123 is tensor-compatible in F21 but has lower reported speed and higher count in the existing log.
- **Uncertainty:** logs do not prove full-day completion or exact checkpoint bytes; the descriptive lead is small and not statistically tested.
- **Approval status:** **PENDING**.

## Supervisor decision and sign-off table

Check one decision per family. Selecting a candidate requires the supervisor to confirm the exact path, hash, and training seed. “Approve” below records only the checkpoint assignment decision; it does not approve the demand route, seed policy, or SUMO execution.

| Family | Existing recommendation / candidate | Proposed seed | Proposed SHA-256 | Decision (approve / reject / defer) | Supervisor initials and date |
|---|---|---:|---|---|---|
| Original DQN | **No candidate recommended**; resolve reward-v2 vs reward-v3 and checkpoint provenance first | — | — | **PENDING** | __________________ |
| Improved DQN | `dqn_vsl_improved_model_seed123.pth` | 123 | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | **PENDING** | __________________ |
| Stability-aware DQN | `dqn_vsl_stability_aware_model_seed42.pth` (conditional speed-first proposal; tensor check required) | 42 | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | **PENDING** | __________________ |
| Adaptive-congestion DQN | `dqn_vsl_adaptive_congestion_model_seed42.pth` (tensor check required) | 42 | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | **PENDING** | __________________ |

Supervisor name: ______________________________  Date: __________________

Comments / conditions: ____________________________________________________

## Remaining technical and research gates

1. Resolve Original DQN's reward-version and exact artifact provenance before selecting any Original checkpoint.
2. After selection, authorize tensor compatibility verification for Stability-aware and Adaptive seed 42 if those recommendations are approved. Improved seed 123 already has F21 compatibility evidence; recheck its file hash when pinning it.
3. Bind any future evaluation outputs to exact checkpoint hashes. Existing historical evaluation logs are not hash-bound.
4. Separately obtain the research-owner decision on the S_NE1 demand route and approve the evaluation SUMO/solver seed policy.
5. Complete fail-closed manifest/preflight checks and obtain explicit authorization before any full SUMO evaluation.

## Evidence reviewed

F12, F19, F21, F22, F23, F24, F25, F26, F27, F28, F33, F34, and F35. F35 is used as the latest consolidated decision record; family reports provide the underlying trade-offs. No recommendation was silently changed or elevated to approval.

No checkpoint was loaded; no inference, training, evaluation, tests, SUMO, or TraCI was run. The checkpoint registry and evaluation manifest were not modified.
