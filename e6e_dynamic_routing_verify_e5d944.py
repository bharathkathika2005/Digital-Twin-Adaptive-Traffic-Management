"""Controlled real-SUMO Geneva routing/output check; default is dry-run."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import shutil
import sys
import tempfile
import traceback
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parent
TOKEN = "e5d944"
DRIVER = Path(__file__).resolve()
CSV_PATH = PROJECT / f"e6e_vehicle_route_ops_{TOKEN}.csv"
REPORT_PATH = PROJECT / f"e6e_output_isolation_{TOKEN}.json"
MANIFEST_PATH = PROJECT / f"e6e_sha256_manifest_{TOKEN}.json"
SUMO_EXE = Path(r"C:\Program Files (x86)\Eclipse\Sumo\bin\sumo.exe")
ROUTE_SOURCE = "in/route/routesDistributions.rou.xml"
VEHICLE_FLOW_SOURCE = "in/flow/flows.flows.xml"

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def original_paths():
    paths = [
        PROJECT / "DT_GM_workday_dynamic_flow.sumocfg",
        PROJECT / "network_config.json",
        PROJECT / "simulation_config.json",
        PROJECT / "traffic_group_config.json",
    ]
    paths.extend(p for p in (PROJECT / "in").rglob("*") if p.is_file())
    paths.extend(PROJECT / name for name in (
        "sumo_session_backend.py", "sumo_dynamic_routing_adapter.py",
        "geneva_traffic_calculation_provider.py", "geneva_ramp_flow_provider.py",
        "traffic_group_calculator.py", "shared_sumo_evaluation_engine.py",
        "simulation_dataset_input.py", "dqn_prepared_evaluation_support.py",
    ))
    return sorted(paths)

def route_definitions(path: Path):
    root = ET.parse(path).getroot()
    known = set()
    distributions = {}
    route_edges = {}
    for node in root.iter():
        if node.tag in ("route", "routeDistribution") and node.get("id"):
            known.add(node.get("id"))
        if node.tag == "route" and node.get("id"):
            route_edges[node.get("id")] = node.get("edges", "").split()
    for node in root.iter():
        if node.tag == "routeDistribution" and node.get("id"):
            members = []
            for child in node.findall("./route"):
                member_id = child.get("refId") or child.get("id")
                edges = child.get("edges")
                if not edges and member_id:
                    edges = " ".join(route_edges.get(member_id, ()))
                if not member_id or not edges:
                    raise RuntimeError(
                        f"Route distribution {node.get('id')!r} has an unresolved member: "
                        f"{ET.tostring(child, encoding='unicode')}"
                    )
                members.append({"route_id": member_id, "edges": edges.split()})
            distributions[node.get("id")] = members
    return known, distributions

def make_synthetic_data(config):
    """Deterministic four-value records; q and route IDs use production providers."""
    groups = config["traffic_groups"]
    rows = {
        0: {"q1": 40.0, "q2": 120.0, "q3": 40.0, "q4": 20.0, "q5": 40.0, "q6": 60.0},
        1: {"q1": 80.0, "q2": 160.0, "q3": 20.0, "q4": 30.0, "q5": 30.0, "q6": 120.0},
        2: {"q1": 20.0, "q2": 100.0, "q3": 60.0, "q4": 40.0, "q5": 20.0, "q6": 80.0},
        60: {"q1": 40.0, "q2": 120.0, "q3": 40.0, "q4": 20.0, "q5": 40.0, "q6": 60.0},
    }
    data = {}
    ordered = sorted({detector for detector_list in groups.values() for detector in detector_list})
    detector_index = {detector: index for index, detector in enumerate(ordered)}
    for detector in ordered:
        group = next(name for name, members in groups.items() if detector in members)
        total = rows[0][group] / len(groups[group])
        i = detector_index[detector]
        data[detector] = [
            [total * .8, 80.0 + i * .25, total * .2, 65.0 + i * .2]
            for _ in range(61)
        ]
    for row, totals in rows.items():
        for group, members in groups.items():
            per_detector = totals[group] / len(members)
            for detector in members:
                i = detector_index[detector]
                data[detector][row] = [
                    per_detector * .8, 80.0 + i * .25,
                    per_detector * .2, 65.0 + i * .2,
                ]
    return data, rows

def state_snapshot(state):
    result = {}
    for kind in ("temporary", "permanent"):
        mapping = getattr(state, kind) or {}
        result[kind] = {
            key: [
                {"vehicle_ids": list(cohort[0]), "route_ids": list(cohort[1]),
                 "discovered_at_global_time_seconds": list(cohort[2])}
                for cohort in cohorts
            ]
            for key, cohorts in mapping.items()
        }
    return result

def add_allowed(allowed, state):
    for kind in ("temporary", "permanent"):
        mapping = getattr(state, kind) or {}
        for cohorts in mapping.values():
            for vehicle_ids, route_ids, _times in cohorts:
                for vehicle_id in vehicle_ids:
                    allowed.setdefault(vehicle_id, set()).update(route_ids)

def inventory(folder: Path):
    return {
        p.relative_to(folder).as_posix(): sha256(p)
        for p in sorted(folder.rglob("*")) if p.is_file()
    }

def route_snapshot(session):
    """Read route IDs and edge sequences through this session's connection."""
    vehicle = session.connection.vehicle
    return {
        vehicle_id: {
            "route_id": vehicle.getRouteID(vehicle_id),
            "route_edges": list(vehicle.getRoute(vehicle_id)),
        }
        for vehicle_id in vehicle.getIDList()
    }

