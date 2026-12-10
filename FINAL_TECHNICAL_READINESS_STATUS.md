# Final Technical Readiness Status

**Project:** DT-GM Scenario-II shared eight-controller evaluation  
**Status date:** 2026-11-24  
**Overall verdict: NOT READY FOR AUTHORIZED EVALUATION**

This document consolidates the current code/artifact inspection with F35–F63 decision and verification records, including the latest SUMO restriction externalization investigation. It is a technical status summary, not an approval record. No tests, SUMO/TraCI, checkpoint loading, training, inference, evaluation, or pipeline execution occurred for this document.

## Completed technical work

### F63 calibrator timing correction

The current [shared_sumo_evaluation_engine.py](shared_sumo_evaluation_engine.py:619) preserves the SUMO XML calibrator values for the initial `[0,60)` interval: its callback is guarded by `global_time > 0` ([line 624](shared_sumo_evaluation_engine.py:624)). At the first boundary, global time 60 seconds, it passes detector row 0 (`row_index - 1`) for the next local interval `[60,120)`. At each later global-minute boundary it passes the just-completed interval's row; on an hourly session restart it uses the previous global-hour row for the new session's local `[0,60)` interval. The adapter validates the global time, expected completed-row mapping, and local interval ([sumo_calibrator_adapter.py](sumo_calibrator_adapter.py:381)).

The mock regression sources include checks for event ordering and row alignment across ordinary minute boundaries, hourly restarts, and the final interval ([test_shared_sumo_evaluation_engine.py](test_shared_sumo_evaluation_engine.py:220), [test_shared_sumo_evaluation_engine.py](test_shared_sumo_evaluation_engine.py:365), [test_sumo_calibrator_adapter.py](test_sumo_calibrator_adapter.py:249)). These are source/test-coverage observations, not a new test run or SUMO runtime verification.

The reported full regression result is **201 tests total, 1 skipped, 0 failed** (user-reported). The skipped case concerns Windows symbolic-link permissions. Codex did not rerun tests for this status document.

### Eight-controller shared framework

The implementation and F30/F43 reviews cover the eight planned IDs: `original`, `improved`, `stability_aware`, `adaptive_congestion`, `fixed_vsl_60`, `fixed_vsl_80`, `fixed_vsl_100`, and `fixed_vsl_120`. The four DQN families use family-specific adapters/contracts; the four fixed controllers apply their constant VSL actions without checkpoint loading. The configured control edge is `N_ES149`; the production schedule is 24 hours, 1,440 60-second decisions, 0.25-second steps, 240 steps per decision, 345,600 total steps. Preparation, preflight, execution authorization, per-strategy isolation, aggregation, and final Markdown report generation are implemented. The reviews establish framework/code readiness under mocks and static inspection, not successful full-day SUMO operation.

## DQN candidates: current hashes, compatibility, and approval

Current file existence and SHA-256 were checked read-only. Hashes match the proposed candidates recorded in F35/F51. The later seed-42 strict tensor verification evidence supersedes F35's older “requires verification” wording for Stability-aware and Adaptive-congestion; those checkpoints were not loaded again for this audit.

| Family | Proposed file (relative to project) | Training seed | Current SHA-256 | Tensor compatibility evidence | Selection approval |
|---|---|---:|---|---|---|
| Original DQN, reward-v2 | `prepared_dataset_runs/600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_3b82da48241c43dd8aee6a4e4284a6d5/simulation_outputs/dqn_vsl_reward_v2_model.pth` | 42 | `4164919ee77b165149ae91b1bae74180c35735fed8ef08f7b0ec1b45466d4690` | Strict compatible per the later Original reward-v2 safe-load evidence consolidated in F35; architecture 2→32→32→4. | **PENDING** |
| Improved DQN | `dqn_vsl_improved_model_seed123.pth` | 123 | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | F21 safe `weights_only=True` load and strict state-dict load passed. | **PENDING** |
| Stability-aware DQN | `dqn_vsl_stability_aware_model_seed42.pth` | 42 | `0eca331e393eed4a7426f35fd049b25b622e9205e0ea8679c00af4f14a2d8554` | Later seed-42 verification record reports strict state-dict load passed; six expected float32 policy tensors and unchanged before/after hash. This corrects the older F35 status. | **PENDING** |
| Adaptive-congestion DQN | `dqn_vsl_adaptive_congestion_model_seed42.pth` | 42 | `dd8df2b97721a3724788a5b6766a29781cfbe7a08153abeafaff96908645283e` | Later seed-42 verification record reports strict state-dict load passed; six expected float32 policy tensors and unchanged before/after hash. This corrects the older F35 status. | **PENDING** |

