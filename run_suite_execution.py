"""Execute the authorized eight-strategy evaluation for suite f51_preflight_97bba5312cba."""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from evaluation_suite_manifest import (
    DQN_STRATEGY_IDS,
    EXPECTED_STRATEGY_IDS,
    SuiteManifestStore,
    evaluation_suite_plan_from_manifest,
)
from shared_evaluation_prepared_input import build_prepared_shared_evaluation
from shared_evaluation_suite import (
    PreparedEvaluationSuite,
    _production_schedule,
    _strategy_plan_map,
    execute_evaluation_suite,
    verify_suite_inference_policies,
)
from traffic_group_calculator import TrafficGroupCalculator


def main():
    suite_id = "f51_preflight_00fa9dd91e1d"
    suite_root = Path(r"C:\Users\bhara\AppData\Local\Temp\f51_preflight_00fa9dd91e1d")
    manifest_path = suite_root / "suite_manifest.json"

    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    print("=== STARTING AUTHORIZED EIGHT-STRATEGY EVALUATION ===")
    print(f"Suite ID: {suite_id}")
    print(f"Suite Status: {manifest['suite_status']}")
    print(f"Policy Verification Status: {manifest['policy_verification_status']}")

    if manifest["suite_status"] != "preflight_passed":
        raise ValueError(f"Suite status is not preflight_passed: {manifest['suite_status']}")

    # 1. Parse typed plan from existing preflight-passed manifest
    plan = evaluation_suite_plan_from_manifest(manifest)
    store = SuiteManifestStore(suite_root, manifest)
    calculator = TrafficGroupCalculator()
    schedule = _production_schedule(plan)
    strategies = _strategy_plan_map(plan)

    # 2. Construct all eight prepared handoffs
    prepared = {}
    for strategy_id in EXPECTED_STRATEGY_IDS:
        entry = strategies[strategy_id]
        dqn_strategy = strategy_id in DQN_STRATEGY_IDS
        solver_rng = np.random.default_rng(plan.ramp_flow_solver_seed)
        handoff = build_prepared_shared_evaluation(
            payload_path=plan.payload_path,
            reporting_labels_path=plan.reporting_labels_path,
            dataset_config=plan.dataset_config,
            network_config=plan.network_config,
            traffic_group_config=plan.traffic_group_config,
            simulation_config=plan.simulation_config,
            traffic_group_calculator=calculator,
            strategy_id=strategy_id,
            output_root=entry.output_root,
            session_output_base=plan.session_output_base,
            run_id=entry.run_id,
            project_root=plan.project_root,
            controller_registry_path=(plan.controller_registry_path if dqn_strategy else None),
            checkpoint_path=(entry.checkpoint_path if dqn_strategy else None),
            expected_checkpoint_sha256=(entry.checkpoint_sha256 if dqn_strategy else None),
            schedule=schedule,
            flow_file_override=plan.flow_file_override,
            simplex_random_source=solver_rng,
            runtime_provenance_context={
                "suite_id": plan.suite_id,
                "controller_id": strategy_id,
                "controller_type": "dqn" if dqn_strategy else "fixed_vsl",
                "checkpoint_path": None if entry.checkpoint_path is None else str(entry.checkpoint_path),
                "checkpoint_sha256": entry.checkpoint_sha256,
                "checkpoint_seed": entry.checkpoint_seed,
                "effective_random_seeds": {
                    "sumo_seed": plan.simulation_config.get("random_seed"),
                    "ramp_flow_solver_seed": plan.ramp_flow_solver_seed,
                },
                "seed_policy": {
                    "sumo_seed_reset_each_hour": plan.sumo_seed_reset_each_hour,
                    "ramp_flow_rng_independence_policy": plan.ramp_flow_rng_independence_policy,
                    "replication_policy": plan.replication_policy,
                },
            },
        )
        prepared[strategy_id] = handoff

    suite = PreparedEvaluationSuite(plan, store, prepared)
    suite.require_complete_handoffs()

    # 3. Load and verify policies on the exact in-memory suite
    print("\n1. Loading and verifying DQN inference policies on in-memory suite...")
    verified_suite = verify_suite_inference_policies(
        suite,
        allow_checkpoint_loading=True,
    )
    print("   All four DQN checkpoints loaded and verified successfully!")
    print(f"   policies_verified: {verified_suite.policies_verified}")
    print(f"   Policy verification status: {verified_suite.manifest_store.manifest['policy_verification_status']}")

    # 4. Immediately execute all eight strategies using the EXACT SAME verified in-memory suite
    print("\n2. Executing evaluation suite across all 8 strategies (24 simulated hours each)...")
    start_time = time.time()
    results = execute_evaluation_suite(verified_suite, allow_execution=True)
    elapsed = time.time() - start_time

    print(f"\n=== SUITE EXECUTION COMPLETED IN {elapsed:.2f} SECONDS ===")
    print(f"Completed strategies: {list(results.keys())}")
    print(f"Final suite status: {verified_suite.manifest_store.manifest['suite_status']}")
    print(f"Suite complete: {verified_suite.manifest_store.manifest['suite_complete']}")


if __name__ == "__main__":
    main()
