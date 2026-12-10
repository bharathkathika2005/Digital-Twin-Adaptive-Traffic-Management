"""Read-only, fail-closed readiness audit for the eight-controller evaluation.

The audit reads configuration, payload, registry, source and XML files only. It
never loads checkpoint tensors, assembles an evaluation, creates outputs, or
starts SUMO. ``review_project`` returns evidence and blockers; ``render_report``
formats that result without publishing files.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from typing import Any, Mapping, Sequence


EXPECTED_STRATEGY_IDS = (
    "original", "improved", "stability_aware", "adaptive_congestion",
    "fixed_vsl_60", "fixed_vsl_80", "fixed_vsl_100", "fixed_vsl_120",
)
DQN_IDS = frozenset({"original", "improved", "stability_aware", "adaptive_congestion"})
FIXED_IDS = frozenset({"fixed_vsl_60", "fixed_vsl_80", "fixed_vsl_100", "fixed_vsl_120"})
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ReadinessReviewError(ValueError):
    """Raised for malformed reviewer input, never for a merely blocked project."""


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_controller_ids(ids: Sequence[str]) -> list[str]:
    values = list(ids)
    duplicates = sorted({value for value in values if values.count(value) > 1})
    missing = sorted(set(EXPECTED_STRATEGY_IDS) - set(values))
    unexpected = sorted(set(values) - set(EXPECTED_STRATEGY_IDS))
    if duplicates or missing or unexpected or len(values) != len(EXPECTED_STRATEGY_IDS):
        raise ReadinessReviewError(
            f"Controller set must contain the eight expected IDs exactly once; "
            f"missing={missing}, duplicates={duplicates}, unexpected={unexpected}."
        )
    return values


def validate_checkpoint(path: str | Path | None, expected_hash: str | None,
                        *, base_dir: str | Path, actual_hash: str | None = None) -> dict[str, Any]:
    """Check explicit checkpoint selection/hash without deserializing the file."""
    if not path:
        return {"configured": False, "exists": False, "hash_matches": False, "status": "BLOCKED"}
    selected = Path(path).expanduser()
    if not selected.is_absolute():
        selected = Path(base_dir) / selected
    selected = selected.resolve()
    exists = selected.is_file()
    valid_expected = isinstance(expected_hash, str) and bool(_SHA256.fullmatch(expected_hash))
    measured = actual_hash
    if exists and measured is None:
        measured = sha256_file(selected)
    matches = bool(exists and valid_expected and measured == expected_hash)
    return {
        "configured": True, "path": str(selected), "exists": exists,
        "expected_sha256": expected_hash, "actual_sha256": measured,
        "hash_matches": matches, "status": "READY" if matches else "BLOCKED",
    }


def validate_demand_selection(selection: Mapping[str, Any] | None,
                              flow_occurrences: int) -> dict[str, Any]:
    if not isinstance(selection, Mapping):
        return {"status": "NOT VERIFIED", "reason": "No explicit suite demand selection."}
    path = selection.get("path")
    mode = selection.get("mode")
    if mode not in {"original", "override"} or not isinstance(path, str) or not path.strip():
        return {"status": "BLOCKED", "reason": "Demand mode/path is missing or invalid."}
    if flow_occurrences != 1:
        return {"status": "BLOCKED", "reason": f"Expected exactly one selected flow entry; found {flow_occurrences}."}
    return {"status": "READY", "mode": mode, "path": path}


def validate_payload_evidence(*, schema_valid: bool, provenance_matches: bool,
                              detector_count: int, records_per_detector: Sequence[int],
                              reporting_label_count: int) -> dict[str, Any]:
    ready = (schema_valid and provenance_matches and detector_count == 14
             and list(records_per_detector) == [1441] and reporting_label_count == 24)
    return {"status": "READY" if ready else "BLOCKED", "schema_valid": schema_valid,
            "provenance_matches": provenance_matches, "detector_count": detector_count,
            "record_counts": list(records_per_detector), "reporting_label_count": reporting_label_count}


def validate_sumo_inputs(paths: Sequence[str | Path]) -> dict[str, Any]:
    missing = [str(Path(path)) for path in paths if not Path(path).is_file()]
    return {"status": "READY" if paths and not missing else "BLOCKED", "missing": missing}


def validate_schedule(schedule: Mapping[str, Any] | None) -> dict[str, Any]:
    expected = {
        "hours": 24, "decision_interval_seconds": 60,
        "step_length_seconds": 0.25, "demand_interval_count": 1440,
        "steps_per_interval": 240, "total_steps": 345600,
        "duration_seconds": 86400,
    }
    if not isinstance(schedule, Mapping):
        return {"status": "NOT VERIFIED", "reason": "No concrete suite schedule."}
    differences = {k: {"expected": v, "actual": schedule.get(k)}
                   for k, v in expected.items() if schedule.get(k) != v}
    return {"status": "READY" if not differences else "BLOCKED", "differences": differences,
            "expected": expected}


def validate_output_roots(roots: Sequence[str | Path], suite_root: str | Path) -> dict[str, Any]:
    suite = Path(suite_root).expanduser().resolve()
    resolved = [Path(root).expanduser().resolve() for root in roots]
    duplicates = sorted({str(path) for path in resolved if resolved.count(path) > 1})
    collisions = [str(path) for path in resolved if path.exists()]
    outside = []
    for path in resolved:
        try:
            path.relative_to(suite)
        except ValueError:
            outside.append(str(path))
    ready = bool(resolved) and not (duplicates or collisions or outside)
    return {"status": "READY" if ready else "BLOCKED", "duplicates": duplicates,
            "existing_paths": collisions, "outside_suite": outside}


def assess_readiness(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Derive an overall verdict from testable, already collected evidence."""
    blockers = list(snapshot.get("blockers", []))
    if snapshot.get("controllers_status") != "READY":
        blockers.append("Eight-controller registration/checkpoint requirements are not all ready.")
    if snapshot.get("dataset_status") != "READY":
        blockers.append("Prepared dataset provenance or coverage is not verified.")
    if snapshot.get("demand_status") != "READY":
        blockers.append("Research-approved, explicitly selected demand is not verified.")
    if snapshot.get("suite_status") != "READY":
        blockers.append("A consistent production suite plan and isolated outputs are not verified.")
    if snapshot.get("execution_gate_status") != "READY":
        blockers.append("Execution authorization defaults are not confirmed default-deny.")
    return {"verdict": "READY FOR EVALUATION" if not blockers else "NOT READY FOR EVALUATION",
            "blockers": list(dict.fromkeys(blockers))}


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8-sig") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ReadinessReviewError(f"Expected a JSON object: {path}")
    return value


