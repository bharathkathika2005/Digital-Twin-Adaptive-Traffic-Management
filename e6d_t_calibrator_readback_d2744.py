"""Isolated SUMO 1.27.1 calibrator readback diagnostic; default is dry-run."""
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
TOKEN = "d2744"
CSV_PATH = PROJECT / f"e6d_t_calibrator_readback_{TOKEN}.csv"
REPORT_PATH = PROJECT / f"e6d_t_calibrator_readback_{TOKEN}.json"
SUMO_EXE = Path(r"C:\Program Files (x86)\Eclipse\Sumo\bin\sumo.exe")
IDS = (
    "caliCar1_E_NS5_0", "caliTruck1_E_NS5_0",
    "caliCar1_S_NE11_0", "caliTruck1_S_NE11_0",
    "caliCar1_N_ES147_0", "caliTruck1_N_ES147_0",
    "caliCar1_N_ES_onRamp1", "caliTruck1_N_ES_onRamp1",
    "caliCar1_ES_N_onRamp1", "caliTruck1_ES_N_onRamp1",
    "caliCar1_x15_E_onRamp", "caliTruck1_x15_E_onRamp",
    "caliCar1_x16_N_onRamp", "caliTruck1_x16_N_onRamp",
)
CONTROL = {
    "caliCar1_E_NS5_0": (96.0, 22.66227997112555),
    "caliTruck1_E_NS5_0": (24.0, 18.40746293519907),
    "caliCar1_S_NE11_0": (48.0, 22.284238587137622),
    "caliTruck1_S_NE11_0": (12.0, 18.105076085749193),
    "caliCar1_N_ES147_0": (16.0, 23.078738408573493),
    "caliTruck1_N_ES147_0": (4.0, 18.740629685157423),
    "caliCar1_N_ES_onRamp1": (8.0, 22.22),
    "caliTruck1_N_ES_onRamp1": (0.0, 22.22),
    "caliCar1_ES_N_onRamp1": (8.0, 22.22),
    "caliTruck1_ES_N_onRamp1": (0.0, 22.22),
    "caliCar1_x15_E_onRamp": (0.0, 22.22),
    "caliTruck1_x15_E_onRamp": (0.0, 22.22),
    "caliCar1_x16_N_onRamp": (0.0, 22.22),
    "caliTruck1_x16_N_onRamp": (0.0, 22.22),
}
FIELDS = [
    "event", "phase", "hour_index", "minute_index", "global_dataset_row",
    "global_time_seconds", "observed_time", "group", "calibrator_id",
    "call_status", "call_error", "xml_interval", "expected_begin",
    "expected_end", "expected_flow_per_hour", "expected_speed_mps",
    "expected_vehicle_type", "expected_route_id", "actual_begin",
    "actual_end", "actual_flow_per_hour", "actual_speed_mps",
    "actual_vehicle_type", "actual_route_id", "match_interval", "match_flow",
    "match_speed", "match_type", "match_route", "all_match",
    "traffic_values_json", "source_record_json", "getter_errors",
]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def same(a, b) -> bool:
    return isinstance(a, (int, float)) and math.isclose(
        float(a), float(b), rel_tol=1e-7, abs_tol=1e-7
    )


def input_paths():
    paths = [
        PROJECT / "DT_GM_workday_dynamic_flow.sumocfg",
        PROJECT / "network_config.json",
        PROJECT / "simulation_config.json",
        PROJECT / "traffic_group_config.json",
    ]
    paths.extend(p for p in (PROJECT / "in").rglob("*") if p.is_file())
    return sorted(paths)


def synthetic_data(config):
    # Same deterministic E6D-S fixture: standardized [car flow, car speed km/h,
    # truck flow, truck speed km/h] rows, with row-specific flow scaling.
    groups = config["traffic_groups"]
    q = {"q1": 40.0, "q2": 120.0, "q3": 40.0, "q4": 20.0, "q5": 40.0, "q6": 60.0}
    data = {}
    for i, detector in enumerate(sorted({d for ds in groups.values() for d in ds})):
        group = next(name for name, ds in groups.items() if detector in ds)
        base = q[group] / len(groups[group])
        data[detector] = [
            [base * (1 + row * .001) * .8, 80 + i * .25,
             base * (1 + row * .001) * .2, 65 + i * .2]
            for row in range(61)
        ]
    return data, q


