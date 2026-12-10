"""Run static preflight only for a fresh evaluation suite."""
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

from evaluation_suite_manifest import (
    EvaluationSuitePlan,
    SuiteStrategyPlan,
    preflight_suite,
)
from shared_evaluation_suite import prepare_evaluation_suite
from shared_sumo_evaluation_engine import EvaluationSchedule
from sumo_session_backend import _slug_with_digest
from traffic_group_calculator import TrafficGroupCalculator


def main():
    project_root = Path(__file__).resolve().parent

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

    unique_suffix = uuid.uuid4().hex[:12]
    unique_suite_id = f"f51_preflight_{unique_suffix}"
    temp_base = Path(tempfile.gettempdir()).resolve()
    suite_root = temp_base / unique_suite_id
    session_output_base = suite_root / "session_outputs"

    print("=== CREATING FRESH SUITE FOR STATIC PREFLIGHT ===")
    print(f"Suite ID: {unique_suite_id}")
    print(f"Suite Root: {suite_root}")
    print(f"Session Output Base: {session_output_base}")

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

    payload_info = f51.get("dataset_payload") or f51.get("payload")
    payload_path = Path(payload_info["path"])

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

    print("\nRunning fresh static preflight only (no SUMO, no execution)...")
    prepared_suite = prepare_evaluation_suite(
        plan,
        traffic_group_calculator=calculator,
    )

    m = prepared_suite.manifest_store.manifest
    print("\n=== PREFLIGHT RESULTS ===")
    print(f"Suite status: {m['suite_status']}")
    print(f"Preflight errors count: {len(m['preflight_errors'])}")
    print(f"Preflight errors: {m['preflight_errors']}")
    print("Strategy statuses:")
    for s in m["strategies"]:
        print(f"  {s['strategy_id']}: preflight={s['preflight_status']}, handoff={s['handoff_status']}, execution={s['execution_status']}, checkpoint_hash={s.get('checkpoint_sha256')}")


if __name__ == "__main__":
    main()