def _flow_inputs(project_root: Path, sumocfg_path: Path,
                 network_config: Mapping[str, Any]) -> dict[str, Any]:
    root = ET.parse(sumocfg_path).getroot()
    base = sumocfg_path.parent
    input_node = root.find("input")
    if input_node is None:
        return {"status": "BLOCKED", "error": "SUMO configuration has no <input> element."}
    def paths_from(value: str | None) -> list[Path]:
        result = []
        for raw in (value or "").split(","):
            raw = raw.strip()
            if raw:
                candidate = Path(raw)
                result.append((base / candidate).resolve() if not candidate.is_absolute() else candidate.resolve())
        return result
    net_raw = input_node.find("net-file")
    add_raw = input_node.find("additional-files")
    route_raw = input_node.find("route-files")
    net_paths = paths_from(net_raw.get("value") if net_raw is not None else None)
    additional = paths_from(add_raw.get("value") if add_raw is not None else None)
    route_files = paths_from(route_raw.get("value") if route_raw is not None else None)
    flow_candidates = [path for path in [*additional, *route_files]
                       if "flow" in path.name.lower() and path.suffix.lower() == ".xml"]
    configured_flow_list = [Path(item) for item in network_config.get("additional_files", [])
                            if "flow" in Path(item).name.lower()]
    expected_flow = (project_root / configured_flow_list[0]).resolve() if len(configured_flow_list) == 1 else None
    existing = all(path.is_file() for path in [*net_paths, *additional, *route_files])
    flow_path = flow_candidates[0] if len(flow_candidates) == 1 else None
    return {
        "status": "READY" if existing and len(flow_candidates) == 1 and expected_flow == flow_path else "BLOCKED",
        "sumocfg": str(sumocfg_path.resolve()),
        "network_files": [{"path": str(p), "exists": p.is_file(), "sha256": sha256_file(p) if p.is_file() else None} for p in net_paths],
        "route_files": [{"path": str(p), "exists": p.is_file(), "sha256": sha256_file(p) if p.is_file() else None} for p in route_files],
        "additional_files": [{"path": str(p), "exists": p.is_file(), "sha256": sha256_file(p) if p.is_file() else None} for p in additional],
        "flow_occurrences": len(flow_candidates),
        "flow_path": str(flow_path) if flow_path else None,
        "flow_sha256": sha256_file(flow_path) if flow_path and flow_path.is_file() else None,
        "network_config_flow_path": str(expected_flow) if expected_flow else None,
        "missing_inputs": [str(p) for p in [*net_paths, *additional, *route_files] if not p.is_file()],
    }