def route_id_snapshot(session):
    vehicle = session.connection.vehicle
    return {
        vehicle_id: vehicle.getRouteID(vehicle_id)
        for vehicle_id in vehicle.getIDList()
    }

def is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False

def main():
    if any(path.exists() for path in (CSV_PATH, REPORT_PATH, MANIFEST_PATH)):
        raise FileExistsError("Unique E6E diagnostic outputs already exist; refusing overwrite.")
    sys.path.insert(0, str(PROJECT))
    import traci
    from geneva_ramp_flow_provider import GenevaRampFlowProvider
    from geneva_traffic_calculation_provider import GenevaTrafficCalculationProvider
    from shared_sumo_evaluation_engine import RoutingBoundaryContext, RoutingState
    from sumo_dynamic_routing_adapter import GenevaDynamicRoutingAdapter
    from sumo_session_backend import SumoSessionFactory
    from traffic_group_calculator import TrafficGroupCalculator

    sources = original_paths()
    before = {path.relative_to(PROJECT).as_posix(): sha256(path) for path in sources}
    temp_root = Path(tempfile.mkdtemp(prefix=f"dtgm_e6e_{TOKEN}_")).resolve()
    scenario = temp_root / "scenario"
    operation_log = []
    plan_log = []
    discovery_log = []
    sessions = []
    process_handles = []
    termination_records = []
    current_session = None
    calculations = None
    captured_error = None
    first_output_snapshot = None
    report = {
        "verdict": "INCOMPLETE",
        "sumo_version": "SUMO 1.27.1",
        "traci_module": str(Path(traci.__file__).resolve()),
        "traci_version_attribute": getattr(traci, "__version__", None),
        "temp_directory": str(temp_root),
        "input_file_count": len(before),
        "source_sha256_before": before,
        "source_sha256_after": {},
        "source_hashes_unchanged": None,
        "stages": {
            "inspection_and_staging": "NOT_RUN",
            "first_session_real_routing": "NOT_RUN",
            "permanent_cohort_retention": "NOT_RUN",
            "second_session_metadata_lifecycle": "NOT_RUN",
            "output_isolation": "NOT_RUN",
            "cleanup": "NOT_RUN",
        },
        "route_definitions": {},
        "route_plans": plan_log,
        "vehicle_discovery": discovery_log,
        "route_operations": operation_log,
        "sessions": [],
        "permanent_state_checks": {},
    }
    active = {"hour": 0, "minute": 0, "row": 0, "global_time": 0,
              "authorized": {}, "plan": None, "phase": ""}
    try:
        scenario.mkdir()
        shutil.copytree(PROJECT / "in", scenario / "in")
        for name in (
            "DT_GM_workday_dynamic_flow.sumocfg", "network_config.json",
            "simulation_config.json", "traffic_group_config.json",
        ):
            shutil.copy2(PROJECT / name, scenario / name)
        for rel, value in before.items():
            if rel.startswith("in/") or rel in (
                "DT_GM_workday_dynamic_flow.sumocfg", "network_config.json",
                "simulation_config.json", "traffic_group_config.json",
            ):
                staged = scenario / Path(rel)
                if not staged.is_file() or sha256(staged) != value:
                    raise RuntimeError(f"Staged SUMO input differs from original: {rel}")

        network = json.loads((scenario / "network_config.json").read_text(encoding="utf-8-sig"))
        sim = json.loads((scenario / "simulation_config.json").read_text(encoding="utf-8-sig"))
        traffic_config = json.loads((scenario / "traffic_group_config.json").read_text(encoding="utf-8-sig"))
        route_file = scenario / ROUTE_SOURCE
        route_ids, distribution_members = route_definitions(route_file)
        data, q_rows = make_synthetic_data(traffic_config)
        dataset_id = hashlib.sha256(
            json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        calculator = TrafficGroupCalculator(str(scenario / "traffic_group_config.json"))
        calculator.validate_detectors(data)
        simplex = GenevaRampFlowProvider(
            int(sim["num_simplex_runs"]), random_source=np.random.RandomState(42)
        )
        calculations = GenevaTrafficCalculationProvider(
            dataset_id=dataset_id,
            traffic_group_calculator=calculator,
            simplex_provider=simplex,
            network_config=network,
            simulation_config=sim,
            step_length_seconds=float(network["step_length"]),
            measurement_interval_seconds=int(sim["measurement_interval_seconds"]),
            known_route_ids=route_ids,
        )
        latest_plan = {"plan": None}
        active_adapter_ref = {}
        def plan_provider(session, prepared_data, context):
            plan = calculations.plan_provider(session, prepared_data, context)
            latest_plan["plan"] = plan
            plan_log.append({
                "hour_index": context.hour_index,
                "minute_index": context.minute_index,
                "demand_row_index": context.demand_row_index,
                "global_time_seconds": context.global_time_seconds,
                "route_ids": {key: value.route_id for key, value in plan.assignments.items()},
                "vehicle_ids": {key: list(value.vehicle_ids) for key, value in plan.assignments.items()},
                "discovered_cohorts": {
                    key: [
                        {"route_id": cohort.route_id, "vehicle_ids": list(cohort.vehicle_ids),
                         "discovered_at_global_time_seconds": cohort.discovered_at_global_time_seconds}
                        for cohort in value.discovered_cohorts
                    ]
                    for key, value in plan.assignments.items()
                },
            })
            if active["phase"] == "routing_update":
                for assignment in plan.assignments.values():
                    for cohort in assignment.discovered_cohorts:
                        for vehicle_id in cohort.vehicle_ids:
                            active["authorized"].setdefault(vehicle_id, set()).add(cohort.route_id)
            return plan

        routing = GenevaDynamicRoutingAdapter(
            network, plan_provider=plan_provider,
            routing_cleanup_interval_seconds=int(sim["routing_cleanup_interval_seconds"]),
            project_root=scenario, known_route_ids=route_ids,
        )
        report["dataset_id"] = dataset_id
        report["synthetic_q_inputs"] = q_rows
        report["synthetic_record_contract"] = [
            "car flow vehicles/hour", "car speed km/h",
            "truck flow vehicles/hour", "truck speed km/h",
        ]
        report["configured_route_ids_count"] = len(route_ids)
        report["route_definitions"] = distribution_members
        report["configured_routing_pairs"] = {
            key: {
                "start_edge": values[0],
                "next_edge": values[1],
                "route_start_id": values[2],
            }
            for key, values in routing.pairs.items()
        }
        runtime_output_root = temp_root / "sumo_outputs"
        runtime_output_root.mkdir()
        run_id = f"e6e_{TOKEN}_{uuid.uuid4().hex}"
        factory = SumoSessionFactory(
            sumocfg_path=scenario / network["sumocfg"],
            sumo_executable=SUMO_EXE,
            seed=int(sim["random_seed"]),
            output_directory=runtime_output_root,
            strategy_id="E6E-real-routing-isolation",
            run_id=run_id,
            start_simulation=False,
            quit_on_end=True,
            connect_retries=8,
        )

        def start_session(hour_index):
            nonlocal current_session
            session = factory(hour_index)
            sessions.append(session)
            current_session = session
            session.start()
            process = session.process
            process_handles.append(process)
            called = []
            for name in ("terminate", "kill"):
                original = getattr(process, name)
                def traced(*args, _name=name, _original=original, **kwargs):
                    called.append(_name)
                    return _original(*args, **kwargs)
                setattr(process, name, traced)
            termination_records.append({"hour_index": hour_index, "methods": called, "process": process})
            output_paths = [
                session.output_directory,
                session.run_local_sumocfg,
                session.log_path,
                *session.detector_output_paths,
            ]
            if any(path is None or not is_within(Path(path), temp_root) for path in output_paths):
                raise RuntimeError(
                    f"Session {hour_index} generated an output path outside the fresh test directory."
                )
            if not session.run_local_sumocfg.is_file() or not session.output_directory.is_dir():
                raise RuntimeError(f"Session {hour_index} did not create its isolated SUMO configuration/output directory.")
            if session.simulation_time_seconds() != 0.0:
                raise RuntimeError(f"Session {hour_index} did not start paused at 0.0 seconds.")
            return session, called

        conn0 = None
        state = RoutingState()
        session0, _term0 = start_session(0)
        conn0 = session0.connection
        route_runtime_ids = set(conn0.route.getIDList())
        if not route_ids.issubset(route_runtime_ids):
            missing = sorted(route_ids - route_runtime_ids)
            raise RuntimeError(f"SUMO did not load configured route IDs: {missing[:15]}")
        if conn0.calibrator.getIDList() is None:
            raise RuntimeError("SUMO route session is missing its calibrator API.")
        report["sessions"].append({
            "hour_index": 0, "label": session0.connection_label,
            "connection_version": conn0.getVersion(),
            "output_directory": str(session0.output_directory),
            "run_local_sumocfg": str(session0.run_local_sumocfg),
            "log_path": str(session0.log_path),
            "detector_output_paths": [str(p) for p in session0.detector_output_paths],
            "loaded_route_id_count": len(route_runtime_ids),
            "simulation_start_time": session0.simulation_time_seconds(),
        })
        report["stages"]["inspection_and_staging"] = "PASS"

        def context(hour, minute):
            row = hour * 60 + minute
            return RoutingBoundaryContext(
                hour_index=hour, minute_index=minute, demand_row_index=row,
                global_time_seconds=row * 60, session_time_seconds=minute * 60.0,
            )

        # Initial route setup is pre-step and uses row zero's production plan.
        state = routing.initial_route_setup(session0, data, context(0, 0), state)
        report["initial_routing_state"] = state_snapshot(state)

        def discover_interval(session, hour, minute):
            row = hour * 60 + minute
            start = session.simulation_time_seconds()
            samples = 0
            for step_index in range(240):
                session.simulation_step()
                sample_time = start + (step_index + 1) * float(network["step_length"])
                if step_index % calculations.steps_per_measurement == 0:
                    calculations.step_vehicle_discovery(
                        session, hour, minute, row, step_index, sample_time
                    )
                    samples += 1
            expected_end = start + 60.0
            actual_end = session.simulation_time_seconds()
            if not math.isclose(actual_end, expected_end, rel_tol=0, abs_tol=1e-9):
                raise RuntimeError(f"Hour {hour} minute {minute} ended at {actual_end}, expected {expected_end}.")
            discovery_log.append({
                "hour_index": hour, "minute_index": minute, "demand_row_index": row,
                "global_time_start": row * 60, "global_time_end": (row + 1) * 60,
                "simulation_steps": 240, "one_second_discovery_samples": samples,
                "discovered_ids_by_route_pair": {
                    key: list(values) for key, values in calculations._interval_route_cohorts.items()
                },
            })

        def route_update(session, hour, minute, current_state):
            active.update({
                "phase": "routing_update", "hour": hour, "minute": minute,
                "row": hour * 60 + minute, "global_time": (hour * 60 + minute) * 60,
                "authorized": {},
            })
            add_allowed(active["authorized"], current_state)
            state_before = state_snapshot(current_state)
            routes_before = route_snapshot(session)
            # Trace only the session-owned vehicle API. Calls still delegate to
            # the actual production TraCI method with unchanged arguments.
            vehicle_api = session.connection.vehicle
            original_set = vehicle_api.setRouteID
            phase_ops = []
            def traced_set_route(vehicle_id, requested_route):
                allowed_routes = active["authorized"].get(vehicle_id, set())
                if requested_route not in allowed_routes:
                    entry = {
                        "hour_index": hour, "minute_index": minute,
                        "global_time_seconds": active["global_time"],
                        "vehicle_id": vehicle_id,
                        "requested_route_id": requested_route,
                        "returned": False,
                        "error": "Adapter attempted an unauthorized vehicle/route change.",
                        "authorized_route_ids": sorted(allowed_routes),
                    }
                    phase_ops.append(entry)
                    operation_log.append(entry)
                    raise RuntimeError(
                        f"Adapter attempted unexpected vehicle/route change: "
                        f"{vehicle_id!r} -> {requested_route!r}."
                    )
                old_route = vehicle_api.getRouteID(vehicle_id)
                old_edges = list(vehicle_api.getRoute(vehicle_id))
                try:
                    all_routes_before = route_id_snapshot(session)
                    result = original_set(vehicle_id, requested_route)
                    actual_route = vehicle_api.getRouteID(vehicle_id)
                    actual_edges = list(vehicle_api.getRoute(vehicle_id))
                    all_routes_after = route_id_snapshot(session)
                    collateral_changes = sorted(
                        candidate_id
                        for candidate_id in set(all_routes_before) | set(all_routes_after)
                        if candidate_id != vehicle_id
                        and all_routes_before.get(candidate_id) != all_routes_after.get(candidate_id)
                    )
                    members = distribution_members.get(requested_route, [])
                    accepted = actual_route == requested_route or any(
                        actual_route == member["route_id"] and actual_edges == member["edges"]
                        for member in members
                    )
                    entry = {
                        "hour_index": hour, "minute_index": minute,
                        "global_time_seconds": active["global_time"],
                        "vehicle_id": vehicle_id, "old_route_id": old_route,
                        "old_route_edges": old_edges, "requested_route_id": requested_route,
                        "returned_route_id": actual_route, "returned_route_edges": actual_edges,
                        "returned": True, "route_readback_matches_distribution": accepted,
                        "collateral_vehicle_route_changes": collateral_changes,
                        "authorized_route_ids": sorted(allowed_routes),
                    }
                    phase_ops.append(entry)
                    operation_log.append(entry)
                    if not accepted:
                        raise RuntimeError(
                            f"SUMO route readback for {vehicle_id!r} is not a member of "
                            f"requested route distribution {requested_route!r}."
                        )
                    if collateral_changes:
                        raise RuntimeError(
                            "One route assignment changed unrelated vehicle routes: "
                            f"{collateral_changes[:20]!r}."
                        )
                    return result
                except BaseException as exc:
                    if not any(item.get("vehicle_id") == vehicle_id and item.get("requested_route_id") == requested_route for item in phase_ops):
                        entry = {
                            "hour_index": hour, "minute_index": minute,
                            "global_time_seconds": active["global_time"],
                            "vehicle_id": vehicle_id, "old_route_id": old_route,
                            "old_route_edges": old_edges, "requested_route_id": requested_route,
                            "returned": False, "error": f"{type(exc).__name__}: {exc}",
                            "authorized_route_ids": sorted(allowed_routes),
                        }
                        phase_ops.append(entry)
                        operation_log.append(entry)
                    raise
            vehicle_api.setRouteID = traced_set_route
            updated = routing.routing_update(
                session, data, context(hour, minute), current_state
            )
            routes_after = route_snapshot(session)
            operations_by_vehicle = {item["vehicle_id"] for item in phase_ops}
            route_changes = {
                vehicle_id: {
                    "before": routes_before.get(vehicle_id),
                    "after": routes_after.get(vehicle_id),
                }
                for vehicle_id in set(routes_before) | set(routes_after)
                if routes_before.get(vehicle_id) != routes_after.get(vehicle_id)
            }
            unexpected_changes = sorted(set(route_changes) - operations_by_vehicle)
            report.setdefault("vehicle_route_snapshots", []).append({
                "hour_index": hour,
                "minute_index": minute,
                "global_time_seconds": active["global_time"],
                "vehicle_count_before": len(routes_before),
                "vehicle_count_after": len(routes_after),
                "route_changes": route_changes,
                "unexpected_vehicle_changes": unexpected_changes,
                "all_route_changes_were_logged_operations": not unexpected_changes,
            })
            if unexpected_changes:
                raise RuntimeError(
                    "Vehicles changed routes without an adapter setRouteID operation: "
                    f"{unexpected_changes[:20]!r}."
                )
            active["phase"] = ""
            return updated, state_before, state_snapshot(updated), phase_ops

        discover_interval(session0, 0, 0)
        if session0.simulation_time_seconds() != 60.0:
            raise RuntimeError("First session did not reach its minute-1 boundary.")
        state, before_minute1, after_minute1, ops1 = route_update(session0, 0, 1, state)
        discovered_at_minute1 = plan_log[-1]["discovered_cohorts"]
        promotion_checks = []
        permanent_after_minute1 = after_minute1["permanent"]
        for pair, cohorts in discovered_at_minute1.items():
            for cohort in cohorts:
                for vehicle_id in sorted(set(cohort["vehicle_ids"])):
                    route_id = cohort["route_id"]
                    discovered_at = cohort["discovered_at_global_time_seconds"]
                    retained = any(
                        vehicle_id in stored["vehicle_ids"]
                        and stored["route_ids"] == [route_id]
                        and stored["discovered_at_global_time_seconds"] == [discovered_at]
                        for stored in permanent_after_minute1.get(pair, [])
                    )
                    routed = any(
                        operation["vehicle_id"] == vehicle_id
                        and operation.get("requested_route_id") == route_id
                        and operation.get("returned") is True
                        for operation in ops1
                    )
                    promotion_checks.append({
                        "pair": pair,
                        "vehicle_id": vehicle_id,
                        "route_id": route_id,
                        "discovered_at_global_time_seconds": discovered_at,
                        "retained_in_permanent_state": retained,
                        "successfully_routed_with_discovery_route": routed,
                        "pass": retained or routed,
                    })
        report["permanent_state_checks"]["minute1_promotion"] = promotion_checks
        report["permanent_state_checks"]["minute1_promotion_pass"] = all(
            check["pass"] for check in promotion_checks
        )
        report["permanent_state_checks"]["minute1_promoted_or_routed_count"] = len(promotion_checks)
        if promotion_checks and not report["permanent_state_checks"]["minute1_promotion_pass"]:
            raise RuntimeError("A discovered temporary cohort was neither promoted nor routed at minute 1.")
        report["minute_1_routing"] = {
            "time_seconds": 60.0, "state_before": before_minute1,
            "state_after": after_minute1, "operations": ops1,
            "promotion_checks": promotion_checks,
        }
        discover_interval(session0, 0, 1)
        if session0.simulation_time_seconds() != 120.0:
            raise RuntimeError("First session did not reach its minute-2 boundary.")
        prior_permanent = state_snapshot(state)["permanent"]
        state, before_minute2, after_minute2, ops2 = route_update(session0, 0, 2, state)
        report["minute_2_routing"] = {
            "time_seconds": 120.0, "state_before": before_minute2,
            "state_after": after_minute2, "operations": ops2,
        }
        # A permanent cohort may be pruned only when all its members were
        # successfully routed/removed from that cohort; otherwise its route
        # identity and discovery time must remain unchanged across the new plan.
        after_permanent = after_minute2["permanent"]
        retained_checks = []
        for pair, cohorts in prior_permanent.items():
            after_cohorts = after_permanent.get(pair, [])
            for old in cohorts:
                old_ids = set(old["vehicle_ids"])
                for vehicle_id in old_ids:
                    matching = [
                        c for c in after_cohorts
                        if vehicle_id in c["vehicle_ids"]
                        and c["route_ids"] == old["route_ids"]
                        and c["discovered_at_global_time_seconds"] == old["discovered_at_global_time_seconds"]
                    ]
                    routed_at_boundary = any(
                        op["vehicle_id"] == vehicle_id and op.get("requested_route_id") in old["route_ids"]
                        for op in ops2
                    )
                    retained_checks.append({
                        "pair": pair, "vehicle_id": vehicle_id,
                        "original_route_ids": old["route_ids"],
                        "retained_with_same_route": bool(matching),
                        "routed_with_original_route": routed_at_boundary,
                        "pass": bool(matching) or routed_at_boundary,
                    })
        report["permanent_state_checks"]["minute2_retention"] = retained_checks
        report["permanent_state_checks"]["minute2_retention_pass"] = all(
            item["pass"] for item in retained_checks
        )
        if prior_permanent and not report["permanent_state_checks"]["minute2_retention_pass"]:
            raise RuntimeError("A prior permanent cohort was lost or changed without a matching route operation.")
        report["stages"]["permanent_cohort_retention"] = (
            "PASS" if prior_permanent else "INCOMPLETE"
        )
        report["stages"]["first_session_real_routing"] = (
            "PASS" if operation_log else "INCOMPLETE"
        )

        # Close the first hourly session before starting the next; take a
        # content snapshot that must remain unchanged through session two.
        session0_output = session0.output_directory
        session0_label = session0.connection_label
        connection0 = session0.connection
        process0 = session0.process
        session0_end_time = session0.simulation_time_seconds()
        session0.close()
        try:
            traci.getConnection(session0_label)
            label0_gone = False
        except Exception:
            label0_gone = True
        if not label0_gone or process0.poll() is None:
            raise RuntimeError("First session resources did not close before the next session.")
        report["sessions"][0].update({
            "connection_label_unregistered": label0_gone,
            "process_exit_code": process0.poll(),
            "termination_methods": next(item["methods"] for item in termination_records if item["hour_index"] == 0),
            "simulation_end_time": session0_end_time,
            "steps_executed": 480,
        })
        first_output_snapshot = inventory(session0_output)
        report["sessions"][0]["output_file_hashes_after_close"] = first_output_snapshot

        permanent_before_hour1 = state_snapshot(state)["permanent"]
        permanent_metadata_count = sum(
            len(cohorts) for cohorts in permanent_before_hour1.values()
        )
        state_for_hour1 = RoutingState(permanent=state.permanent)
        session1, _term1 = start_session(1)
        connection1 = session1.connection
        if connection1 is connection0 or session1.connection_label == session0_label:
            raise RuntimeError("Second hour reused the first session connection or label.")
        if session1.output_directory == session0_output:
            raise RuntimeError("Second hour reused the first output directory.")
        route_runtime_ids_1 = set(connection1.route.getIDList())
        if not route_ids.issubset(route_runtime_ids_1):
            raise RuntimeError("Second SUMO session did not load expected routes.")
        state_after_hour1_setup = routing.initial_route_setup(
            session1, data, context(1, 0), state_for_hour1
        )
        permanent_after_hour1 = state_snapshot(state_after_hour1_setup)["permanent"]
        report["permanent_state_checks"]["hour_boundary"] = {
            "permanent_state_before": permanent_before_hour1,
            "permanent_state_after_initial_setup": permanent_after_hour1,
            "permanent_metadata_count": permanent_metadata_count,
            "metadata_present": permanent_metadata_count > 0,
            "unchanged": permanent_metadata_count > 0
                and permanent_before_hour1 == permanent_after_hour1,
            "temporary_state_reset": not state_snapshot(state_after_hour1_setup)["temporary"]
                or all(not c["vehicle_ids"] for cs in state_snapshot(state_after_hour1_setup)["temporary"].values() for c in cs),
        }
        if permanent_metadata_count > 0 and not report["permanent_state_checks"]["hour_boundary"]["unchanged"]:
            raise RuntimeError("Permanent route metadata changed across hourly session startup.")
        session1.simulation_step()
        report["sessions"].append({
            "hour_index": 1, "label": session1.connection_label,
            "connection_version": connection1.getVersion(),
            "output_directory": str(session1.output_directory),
            "run_local_sumocfg": str(session1.run_local_sumocfg),
            "log_path": str(session1.log_path),
            "detector_output_paths": [str(p) for p in session1.detector_output_paths],
            "loaded_route_id_count": len(route_runtime_ids_1),
            "simulation_start_time": 0.0,
            "permanent_metadata_retained": report["permanent_state_checks"]["hour_boundary"]["unchanged"],
            "vehicle_objects_carried": False,
            "steps_executed": 1,
        })
        session1_output = session1.output_directory
        session1_label = session1.connection_label
        process1 = session1.process
        session1.close()
        try:
            traci.getConnection(session1_label)
            label1_gone = False
        except Exception:
            label1_gone = True
        if not label1_gone or process1.poll() is None:
            raise RuntimeError("Second session resources did not close.")
        report["sessions"][1].update({
            "connection_label_unregistered": label1_gone,
            "process_exit_code": process1.poll(),
            "termination_methods": next(item["methods"] for item in termination_records if item["hour_index"] == 1),
        })
        first_after = inventory(session0_output)
        second_files = inventory(session1_output)
        report["output_isolation"] = {
            "session0_directory": str(session0_output),
            "session1_directory": str(session1_output),
            "directories_distinct": session0_output != session1_output,
            "sumocfg_paths_distinct": session0.run_local_sumocfg != session1.run_local_sumocfg,
            "log_paths_distinct": session0.log_path != session1.log_path,
            "detector_output_paths_distinct": not (
                set(session0.detector_output_paths) & set(session1.detector_output_paths)
            ),
            "session0_files_unchanged_after_session1": first_output_snapshot == first_after,
            "session1_output_file_count": len(second_files),
            "session0_files_before_second": first_output_snapshot,
            "session0_files_after_second": first_after,
            "session1_files": second_files,
        }
        isolation_pass = all((
            report["output_isolation"]["directories_distinct"],
            report["output_isolation"]["sumocfg_paths_distinct"],
            report["output_isolation"]["log_paths_distinct"],
            report["output_isolation"]["detector_output_paths_distinct"],
            report["output_isolation"]["session0_files_unchanged_after_session1"],
        ))
        report["stages"]["output_isolation"] = "PASS" if isolation_pass else "FAIL"
        if permanent_metadata_count > 0:
            report["stages"]["second_session_metadata_lifecycle"] = (
                "PASS" if report["permanent_state_checks"]["hour_boundary"]["unchanged"]
                and report["permanent_state_checks"]["hour_boundary"]["temporary_state_reset"]
                else "FAIL"
            )
        else:
            report["stages"]["second_session_metadata_lifecycle"] = "INCOMPLETE"
    except BaseException as exc:
        captured_error = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
    finally:
        cleanup_ok = True
        for session in reversed(sessions):
            process = session.process
            if process is None:
                process = next(
                    (item["process"] for item in termination_records
                     if item["hour_index"] == session.hour_index),
                    None,
                )
            try:
                label = session.connection_label
                session.close()
                try:
                    traci.getConnection(label)
                    label_gone = False
                except Exception:
                    label_gone = True
                code = None if process is None else process.poll()
                alive = False if process is None else code is None
                report.setdefault("final_cleanup", []).append({
                    "label": label, "label_unregistered": label_gone,
                    "process_exit_code": code, "process_alive": alive,
                    "process_was_created": process is not None,
                    "termination_methods": next(
                        (item["methods"] for item in termination_records if item["process"] is process), []
                    ),
                    "close_succeeded": True,
                })
                if not label_gone or alive is not False:
                    cleanup_ok = False
            except BaseException as exc:
                cleanup_ok = False
                report.setdefault("final_cleanup", []).append({
                    "label": session.connection_label, "close_succeeded": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "process_exit_code": None if process is None else process.poll(),
                    "process_alive": False if process is None else process.poll() is None,
                    "process_was_created": process is not None,
                })
                if captured_error is None:
                    captured_error = {"type": type(exc).__name__, "message": f"cleanup: {exc}"}
        report["stages"]["cleanup"] = "PASS" if cleanup_ok else "FAIL"
        after = {path.relative_to(PROJECT).as_posix(): sha256(path) for path in sources}
        report["source_sha256_after"] = after
        report["source_hashes_unchanged"] = before == after
        report["source_hash_mismatches"] = [name for name in before if before.get(name) != after.get(name)]
        report["error"] = captured_error
        if captured_error is not None or not cleanup_ok or not report["source_hashes_unchanged"] or any(
            status == "FAIL" for status in report["stages"].values()
        ):
            report["verdict"] = "FAIL"
        elif any(status in ("NOT_RUN", "INCOMPLETE") for status in report["stages"].values()):
            report["verdict"] = "PASS WITH GAPS"
        else:
            report["verdict"] = "PASS"

        if cleanup_ok and report["source_hashes_unchanged"]:
            shutil.rmtree(temp_root)
            report["temporary_directory_removed"] = True
        else:
            report["temporary_directory_removed"] = False

        with CSV_PATH.open("x", newline="", encoding="utf-8") as handle:
            fields = sorted({key for row in operation_log for key in row})
            writer = csv.DictWriter(handle, fieldnames=fields or ["event"], extrasaction="ignore")
            writer.writeheader()
            writer.writerows(operation_log)
        manifest = {
            "sha256_algorithm": "SHA-256",
            "files_before": before,
            "files_after": after,
            "all_original_inputs_and_sources_unchanged": report["source_hashes_unchanged"],
            "mismatched_paths": report["source_hash_mismatches"],
        }
        with MANIFEST_PATH.open("x", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2, sort_keys=True)
        with REPORT_PATH.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, default=str)
        if calculations is not None:
            calculations.close()

    print(json.dumps({
        "verdict": report["verdict"], "stages": report["stages"],
        "route_operation_count": len(operation_log),
        "discovered_cohort_count": sum(
            len(cohorts) for plan in plan_log for cohorts in plan["discovered_cohorts"].values()
        ),
        "output_isolation": report.get("output_isolation"),
        "source_hashes_unchanged": report["source_hashes_unchanged"],
        "temporary_directory_removed": report.get("temporary_directory_removed"),
        "csv": str(CSV_PATH), "report": str(REPORT_PATH),
        "manifest": str(MANIFEST_PATH),
        "error": report["error"],
    }, indent=2, default=str))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="authorize the isolated real-SUMO routing test")
    args = parser.parse_args()
    if not args.run:
        print("Dry-run only. Pass --run to start two isolated SUMO sessions.")
        raise SystemExit(0)
    raise SystemExit(main())
