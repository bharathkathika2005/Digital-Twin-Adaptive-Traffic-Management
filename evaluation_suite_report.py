"""Validated Markdown report generation for completed eight-controller suites."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import uuid
from typing import Any, Mapping, Sequence

import evaluation_suite_aggregator as aggregator
from evaluation_event_sinks import RESULT_DIRECTORY_NAME
from evaluation_suite_manifest import (
    DQN_STRATEGY_IDS,
    EXPECTED_STRATEGY_IDS,
    FIXED_SPEEDS_KMH,
)
from shared_evaluation_assembler import OBSERVATION_SCHEDULES


REPORT_FILENAME = "final_report.md"
STRATEGY_NAMES = {
    "original": "Original DQN",
    "improved": "Improved DQN",
    "stability_aware": "Stability-Aware DQN",
    "adaptive_congestion": "Adaptive Congestion DQN",
    "fixed_vsl_60": "Fixed VSL 60",
    "fixed_vsl_80": "Fixed VSL 80",
    "fixed_vsl_100": "Fixed VSL 100",
    "fixed_vsl_120": "Fixed VSL 120",
}


class EvaluationSuiteReportError(ValueError):
    """Raised when report inputs fail suite, schema, or output-safety checks."""


def _fail(message: str) -> None:
    raise EvaluationSuiteReportError(message)


def _format_number(value: Any, digits: int = 3) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise EvaluationSuiteReportError(f"Expected numeric report value, found {value!r}.") from exc
    if not math.isfinite(number):
        _fail(f"Report metric is non-finite: {value!r}.")
    return f"{number:.{digits}f}"


def _metric_index(rows: Sequence[Mapping[str, Any]]) -> dict[tuple[str, str], Mapping[str, Any]]:
    result: dict[tuple[str, str], Mapping[str, Any]] = {}
    for row in rows:
        key = (str(row.get("strategy_id")), str(row.get("metric_name")))
        if key in result:
            _fail(f"Duplicate metric row: {key!r}.")
        result[key] = row
    return result


def _check_output_files(comparison_dir: Path, expected: Mapping[str, bytes]) -> None:
    if not comparison_dir.is_dir() or comparison_dir.resolve().parent != comparison_dir.parent.resolve():
        _fail(f"Comparison directory is missing or does not resolve inside the suite: {comparison_dir}")
    for filename, expected_bytes in expected.items():
        path = comparison_dir / filename
        if not path.is_file() or path.resolve().parent != comparison_dir.resolve():
            _fail(f"Required comparison artifact is missing or escapes its directory: {path}")
        try:
            actual = path.read_bytes()
        except OSError as exc:
            raise EvaluationSuiteReportError(f"Could not read comparison artifact {path}: {exc}") from exc
        if actual != expected_bytes:
            _fail(f"Comparison artifact is invalid or inconsistent with validated suite data: {path}")


def _top_by_speed(rows: Sequence[Mapping[str, Any]]) -> tuple[list[str], float]:
    if not rows:
        _fail("Cannot select a speed leader from an empty strategy set.")
    values = [(str(row["strategy_id"]), float(row["mean_vehicle_speed_kmh"])) for row in rows]
    best = max(value for _, value in values)
    leaders = [sid for sid, value in values if math.isclose(value, best, rel_tol=1e-12, abs_tol=1e-9)]
    return leaders, best


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        cells = [str(value).replace("|", "\\|").replace("\n", " ") for value in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _render_report(
    manifest: Mapping[str, Any],
    context: Mapping[str, Any],
    comparison: Sequence[Mapping[str, Any]],
    metrics: Sequence[Mapping[str, Any]],
    actions: Sequence[Mapping[str, Any]],
) -> str:
    metric_by_key = _metric_index(metrics)
    by_strategy = {str(row["strategy_id"]): row for row in comparison}
    if tuple(by_strategy) != EXPECTED_STRATEGY_IDS:
        _fail("Validated comparison rows do not contain the eight strategies in canonical order.")

    def metric(sid: str, name: str) -> Mapping[str, Any] | None:
        return metric_by_key.get((sid, name))

    def value(sid: str, name: str, digits: int = 3) -> str:
        row = metric(sid, name)
        return "Not available" if row is None else _format_number(row.get("metric_value"), digits)

    dataset_source_identity = manifest.get("dataset_source_identity")
    if not isinstance(dataset_source_identity, Mapping):
        _fail("Suite manifest does not include dataset source identity evidence.")
    payload = manifest["payload"]
    config = context["simulation_config"]
    network = manifest.get("network_config", {})
    demand = context["demand"]
    schedule = context["schedule"]
    sumo_version = manifest.get("sumo_version") or config.get("sumo_version")
    sumo_version_text = str(sumo_version) if sumo_version else "Not recorded in the validated suite metadata."
    sumocfg_path = manifest.get("sumocfg_path", network.get("sumocfg", "Not recorded"))
    network_name = network.get("network_name", "Geneva Scenario-II (network name not recorded)")
    network_file = network.get("network_file")
    provenance_by_path = {
        str(Path(item["path"]).resolve()): item.get("sha256")
        for item in manifest.get("simulation_input_provenance", [])
        if isinstance(item, Mapping) and item.get("path")
    }
    project_root = Path(str(manifest.get("project_root", ""))).resolve()
    network_file_path = "Not recorded"
    network_file_hash = "Not recorded"
    if isinstance(network_file, str) and network_file.strip():
        network_file_candidate = Path(network_file).expanduser()
        if not network_file_candidate.is_absolute():
            network_file_candidate = project_root / network_file_candidate
        network_file_path = str(network_file_candidate.resolve())
        network_file_hash = provenance_by_path.get(network_file_path, "Not recorded in SUMO input provenance")
    sumocfg_hash = provenance_by_path.get(str(Path(str(sumocfg_path)).resolve()), "Not recorded in SUMO input provenance")
    source_identity_json = json.dumps(dataset_source_identity, ensure_ascii=False, sort_keys=True, indent=2)

    dqn_ids = [sid for sid in EXPECTED_STRATEGY_IDS if sid in DQN_STRATEGY_IDS]
    all_ids = list(EXPECTED_STRATEGY_IDS)
    best_dqn, best_dqn_speed = _top_by_speed([by_strategy[sid] for sid in dqn_ids])
    best_overall, best_overall_speed = _top_by_speed([by_strategy[sid] for sid in all_ids])

    table_rows = []
    for sid in EXPECTED_STRATEGY_IDS:
        row = by_strategy[sid]
        table_rows.append((
            STRATEGY_NAMES[sid],
            value(sid, "mean_vehicle_speed_kmh"),
            value(sid, "mean_vehicle_count"),
            value(sid, "mean_occupancy_raw"),
            value(sid, "mean_halting_vehicles"),
            str(row["completed_simulation_steps"]),
        ))

    fixed_rows = [
        (
            STRATEGY_NAMES[sid],
            f"{FIXED_SPEEDS_KMH[sid]} km/h",
            value(sid, "mean_vehicle_speed_kmh"),
            value(sid, "mean_vehicle_count"),
        )
        for sid in EXPECTED_STRATEGY_IDS if sid in FIXED_SPEEDS_KMH
    ]

    action_lookup = {(str(row["strategy_id"]), int(row["vsl_action_kmh"])): row for row in actions}
    action_rows = []
    for sid in EXPECTED_STRATEGY_IDS:
        action_rows.append((
            STRATEGY_NAMES[sid],
            *(f"{int(action_lookup[(sid, speed)]['decision_count'])} ({_format_number(action_lookup[(sid, speed)]['decision_percentage'], 2)}%)" for speed in (60, 80, 100, 120)),
        ))

    observation_notes = []
    for sid in dqn_ids:
        obs_schedule = OBSERVATION_SCHEDULES[sid]
        lifecycle = getattr(obs_schedule.hourly_accumulator_lifecycle, "value", str(obs_schedule.hourly_accumulator_lifecycle))
        observation_notes.append(
            f"- **{STRATEGY_NAMES[sid]}:** first action uses the initial instantaneous observation; "
            f"later decisions use interval observations. Hourly accumulator lifecycle: `{lifecycle}`."
        )
    observation_notes.append(
        "- **Fixed VSL strategies:** no learned policy selects actions; shared completed-interval "
        "traffic observations are still recorded for comparison."
    )

    unavailable = [
        "A comparable scalar total/average traffic-flow metric is unavailable in the validated comparison schema; flow measurements are retained as event JSON without a common report unit/denominator.",
        "Safety outcomes such as conflicts, collisions, or crash risk are not present in the validated comparison metrics.",
        "Statistical significance is not assessed; this report contains one run per controller and no inferential analysis.",
        f"SUMO version: {sumo_version_text}",
    ]

    return "\n".join([
        "# Eight-Controller Evaluation Report",
        "",
        f"**Suite:** `{manifest['suite_id']}`  ",
        f"**Status:** `{manifest['suite_status']}` — all eight full-day runs validated  ",
        "**Interpretation:** descriptive comparison; speed leadership is not a claim of balanced overall performance.",
        "",
        "## Experiment overview",
        "",
        f"- Dataset ID: `{payload['dataset_id']}`.",
        f"- Prepared payload SHA-256: `{payload['sha256']}`.",
        f"- Dataset configuration SHA-256: `{payload['dataset_config_sha256']}`.",
        f"- Simulation configuration SHA-256: `{payload['simulation_config_sha256']}`.",
        f"- Dataset source identity evidence (from suite manifest):\n\n```json\n{source_identity_json}\n```",
        f"- Network: **{network_name}**; SUMO configuration `{sumocfg_path}`.",
        f"- Network file: `{network_file_path}` (SHA-256 `{network_file_hash}`); SUMO configuration SHA-256 `{sumocfg_hash}`.",
        f"- Demand selection: `{demand['mode']}` — `{demand['path']}` (SHA-256 `{demand['sha256']}`).",
        f"- SUMO seed: `{manifest['sumo_seed']}`; ramp-flow solver seed: `{manifest['ramp_flow_solver_seed']}`.",
        f"- Duration: {schedule['duration_seconds']} seconds ({schedule['hours']} hours); step length: {schedule['step_length_seconds']} seconds.",
        f"- VSL decision interval: {schedule['decision_interval_seconds']} seconds; control location: `{manifest.get('vsl_control_edge') or (config.get('vsl') or {}).get('control_edge', 'Not recorded')}`.",
        f"- SUMO version evidence: {sumo_version_text}",
        "",
        "## Eight-controller comparison",
        "",
        _markdown_table(
            ("Controller", "Mean speed (km/h)", "Mean vehicle count (vehicles)", "Mean occupancy (raw)", "Mean halting (vehicles)", "Completed steps"),
            table_rows,
        ),
        "",
        "## Traffic-performance results",
        "",
        "- **Mean speed:** arithmetic mean of 1,440 interval mean speeds; each interval speed is based on samples with vehicles, or zero when none are present.",
        "- **Mean vehicle count:** arithmetic mean of 1,440 completed interval-average counts.",
        "- **Mean occupancy:** arithmetic mean of raw interval occupancy; not converted by the source event schema.",
        "- **Mean halting:** arithmetic mean of interval-average halting counts. **Maximum halting:** maximum interval maximum.",
        "- **Coverage:** each controller completed 24 hourly sessions, 1,440 decisions, 1,440 observations, 345,600 simulation steps, and 86,400 seconds.",
        "",
        "## DQN comparison",
        "",
        f"By the explicit criterion **highest mean vehicle speed**, the DQN speed leader(s) are: **{', '.join(STRATEGY_NAMES[sid] for sid in best_dqn)}** at {best_dqn_speed:.3f} km/h.",
        "This criterion ranks speed only; it does not establish superior performance across all traffic or safety objectives. Family-specific rewards are not used for cross-family ranking.",
        "",
        "## Fixed-VSL comparison",
        "",
        _markdown_table(("Strategy", "Applied speed", "Mean speed (km/h)", "Mean vehicle count"), fixed_rows),
        "",
        "## VSL action distributions",
        "",
        _markdown_table(("Controller", "60 km/h", "80 km/h", "100 km/h", "120 km/h"), action_rows),
        "Each cell reports decision count and percentage of that controller's 1,440 decisions. Fixed-VSL strategies show one constant action by design.",
        "",
        "## Completeness and limitations",
        "",
        *observation_notes,
        "- Rewards are strategy/family-specific and are excluded from cross-family comparisons and ranking.",
        "- Missing or unavailable measures are not imputed:",
        *(f"  - {item}" for item in unavailable),
        "- No controller is described as safer without safety metrics; none are present here.",
        "- The report does not claim statistical significance.",
        "",
        "## Conclusion",
        "",
        f"- DQN speed leader under the stated criterion: **{', '.join(STRATEGY_NAMES[sid] for sid in best_dqn)}**.",
        f"- Overall speed leader across all eight strategies: **{', '.join(STRATEGY_NAMES[sid] for sid in best_overall)}** at {best_overall_speed:.3f} km/h.",
        "These are descriptive speed leaders only. They do not establish statistical significance, safety, or a universally best controller.",
        "",
    ])


def _publish_exclusive(path: Path, content: bytes) -> None:
    staging = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    try:
        with staging.open("xb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        # A hard-link publish is atomic and fails if the destination already exists.
        os.link(staging, path)
    except FileExistsError:
        raise
    except OSError as exc:
        raise EvaluationSuiteReportError(f"Could not publish report atomically: {exc}") from exc
    finally:
        if staging.exists():
            staging.unlink()


def generate_evaluation_suite_report(manifest_path: str | Path) -> Path:
    """Validate a completed suite and its aggregate CSVs, then publish Markdown.

    The report is written only as ``final_report.md`` in the suite's existing
    ``comparison_results_v1`` directory. Existing reports are never replaced.
    """
    try:
        manifest, suite_root, context = aggregator._validate_manifest(
            Path(manifest_path).expanduser()
        )
        comparison, metrics, actions = aggregator._strategy_outputs(manifest, context)
        comparison_dir = suite_root / aggregator.COMPARISON_DIRECTORY_NAME
        if not comparison_dir.is_dir() or comparison_dir.resolve().parent != suite_root:
            _fail("The dedicated suite comparison directory is missing or unsafe.")
        expected_files = {
            "comparison.csv": aggregator._csv_bytes(tuple(comparison[0]), comparison),
            "metrics.csv": aggregator._csv_bytes(
                ("suite_id", "strategy_id", "metric_name", "metric_value", "unit", "denominator", "aggregation_method", "cross_family_comparable"),
                metrics,
            ),
            "action_distribution.csv": aggregator._csv_bytes(
                ("suite_id", "strategy_id", "vsl_action_kmh", "decision_count", "decision_percentage", "total_decisions"),
                actions,
            ),
        }
        _check_output_files(comparison_dir, expected_files)
        target = comparison_dir / REPORT_FILENAME
        if os.path.lexists(target):
            raise FileExistsError(f"Final report already exists: {target}")
        report = _render_report(manifest, context, comparison, metrics, actions)
        _publish_exclusive(target, report.encode("utf-8"))
        return target
    except aggregator.EvaluationSuiteAggregationError as exc:
        raise EvaluationSuiteReportError(f"Suite validation failed: {exc}") from exc


__all__ = [
    "EvaluationSuiteReportError",
    "REPORT_FILENAME",
    "generate_evaluation_suite_report",
]