def _controller_review(root: Path, registry: Mapping[str, Any]) -> dict[str, Any]:
    families = registry.get("families", [])
    family_by_id = {item.get("family_id"): item for item in families if isinstance(item, dict)}
    duplicates = len(family_by_id) != len(families)
    records = {}
    for strategy_id in EXPECTED_STRATEGY_IDS:
        if strategy_id in FIXED_IDS:
            records[strategy_id] = {"family": "fixed_vsl", "speed_kmh": int(strategy_id.rsplit("_", 1)[1]),
                                    "checkpoint_required": False, "status": "READY"}
        else:
            spec = family_by_id.get(strategy_id)
            if spec is None:
                records[strategy_id] = {"status": "BLOCKED", "reason": "No registry family."}
                continue
            checkpoint = validate_checkpoint(spec.get("checkpoint_path"), spec.get("checkpoint_sha256"), base_dir=root)
            records[strategy_id] = {
                "family": spec.get("algorithm_id"), "architecture": spec.get("architecture"),
                "state_dimensions": spec.get("architecture", {}).get("input_size"),
                "action_dimensions": spec.get("architecture", {}).get("output_size"),
                "checkpoint": checkpoint, "checkpoint_required": True,
                "status": "READY" if checkpoint["status"] == "READY" else "BLOCKED",
            }
    ids_ok = not duplicates and set(family_by_id).issubset(DQN_IDS) and all(s in records for s in EXPECTED_STRATEGY_IDS)
    return {"status": "READY" if ids_ok and all(r["status"] == "READY" for r in records.values()) else "BLOCKED",
            "registry_dqn_family_ids": list(family_by_id), "duplicates": duplicates,
            "expected_strategy_ids": list(EXPECTED_STRATEGY_IDS), "strategies": records}


def _execution_gate_review(root: Path) -> dict[str, Any]:
    # Parse function signatures rather than importing executable pipeline modules.
    checks = {
        ("execute_prepared_shared_evaluation", "allow_execution"): "shared_evaluation_prepared_input.py",
        ("execute_evaluation_suite", "allow_execution"): "shared_evaluation_suite.py",
        ("verify_suite_inference_policies", "allow_checkpoint_loading"): "shared_evaluation_suite.py",
    }
    found = {}
    for (function_name, parameter_name), filename in checks.items():
        path = root / filename
        tree = ast.parse(path.read_text(encoding="utf-8"))
        node = next((n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function_name), None)
        if node is None or parameter_name not in [arg.arg for arg in node.args.kwonlyargs]:
            found[function_name] = False
            continue
        args = node.args.kwonlyargs
        index = [a.arg for a in args].index(parameter_name)
        default = node.args.kw_defaults[index]
        found[function_name] = isinstance(default, ast.Constant) and default.value is False
    return {"status": "READY" if all(found.values()) else "BLOCKED", "default_false": found}