def main():
    if CSV_PATH.exists() or REPORT_PATH.exists():
        raise FileExistsError("Diagnostic output already exists; refusing overwrite.")
    sys.path.insert(0, str(PROJECT))
    import traci
    from geneva_ramp_flow_provider import GenevaRampFlowProvider
    from shared_sumo_evaluation_engine import CalibratorInterval
    from sumo_calibrator_adapter import GenevaCalibratorAdapter
    from sumo_session_backend import SumoSessionFactory
    from traffic_group_calculator import TrafficGroupCalculator

    paths = input_paths()
    before = {p.relative_to(PROJECT).as_posix(): digest(p) for p in paths}
    temp_root = Path(tempfile.mkdtemp(prefix=f"dtgm_e6dt_{TOKEN}_")).resolve()
    scenario = temp_root / "scenario"
    rows, calls = [], []
    session = process = None
    terminations = []
    caught = None
    report = {
        "verdict": "INCOMPLETE", "temp_directory": str(temp_root),
        "sumo_version": "SUMO 1.27.1", "traci_module": str(Path(traci.__file__).resolve()),
        "traci_version_attribute": getattr(traci, "__version__", None),
        "source_sha256_before": before, "source_sha256_after": {},
        "source_hashes_unchanged": None, "loaded_calibrators": [],
        "xml_intervals": {}, "adapter_batches": [], "observations": {},
        "cleanup": {}, "temporary_directory_removed": False,
    }
    try:
        scenario.mkdir()
        shutil.copytree(PROJECT / "in", scenario / "in")
        for name in ("DT_GM_workday_dynamic_flow.sumocfg", "network_config.json",
                     "simulation_config.json", "traffic_group_config.json"):
            shutil.copy2(PROJECT / name, scenario / name)
        for rel, value in before.items():
            copy = scenario / Path(rel)
            if not copy.is_file() or digest(copy) != value:
                raise RuntimeError(f"Staged input differs from source: {rel}")

        network = json.loads((scenario / "network_config.json").read_text(encoding="utf-8-sig"))
        sim = json.loads((scenario / "simulation_config.json").read_text(encoding="utf-8-sig"))
        tg = json.loads((scenario / "traffic_group_config.json").read_text(encoding="utf-8-sig"))
        xml_ids = set()
        for definition in network["calibrator_groups"]:
            root = ET.parse(scenario / definition["file"]).getroot()
            for cid in (definition["car_calibrator"], definition["truck_calibrator"]):
                xml_ids.add(cid)
                nodes = [node for node in root.iter("calibrator") if node.get("id") == cid]
                if len(nodes) != 1:
                    raise RuntimeError(f"Expected one copied XML definition for {cid}")
                flows = nodes[0].findall("./flow")
                first_two = [(node.get("begin"), node.get("end")) for node in flows[:2]]
                if first_two != [("0", "60"), ("60", "120")]:
                    raise RuntimeError(f"Initial XML schedule differs for {cid}: {first_two}")
                report["xml_intervals"][cid] = {
                    "first": first_two[0], "second": first_two[1], "count": len(flows)
                }
        if xml_ids != set(IDS):
            raise RuntimeError(f"Static calibrator IDs differ: {sorted(xml_ids ^ set(IDS))}")

        data, group_totals = synthetic_data(tg)
        calculator = TrafficGroupCalculator(str(scenario / "traffic_group_config.json"))
        calculator.validate_detectors(data)
        ramp = GenevaRampFlowProvider(
            int(sim["num_simplex_runs"]), random_source=np.random.RandomState(42)
        )
        adapter = GenevaCalibratorAdapter(
            network_config=network, simulation_config=sim,
            traffic_group_calculator=calculator, ramp_flow_provider=ramp,
            project_root=scenario,
        )
        out = temp_root / "runtime_output"
        out.mkdir()
        factory = SumoSessionFactory(
            sumocfg_path=scenario / network["sumocfg"], sumo_executable=SUMO_EXE,
            seed=int(sim["random_seed"]), output_directory=out,
            strategy_id="E6D-T-calibrator-readback",
            run_id=f"e6dt_{TOKEN}_{uuid.uuid4().hex}",
            start_simulation=False, quit_on_end=True, connect_retries=8,
        )
        session = factory(0)
        session.start()
        process = session.process
        for method_name in ("terminate", "kill"):
            original = getattr(process, method_name)
            def traced(*args, _name=method_name, _original=original, **kwargs):
                terminations.append(_name)
                return _original(*args, **kwargs)
            setattr(process, method_name, traced)

        conn = session.connection
        if session.simulation_time_seconds() != 0.0:
            raise RuntimeError("Paused SUMO session did not start at 0.0 seconds.")
        loaded = tuple(conn.calibrator.getIDList())
        if len(loaded) != 14 or set(loaded) != set(IDS):
            raise RuntimeError(f"SUMO did not load all expected calibrators: {loaded}")
        report["loaded_calibrators"] = list(loaded)
        report["traci_connection_version"] = conn.getVersion()
        report["synthetic_group_totals_row0_vehicles_per_hour"] = group_totals
        report["synthetic_input_units"] = "flow vehicles/hour; record speeds km/h; calibrator speeds m/s"
        report["stages"] = {"preflight": "PASS", "time_zero_control": "NOT_RUN",
                            "time_60_update": "NOT_RUN", "time_60_readback": "NOT_RUN",
                            "time_60_25_readback": "NOT_RUN", "cleanup": "NOT_RUN"}

        active = {"phase": "", "hour": 0, "minute": 0, "row": 0, "global": 0}
        original_set = conn.calibrator.setFlow
        def traced_set(*args, **kwargs):
            cid = args[0]
            entry = {
                "event": "setFlow", "phase": active["phase"],
                "hour_index": active["hour"], "minute_index": active["minute"],
                "global_dataset_row": active["row"], "global_time_seconds": active["global_time"],
                "observed_time": session.simulation_time_seconds(), "calibrator_id": cid,
                "expected_begin": args[1], "expected_end": args[2],
                "expected_flow_per_hour": args[3], "expected_speed_mps": args[4],
                "expected_vehicle_type": args[5], "expected_route_id": args[6],
                "call_status": "returned", "call_error": None,
            }
            try:
                result = original_set(*args, **kwargs)
                calls.append(entry)
                return result
            except BaseException as exc:
                entry["call_status"] = "raised"
                entry["call_error"] = f"{type(exc).__name__}: {exc}"
                calls.append(entry)
                raise
        conn.calibrator.setFlow = traced_set

        def observe(phase, hour, minute, row, global_time, flows, control=False):
            now = session.simulation_time_seconds()
            expected = {f.calibrator_id: f for f in flows}
            actual_ids = tuple(session.connection.calibrator.getIDList())
            if set(actual_ids) != set(IDS) or len(actual_ids) != 14:
                raise RuntimeError(f"{phase}: a calibrator is missing or unexpected.")
            traffic_values = calculator.calculate(data, row)
            for cid in IDS:
                f = expected[cid]
                definition = next(d for d in adapter.definitions if cid in (d.car_id, d.truck_id))
                detector_ids = adapter.input_mapping.get(definition.traffic_group, ())
                source_record = {d: data[d][row] for d in detector_ids}
                values, errors = {}, {}
                getters = (
                    ("begin", session.connection.calibrator.getBegin),
                    ("end", session.connection.calibrator.getEnd),
                    ("flow", session.connection.calibrator.getVehsPerHour),
                    ("speed_mps", session.connection.calibrator.getSpeed),
                    ("vehicle_type", session.connection.calibrator.getTypeID),
                    ("route_id", session.connection.calibrator.getRouteID),
                )
                for field, getter in getters:
                    try:
                        values[field] = getter(cid)
                    except BaseException as exc:
                        values[field] = None
                        errors[field] = f"{type(exc).__name__}: {exc}"
                checks = {
                    "interval": same(values["begin"], f.begin_seconds) and same(values["end"], f.end_seconds),
                    "flow": same(values["flow"], f.flow_per_hour),
                    "speed": same(values["speed_mps"], f.speed_mps),
                    "type": values["vehicle_type"] == f.vehicle_type,
                    "route": values["route_id"] == f.route_id,
                }
                if control:
                    prior = CONTROL[cid]
                    checks["prior_control_flow"] = same(values["flow"], prior[0])
                    checks["prior_control_speed"] = same(values["speed_mps"], prior[1])
                rows.append({
                    "event": "readback", "phase": phase, "hour_index": hour,
                    "minute_index": minute, "global_dataset_row": row,
                    "global_time_seconds": global_time, "observed_time": now,
                    "group": definition.key, "calibrator_id": cid,
                    "xml_interval": "0-60" if minute == 0 else "60-120",
                    "expected_begin": f.begin_seconds, "expected_end": f.end_seconds,
                    "expected_flow_per_hour": f.flow_per_hour,
                    "expected_speed_mps": f.speed_mps,
                    "expected_vehicle_type": f.vehicle_type, "expected_route_id": f.route_id,
                    "actual_begin": values["begin"], "actual_end": values["end"],
                    "actual_flow_per_hour": values["flow"], "actual_speed_mps": values["speed_mps"],
                    "actual_vehicle_type": values["vehicle_type"], "actual_route_id": values["route_id"],
                    "match_interval": checks["interval"], "match_flow": checks["flow"],
                    "match_speed": checks["speed"], "match_type": checks["type"],
                    "match_route": checks["route"], "all_match": all(checks.values()),
                    "traffic_values_json": json.dumps(traffic_values, sort_keys=True),
                    "source_record_json": json.dumps(source_record, sort_keys=True),
                    "getter_errors": json.dumps(errors, sort_keys=True),
                })
            subset = [r for r in rows if r["phase"] == phase]
            report["observations"][phase] = {
                "time": now, "calibrator_count": len(subset),
                "all_match": all(r["all_match"] for r in subset),
                "mismatches": [
                    {k: r.get(k) for k in (
                        "calibrator_id", "actual_begin", "actual_end",
                        "actual_flow_per_hour", "actual_speed_mps",
                        "actual_vehicle_type", "actual_route_id",
                        "expected_begin", "expected_end", "expected_flow_per_hour",
                        "expected_speed_mps", "expected_vehicle_type", "expected_route_id",
                        "match_interval", "match_flow", "match_speed", "match_type",
                        "match_route", "getter_errors",
                    )}
                    for r in subset if not r["all_match"]
                ],
            }
            return report["observations"][phase]["all_match"]

        active.update(phase="hour0_row0_update", minute=0, row=0, global_time=0)
        flows0 = adapter.update(session, data, 0, 0, CalibratorInterval.for_minute(0))
        calls0 = [c for c in calls if c["phase"] == "hour0_row0_update"]
        report["adapter_batches"].append({
            "phase": active["phase"], "adapter_returned": True,
            "return_count": len(flows0), "individual_calls": len(calls0),
            "all_returned": len(calls0) == 14 and all(c["call_status"] == "returned" for c in calls0),
        })
        control_ok = observe("hour0_time0_control", 0, 0, 0, 0, flows0, control=True)
        report["stages"]["time_zero_control"] = "PASS" if control_ok else "FAIL"
        if not control_ok:
            raise RuntimeError("Time-zero control differs from prior E6D-S results.")

        for index in range(240):
            session.simulation_step()
            target = (index + 1) * .25
            actual = session.simulation_time_seconds()
            if not math.isclose(actual, target, rel_tol=0, abs_tol=1e-9):
                raise RuntimeError(f"Step {index + 1} time mismatch: {actual} != {target}")
        if session.simulation_time_seconds() != 60.0:
            raise RuntimeError("Did not reach exactly 60.0 seconds.")
        active.update(phase="hour0_row1_update", minute=1, row=1, global_time=60)
        flows1 = adapter.update(session, data, 1, 60, CalibratorInterval.for_minute(1))
        calls1 = [c for c in calls if c["phase"] == "hour0_row1_update"]
        report["adapter_batches"].append({
            "phase": active["phase"], "adapter_returned": True,
            "return_count": len(flows1), "individual_calls": len(calls1),
            "all_returned": len(calls1) == 14 and all(c["call_status"] == "returned" for c in calls1),
        })
        if len(calls1) != 14 or any(c["call_status"] != "returned" for c in calls1):
            raise RuntimeError("Not all second-interval setFlow calls returned.")
        report["stages"]["time_60_update"] = "PASS"
        immediate_ok = observe("hour0_time60_immediate", 0, 1, 1, 60, flows1)
        immediate_rows = [r for r in rows if r["phase"] == "hour0_time60_immediate"]
        report["stages"]["time_60_readback"] = (
            "PASS" if len(immediate_rows) == 14
            and all(json.loads(r["getter_errors"]) == {} for r in immediate_rows) else "FAIL"
        )

        session.simulation_step()
        if not math.isclose(session.simulation_time_seconds(), 60.25, rel_tol=0, abs_tol=1e-9):
            raise RuntimeError("SUMO did not reach exactly 60.25 seconds.")
        post_ok = observe("hour0_time60_25", 0, 1, 1, 60, flows1)
        report["stages"]["time_60_25_readback"] = "PASS" if post_ok else "FAIL"
        t60 = [r for r in rows if r["phase"] == "hour0_time60_immediate"]
        t6025 = [r for r in rows if r["phase"] == "hour0_time60_25"]
        report["interpretation"] = {
            "time_60_interval_state": (
                "old interval for all" if all(r["actual_begin"] == 0 and r["actual_end"] == 60 for r in t60)
                else "new interval for all" if all(r["actual_begin"] == 60 and r["actual_end"] == 120 for r in t60)
                else "mixed/other; see CSV"
            ),
            "time_60_25_interval_state": (
                "new interval for all" if all(r["actual_begin"] == 60 and r["actual_end"] == 120 for r in t6025)
                else "mixed/other; see CSV"
            ),
            "getter_timing_issue_supported": bool(
                all(r["actual_begin"] == 0 and r["actual_end"] == 60 for r in t60)
                and all(r["all_match"] for r in t6025)
            ),
            "post_boundary_value_mismatch": any(not r["all_match"] for r in t6025),
        }
        report["stages"]["preflight"] = "PASS"
    except BaseException as exc:
        caught = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
    finally:
        if session is not None:
            if process is None:
                process = session.process
            try:
                label = session.connection_label
                session.close()
                try:
                    traci.getConnection(label)
                    label_gone = False
                except Exception:
                    label_gone = True
                code = None if process is None else process.poll()
                report["cleanup"] = {
                    "close_succeeded": True, "label_unregistered": label_gone,
                    "process_exit_code": code, "process_alive": None if process is None else code is None,
                    "termination_methods": terminations,
                }
                report["stages"]["cleanup"] = "PASS" if label_gone and process is not None and code is not None else "FAIL"
            except BaseException as exc:
                report["cleanup"] = {
                    "close_succeeded": False, "error": f"{type(exc).__name__}: {exc}",
                    "termination_methods": terminations,
                    "process_exit_code": None if process is None else process.poll(),
                }
                report["stages"]["cleanup"] = "FAIL"
                if caught is None:
                    caught = {"type": type(exc).__name__, "message": f"cleanup: {exc}"}
        else:
            report["cleanup"] = {
                "close_succeeded": True, "label_unregistered": True,
                "process_exit_code": None, "process_alive": False,
                "termination_methods": [],
                "note": "No SUMO session or process was created.",
            }
            report["stages"]["cleanup"] = "PASS"

        after = {p.relative_to(PROJECT).as_posix(): digest(p) for p in paths}
        report["source_sha256_after"] = after
        report["source_hashes_unchanged"] = before == after
        report["source_hash_mismatches"] = [k for k in before if before.get(k) != after.get(k)]
        report["error"] = caught
        stages = report.get("stages", {})
        if caught is not None or not report["source_hashes_unchanged"] or any(v == "FAIL" for v in stages.values()):
            report["verdict"] = "FAIL"
        elif any(v == "NOT_RUN" for v in stages.values()) or stages.get("time_60_25_readback") != "PASS":
            report["verdict"] = "INCOMPLETE"
        else:
            report["verdict"] = "PASS"

        cleanup_ok = (
            report["stages"].get("cleanup") == "PASS"
            and report["cleanup"].get("process_alive") is False
            and report["source_hashes_unchanged"]
        )
        if cleanup_ok:
            shutil.rmtree(temp_root)
            report["temporary_directory_removed"] = True
        else:
            report["temporary_directory_removed"] = False

        with CSV_PATH.open("x", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(calls)
            writer.writerows(rows)
        REPORT_PATH.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    print(json.dumps({
        "verdict": report["verdict"], "csv": str(CSV_PATH), "report": str(REPORT_PATH),
        "stages": report.get("stages"), "interpretation": report.get("interpretation"),
        "cleanup": report.get("cleanup"), "source_hashes_unchanged": report["source_hashes_unchanged"],
        "temporary_directory_removed": report["temporary_directory_removed"], "error": report["error"],
    }, indent=2))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="authorize one isolated SUMO diagnostic")
    args = parser.parse_args()
    if not args.run:
        print("Dry-run only; pass --run to start one isolated SUMO session.")
        raise SystemExit(0)
    raise SystemExit(main())
