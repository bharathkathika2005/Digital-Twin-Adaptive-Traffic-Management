"""Authorized clean retry execution runner for the eight-strategy SUMO evaluation suite."""
import json
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

from evaluation_suite_manifest import (
    EvaluationSuitePlan,
    SuiteStrategyPlan,
    preflight_suite,
)
from shared_evaluation_suite import (
    execute_evaluation_suite,
    prepare_evaluation_suite,
    verify_suite_inference_policies,
)
from shared_sumo_evaluation_engine import EvaluationSchedule
from sumo_session_backend import _slug_with_digest
from traffic_group_calculator import TrafficGroupCalculator


def main():
    project_root = Path(__file__).resolve().parent

    # 1. Load approved F51 candidate and project configurations
    f51_candidate_path = project_root / "F51_final_operational_manifest_candidate.json"
    with open(f51_candidate_path, "r", encoding="utf-8") as f:
        f51 = json.load(f)

    with open(project_root / "dataset_config.json", "r", encoding="utf-8") as f:
        dataset_config = json.load(f)
    with open(project_root / "network_config.json", "r", encoding="utf-8") as f:
        network_config = json.load(f)
    with open(project_root / "traffic_group_config.json", "r", encoding="utf-8") as f:
        traffic_group_config = json.load(f)
    with open(project_root / "simulation_config.json", "r", encoding="utf-8") as f:
        simulation_config = json.load(f)

    # 2. Generate a unique new suite ID and fresh temporary suite root
    unique_suffix = uuid.uuid4().hex[:12]
    unique_suite_id = f"f51_eval_{unique_suffix}"
    temp_base = Path(tempfile.gettempdir()).resolve()
    suite_root = temp_base / unique_suite_id
    session_output_base = suite_root / "session_outputs"

    print("=== STARTING AUTHORIZED CLEAN RETRY FOR EIGHT-STRATEGY EVALUATION ===")
    print(f"Suite ID: {unique_suite_id}")
    print(f"Suite Root: {suite_root}")
    print(f"Session Output Base: {session_output_base}")

    # Build strategy plans with exact _slug_with_digest layout required by SumoSessionFactory
    strategies = []
    for st in f51["strategies"]:
        strat_id = st["strategy_id"]
        run_id = f"{unique_suite_id}_{strat_id}"
        out_root = session_output_base / _slug_with_digest(strat_id) / run_id
        plan_st = SuiteStrategyPlan(
            strategy_id=strat_id,
            run_id=run_id,
            output_root=out_root,
            fixed_speed_kmh=st.get("fixed_speed_kmh"),
            checkpoint_path=st.get("checkpoint_path"),
            checkpoint_sha256=st.get("checkpoint_sha256"),
            checkpoint_seed=st.get("checkpoint_seed"),
        )
        strategies.append(plan_st)

    # Extract payload path from dataset_payload
    payload_info = f51.get("dataset_payload") or f51.get("payload")
    payload_path = Path(payload_info["path"])

    # Build the typed suite plan
    plan = EvaluationSuitePlan(
        suite_id=unique_suite_id,
        suite_root=suite_root,
        session_output_base=session_output_base,
        payload_path=payload_path,
        reporting_labels_path=payload_info.get("reporting_labels_path"),
        project_root=project_root,
        dataset_config=dataset_config,
        network_config=network_config,
        traffic_group_config=traffic_group_config,
        simulation_config=simulation_config,
        demand_flow_selection=f51.get("demand_flow_selection"),
        flow_file_override=f51.get("flow_file_override"),
        controller_registry_path=project_root / "evaluation_controller_registry.json",
        schedule=EvaluationSchedule(
            hours=f51["schedule"]["hours"],
            step_length_seconds=f51["schedule"]["step_length_seconds"],
            decision_interval_seconds=f51["schedule"]["decision_interval_seconds"],
        ),
        strategies=strategies,
        ramp_flow_solver_seed=f51["ramp_flow_solver_seed"],
        sumo_seed_reset_each_hour=f51["seed_policy"]["sumo_seed_reset_each_hour"],
        ramp_flow_rng_independence_policy=f51["seed_policy"]["ramp_flow_rng_independence_policy"],
        replication_policy=f51["seed_policy"]["replication_policy"],
        approval_metadata=f51.get("approval_metadata"),
    )

    calculator = TrafficGroupCalculator()

    # 3. Prepare the fresh suite: creates suite root, runs fresh F7 static preflight, and creates handoffs
    print("\n1. Preparing evaluation suite (fresh F7 static preflight & handoffs)...")
    prepared_suite = prepare_evaluation_suite(
        plan,
        traffic_group_calculator=calculator,
    )
    print("   Fresh preflight passed successfully!")
    print(f"   Manifest path: {prepared_suite.manifest_store.manifest_path}")
    print(f"   Suite status: {prepared_suite.manifest_store.manifest['suite_status']}")

    # 4. In the SAME process, load and verify policies on the exact returned in-memory suite
    print("\n2. Loading and verifying DQN inference policies on in-memory suite...")
    verified_suite = verify_suite_inference_policies(
        prepared_suite,
        allow_checkpoint_loading=True,
    )
    print("   All four DQN checkpoints loaded and verified successfully!")
    print(f"   policies_verified: {verified_suite.policies_verified}")
    print(f"   Policy verification status: {verified_suite.manifest_store.manifest['policy_verification_status']}")

    # 5. Immediately execute all eight strategies using the SAME verified in-memory suite
    print("\n3. Executing evaluation suite across all 8 strategies (24 simulated hours each)...")
    start_time = time.time()
    results = execute_evaluation_suite(verified_suite, allow_execution=True)
    elapsed = time.time() - start_time

    print(f"\n=== SUITE EXECUTION COMPLETED IN {elapsed:.2f} SECONDS ===")
    print(f"Completed strategies: {list(results.keys())}")
    print(f"Final suite status: {verified_suite.manifest_store.manifest['suite_status']}")
    print(f"Suite complete: {verified_suite.manifest_store.manifest['suite_complete']}")


if __name__ == "__main__":
    main()