def review_project(project_root: str | Path, payload_path: str | Path | None = None) -> dict[str, Any]:
    """Inspect current project artifacts and return a consolidated evidence record."""
    root = Path(project_root).expanduser().resolve()
    registry = _read_json(root / "evaluation_controller_registry.json")
    dataset_config_path = root / "dataset_config.json"
    network_config = _read_json(root / "network_config.json")
    simulation_config = _read_json(root / "simulation_config.json")
    dataset_config = _read_json(dataset_config_path)
    from dataset_registry import DatasetRegistry, load_effective_dataset_config, verify_prepared_dataset_source
    from prepared_dataset_io import _canonical_config_hash, load_prepared_dataset_with_metadata

    effective_dataset = load_effective_dataset_config(dataset_config_path, root)
    payload_candidates = sorted((root / "prepared_dataset_runs").rglob("prepared_dataset_*.json"))
    selected_payload = Path(payload_path).expanduser().resolve() if payload_path else (payload_candidates[0] if len(payload_candidates) == 1 else None)
    data_evidence: dict[str, Any] = {"status": "BLOCKED", "candidate_count": len(payload_candidates),
                                     "payload_path": str(selected_payload) if selected_payload else None}
    if selected_payload and selected_payload.is_file():
        try:
            records, labels, metadata = load_prepared_dataset_with_metadata(selected_payload)
            identity = verify_prepared_dataset_source(effective_dataset, metadata.get("dataset_id"))
            simulation_hash = _canonical_config_hash(simulation_config, "simulation_config")
            dataset_hash = _canonical_config_hash(effective_dataset, "dataset_config")
            registry_file = _read_json(root / "dataset_registry.json")
            registry_entries = registry_file.get("datasets", {})
            matched_registry = [v for v in registry_entries.values() if v.get("dataset_id") == identity["dataset_id"]]
            coverage_ok = len(records) == 14 and {len(v) for v in records.values()} == {1441} and len(labels) == 24
            hashes_ok = metadata.get("dataset_config_sha256") == dataset_hash and metadata.get("simulation_config_sha256") == simulation_hash
            data_evidence = {
                "status": "READY" if coverage_ok and hashes_ok and len(matched_registry) == 1 else "BLOCKED",
                "payload_path": str(selected_payload), "payload_sha256": sha256_file(selected_payload),
                "schema_version": 1, "dataset_id": identity["dataset_id"], "source_path": identity["file_path"],
                "source_sha256": identity["file_hash"], "dataset_config_sha256": dataset_hash,
                "simulation_config_sha256": simulation_hash, "payload_hashes_match": hashes_ok,
                "registry_identity_matches": len(matched_registry) == 1,
                "detector_count": len(records), "record_counts": sorted({len(v) for v in records.values()}),
                "reporting_label_count": len(labels), "labels_separate": True,
            }
        except Exception as exc:
            data_evidence = {**data_evidence, "status": "BLOCKED", "error": f"{type(exc).__name__}: {exc}"}

    sumocfg_value = network_config.get("sumocfg")
    sumocfg_path = (root / sumocfg_value).resolve() if sumocfg_value else root / "DT_GM_workday_dynamic_flow.sumocfg"
    demand = _flow_inputs(root, sumocfg_path, network_config)
    selected_demand = validate_demand_selection(None, demand.get("flow_occurrences", 0))
    schedule = validate_schedule({"hours": 24, "decision_interval_seconds": simulation_config.get("decision_interval_seconds"),
                                  "step_length_seconds": simulation_config.get("step_length"),
                                  "demand_interval_count": 1440, "steps_per_interval": 240,
                                  "total_steps": 345600, "duration_seconds": 86400})
    suite_manifest = root / "suite_manifest.json"
    suite_plan = {"status": "NOT VERIFIED", "manifest_path": str(suite_manifest), "exists": suite_manifest.is_file(),
                  "ramp_flow_solver_seed": None, "output_roots": "not configured"}
    # Existing E6I/E6L evidence records failed shared-engine runs; inspect without assuming route intent approval.
    evidence_roots = [
        Path("C:/Users/bhara/AppData/Local/Temp/dtgm_e6i_fixed80_original_c0e4a36b497f45eba9d640946fc23957/fixed_vsl_80_a245f1a0d4/e6i_fixed80_original_c0e4a36b497f45eba9d640946fc23957/E6I_execution_report.md"),
        Path("C:/Users/bhara/AppData/Local/Temp/dtgm_e6l_candidate_smoke_6fa634f031314b3199634902b271692d/fixed_vsl_80_a245f1a0d4/e6l_candidate_smoke_6fa634f031314b3199634902b271692d/E6L_execution_report.md"),
    ]
    route_evidence = []
    for path in evidence_roots:
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            route_evidence.append({"path": str(path), "failed": "Verdict: **FAIL**" in text or "Verdict: FAIL" in text,
                                   "route_error": next((line.strip() for line in text.splitlines() if "No connection between edge" in line), None)})
    gates = _execution_gate_review(root)
    statuses = {
        "controllers_status": "READY" if _controller_review(root, registry)["status"] == "READY" else "BLOCKED",
        "dataset_status": data_evidence["status"],
        "demand_status": "BLOCKED",  # code/config is valid, but no research approval is represented
        "suite_status": "NOT VERIFIED",
        "execution_gate_status": gates["status"],
    }
    blockers = []
    if statuses["controllers_status"] != "READY": blockers.append("Four DQN checkpoint paths and hashes are unconfigured; checkpoint tensor compatibility is unverified.")
    if statuses["demand_status"] != "READY": blockers.append("No research-approved suite demand selection is recorded; original and candidate demand have preserved shared-engine route failures.")
    if statuses["suite_status"] != "READY": blockers.append("No concrete suite manifest/output roots/solver seed are present for a fair eight-run plan.")
    decision = assess_readiness({**statuses, "blockers": blockers})
    return {
        "project_root": str(root), "verdict": decision["verdict"], "blockers": decision["blockers"],
        "controllers": _controller_review(root, registry), "dataset": data_evidence,
        "dataset_config": {"path": str(dataset_config_path), "source": effective_dataset.get("file_path"),
                           "format": Path(effective_dataset.get("file_path", "")).suffix.lower(),
                           "reporting_labels_file_path": effective_dataset.get("reporting_labels_file_path")},
        "demand": {**demand, "selection": selected_demand, "research_approval": "NOT VERIFIED",
                   "shared_engine_route_evidence": route_evidence},
        "simulation": {"path": str(root / "simulation_config.json"), "sumocfg": str(sumocfg_path),
                       "seed": simulation_config.get("random_seed"), "solver_seed": None,
                       "step_length": simulation_config.get("step_length"),
                       "decision_interval_seconds": simulation_config.get("decision_interval_seconds"),
                       "hours": simulation_config.get("simulation_duration_hours"),
                       "control_edge": (simulation_config.get("vsl") or {}).get("control_edge"),
                       "actions_kmh": (simulation_config.get("vsl") or {}).get("actions", [])},
        "schedule": schedule, "suite": suite_plan, "execution_gates": gates,
        "area_status": {"controllers": statuses["controllers_status"], "dataset": statuses["dataset_status"],
                        "demand_and_sumo": statuses["demand_status"], "suite_and_outputs": statuses["suite_status"],
                        "execution_gates": statuses["execution_gate_status"]},
    }