Compatibility means the recorded tensor structures load strictly into their corresponding policy architectures. It does not approve selection, validate controller performance, or establish that historical evaluation logs used these exact file bytes. F35 records that historical evaluation provenance is not hash-bound. The operational registry still has null checkpoint paths/hashes; F51 carries these as candidate metadata only.

## SUMO restriction externalization: baseline remains unresolved

The current `DT_GM_workday_dynamic_flow.sumocfg` SHA-256 is `38f161d8cf0b819f770bc624e66389ab94b668880b141350f57c97a50b5e9206`. Git `HEAD` contains the inline `<type id="highway.motorway"><restriction vClass="truck" speed="27.78"/></type>`; the worktree removes it and lists `in/add/motorway_restrictions.add.xml` once under `additional-files`.

The referenced XML SHA-256 is `ce9d97298a14994973c82f9cdfdc0f07e59b67f92578ce5a9dc7b4f6924b166c`; it declares the same type/class/speed. The root-level duplicate has SHA-256 `83adc4a9146238ef81e5150b785d51ba1a9528d943262e44c027d2d876d8be39`, and the same parsed restriction with different whitespace/bytes. `network_config.json` and F17/F18 list the external path, which establishes its later use in input metadata. Git history does not include either untracked XML copy or explain why the inline rule was externalized. The installed SUMO directory had no local `docs` folder available for confirming parser/load-order equivalence.

The latest provenance investigation recommends **leaving the baseline decision unresolved**. Matching XML content is not runtime equivalence evidence. Do not treat either form as an approved research baseline until provenance/owner confirmation and authoritative SUMO semantics or a separately authorized controlled equivalence check are available.

## Production demand-route status

No production demand route is approved. The original S_NE1 truck route failed in preserved shared-engine evidence at the constrained `S_NE8`→`S_NE13` transition. The F14 engineering-only S_NE1 candidate failed in shared execution at `S_NE11`→`S_NE12`. Later S_NE2 A/B probability-flow cases were inconclusive because the target truck was not generated within 120 seconds; B's 14 Python calibrator calls succeeded. Case C's explicit truck on `S_NE1 S_NE3 S_NE5 S_NE6 S_NE9 S_NE10 S_NE11 S_NE12 S_NE13` completed, but all three cases used `--ignore-route-errors`, and unrelated route warnings remained. This is diagnostic evidence only; it does not validate probability-flow routing or approve a production route. F47 keeps route approval **PENDING**.

### E_NS truck-route investigation — unresolved

The E_NS truck candidate remains **unresolved and not production-validated**. Preserved diagnostic runs repeatedly report a route-resolution failure for `flow_truck1_E_NS.9` from `E_NS4` to `E_NS5`. Enabling `vehroute-output.incomplete=true` did not record that vehicle, so the missing subtype/departure metadata was not recovered from vehroute output.

Static inspection of SUMO 1.27.1 source established that the flow-instance ID and concrete vehicle subtype are selected before route resolution. Capturing those values immediately before the failing route-resolution operation requires a disposable instrumented SUMO build. That investigation is currently **paused due to time constraints**. The prerequisite review found the SUMO source tree, CMake, and the supported Visual Studio C++ build environment unavailable on this machine; therefore the instrumented build has not been prepared or run.

This evidence does not establish a root cause, validate the candidate for production, or approve a demand change. Production route approval remains **PENDING**.

## Reproducibility decisions

| Setting | Current implementation/evidence | Decision status |
|---|---|---|
| SUMO seed | `28815` is the configured candidate and proposed common seed, not approved. | **PENDING** |
| Hourly reset | Backend starts a fresh SUMO session per hour and supplies the configured seed. Approval of resetting the same approved seed for every hour remains pending. | **PENDING** |
| Ramp-flow solver seed | Separate per-strategy RNG injection exists; F51 leaves `ramp_flow_solver_seed` null. | **PENDING / UNSET** |
| Solver RNG independence | The suite can create an independent generator per strategy from a common seed; policy approval is pending. | **PENDING** |
| Replication policy | One run versus multiple paired replications, count, and seed roster are unresolved. | **PENDING** |
| DQN training seeds | 42/123 values above describe checkpoint training provenance only; they are not runtime SUMO or solver seeds. | Assignment approval **PENDING** |

## Manifest and preflight readiness

F51 is explicitly `operational_manifest_candidate`, `operational_manifest: false`, `status: blocked_pending_approval`, and its preflight block says execution is unauthorized. Demand selection/hash and flow override are unset; approval records are pending; SUMO/solver policy values are null; active DQN checkpoint path/hash/seed fields are null. The four checkpoint paths/hashes/seeds occur only under `candidate` objects with `pending_owner_approval` status.

The parser and lifecycle documentation require a fully approved, preflight-enriched operational manifest. The parser rejects candidate-only manifests; approval validation rejects pending or incomplete records and null active assignments; preflight verifies input files/hashes and provenance before preparing handoffs. The F51 document therefore cannot pass the supported operational conversion/preflight path as-is and must not be made executable by promoting its candidate fields without approval. Fresh isolated output roots and collision checks are part of preparation; F51 itself has not created output directories.

## Remaining work before evaluation

### Research-owner / supervisor decisions

1. Decide the production S_NE1/S_NE2 demand-route disposition and approve an exact research-valid demand configuration; resolve the restriction externalization baseline as part of the input baseline decision.
2. Approve or defer each DQN family assignment by exact path, SHA-256, and training seed. Compatibility is established, but approval and hash-bound historical evaluation linkage are separate issues.
3. Approve SUMO seed, hourly reset policy, solver seed and RNG policy, and replication protocol.
4. Give separate explicit authorization for the actual full suite after all prior gates pass.

### Technical sequence after decisions

1. Record the decisions in a new operational manifest with active checkpoint assignments and approved demand/configuration hashes; keep the historical F51 candidate unchanged.
2. Resolve the SUMO inline/external restriction baseline and pin the resulting input/configuration hashes.
3. Run the supported manifest lifecycle: approved input → `preflight_suite()` with actual file/hash and provenance checks → fresh isolated runtime manifest and output roots → prepared eight handoffs.
4. Verify the four selected policies as required by the execution gate; no missing or mismatched policy may be skipped or substituted.
5. Obtain explicit runtime authorization, execute the eight-controller suite, and retain per-strategy provenance and full-day completion evidence.
6. Only after all eight complete with validated full coverage, run aggregation and final report generation into a fresh comparison directory.

## Evidence and limitations

Inspected current code/artifacts: `shared_sumo_evaluation_engine.py`, `sumo_calibrator_adapter.py`, their focused test sources, `evaluation_controller_registry.json`, `evaluation_suite_manifest.py`, `shared_evaluation_suite.py`, `F30_shared_evaluation_framework_readiness_audit.md`, `F35_final_dqn_checkpoint_decision_record.md`, `F46_supervisor_reproducibility_approval_package.md`, `F47_supervisor_demand_route_approval_package.md`, `F51_final_operational_manifest_candidate.json`, `F56_manifest_lifecycle.md`, and `SUMO_truck_speed_restriction_provenance_investigation.md`.

The F63 report itself and separate F57–F63 files were not present in the project root at review time; the timing behavior above was checked against current source and test declarations. The 201-test result and later seed-42 tensor verification are treated as reported evidence from the project record, not re-executed or reloaded in this audit. No runtime claim is made about full-day demand validity or eight-controller results.