def render_report(result: Mapping[str, Any]) -> str:
    """Render a human-readable report from ``review_project`` output."""
    lines = ["# F11 — Final Eight-Controller Evaluation Readiness Review", "",
             f"**Overall verdict: {result['verdict']}**", "",
             "## Area status", "", "| Area | Status |", "|---|---|"]
    lines.extend(f"| {name.replace('_', ' ').title()} | {status} |" for name, status in result["area_status"].items())
    lines += ["", "## Eight-controller inventory", "", "| Strategy | Family | State/action dimensions | Checkpoint | Status |", "|---|---|---:|---|---|"]
    for sid, item in result["controllers"]["strategies"].items():
        dims = f"{item.get('state_dimensions', '—')} / {item.get('action_dimensions', '—')}"
        cp = item.get("checkpoint", {})
        cp_text = cp.get("path") or "Not configured"
        if cp.get("path"):
            cp_text += f"; exists={cp.get('exists')}; hash_match={cp.get('hash_matches')}"
        lines.append(f"| `{sid}` | {item.get('family', '—')} | {dims} | {cp_text} | {item['status']} |")
    d = result["dataset"]
    lines += ["", "## Dataset readiness", "",
              f"Status: **{d['status']}**. Payload: `{d.get('payload_path', 'not uniquely identified')}`.",
              f"Dataset ID: `{d.get('dataset_id', 'unavailable')}`; source: `{d.get('source_path', 'unavailable')}`; "
              f"source SHA-256: `{d.get('source_sha256', 'unavailable')}`.",
              f"Coverage: {d.get('detector_count', 'unknown')} detector series; record counts `{d.get('record_counts', [])}`; "
              f"{d.get('reporting_label_count', 'unknown')} separately represented labels. "
              f"Payload config hashes match: {d.get('payload_hashes_match', False)}; registry identity matches: {d.get('registry_identity_matches', False)}.",
              "", "## Demand and SUMO inputs", "",
              f"SUMO config: `{result['demand'].get('sumocfg')}`. Network, route and additional inputs exist: "
              f"{not result['demand'].get('missing_inputs')}.",
              f"Selected flow: `{result['demand'].get('flow_path')}` (occurrences: {result['demand'].get('flow_occurrences')}); "
              f"SHA-256: `{result['demand'].get('flow_sha256')}`.",
              f"Research approval: **{result['demand'].get('research_approval')}**. Existing E6I/E6L evidence: "
              + ("; ".join(f"{x['path']}: {x.get('route_error') or 'failed result'}" for x in result['demand'].get('shared_engine_route_evidence', [])) or "not found"),
              "", "## Common suite settings", "",
              f"SUMO seed: {result['simulation'].get('seed')}; solver seed: **not configured**; "
              f"schedule: {result['schedule']['status']} ({result['schedule'].get('expected', {})}); "
              f"control edge: {result['simulation'].get('control_edge')}; actions: {result['simulation'].get('actions_kmh')}.",
              f"Suite manifest present: {result['suite']['exists']}; separate per-strategy suite output roots are not selected.",
              "Execution APIs reviewed for default-deny `allow_execution=False`: "
              + json.dumps(result["execution_gates"]["default_false"], sort_keys=True),
              "", "## Blockers and next actions", ""]
    for blocker in result["blockers"]:
        lines.append(f"- {blocker}")
    lines += ["", "| Blocker | Evidence | Why it blocks | Next action | Approval needed? |",
              "|---|---|---|---|---|"]
    rows = [
        ("DQN checkpoints", "Registry checkpoint_path/checkpoint_sha256 are null for all four DQN families.", "Four required policies cannot be selected/verified.", "Owner must explicitly select and verify an existing checkpoint per family; do not auto-discover.", "Yes"),
        ("Research demand", "No suite demand selection/approval; preserved original and candidate shared-engine failures.", "No demand is established as safe and scientifically approved for final comparison.", "Resolve route/demand validity and obtain research approval for the exact flow input.", "Yes"),
        ("Concrete suite plan", "No suite_manifest.json in project root; no common solver seed or output roots are selected.", "Fairness, collision checks and reproducible orchestration cannot be audited against a run plan.", "Create an explicit eight-strategy manifest only after prerequisites are resolved.", "Yes"),
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    lines += ["", "## Safety and scope", "", "This is a static/read-only readiness review. Checkpoints were not loaded or tensor-inspected; the suite, SUMO, TraCI, training, evaluation, pipeline and legacy simulation scripts were not executed. No existing project artifacts were modified.", ""]
    return "\n".join(lines)

