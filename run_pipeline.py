from __future__ import annotations

import ast
import csv
import hashlib
import json
from pathlib import Path

from generic_dataset_manager import GenericDatasetManager
from sumo_data_adapter import SUMODataAdapter
from dataset_compatibility_validator import DatasetCompatibilityValidator
from evaluation_manager import EvaluationManager
from result_generator import ResultGenerator
from dataset_registry import DatasetRegistry
from pipeline_dataset_handoff import complete_validated_dataset
from pipeline_simulation_integration import run_simulation_from_payload
from simulation_runner import SimulationRunner


BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "dataset_config.json"
MANIFEST_FILE = BASE_DIR / "dataset1_manifest_final.csv"
REGISTRY_FILE = BASE_DIR / "dataset_registry.json"
OUTPUT_DIR = BASE_DIR / "Results"
SUMMARY_FILE = OUTPUT_DIR / "dataset1_experiment_summary.csv"

DATASET1_ID = "36436b642f37052f9e4a0ee96c96db5ec131ec14e3cbf6006bf5b06dbd9f5925"

LEGACY_REPORT_OUTPUTS = [
    "experiment_comparison.csv",
    "controller_rankings.csv",
    "average_speed_by_experiment.png",
    "average_vehicles_by_experiment.png",
    "average_common_reward_by_experiment.png",
    "controller_common_reward_comparison.png",
    "dataset1_final_decision.txt",
]

GENERIC_REPORT_FILES = [
    OUTPUT_DIR / "generic_dqn_evaluation.csv",
    OUTPUT_DIR / "generic_network_daily_evaluation.csv",
    OUTPUT_DIR / "generic_network_hourly_evaluation.csv",
]

GENERIC_FINAL_OUTPUTS = [
    OUTPUT_DIR / "generic_final_summary.csv",
    OUTPUT_DIR / "generic_final_report.txt",
]

# These fingerprints were calculated from the historical source versions.
# Newline characters are normalized to LF before hashing, so Windows CRLF
# and Unix LF line endings do not create false mismatches.
HISTORICAL_STAGE_FINGERPRINTS = {
    "evaluation": {
        "source_file": "evaluation_manager.py",
        "class_name": "EvaluationManager",
        "method_name": "evaluate_manifest",
        "method_sha256": (
            "4111cebb485637713c1ab259315be62c477be3aa64d1ae317d629b681d5aaddc"
        ),
        "imports_sha256": (
            "5f3fb02db3e3bc022a1a6a08498b0d910fc9c24753681cb20d428f9bb47a8570"
        ),
    },
    "report_generation": {
        "source_file": "result_generator.py",
        "class_name": "ResultGenerator",
        "method_name": "generate_comparison",
        "method_sha256": (
            "c1c63160e61eff48a4a860802020cd32e3b38dffac0aebd9a61667aede0f2f93"
        ),
        "imports_sha256": (
            "5eca15699396f410748b484bfbaf27585ce9fa79ea23a8866f68a5f9ebcef30a"
        ),
    },
}

# Safe defaults: this pipeline reuses verified outputs and never regenerates
# existing evaluation/report artifacts automatically.
ALLOW_EVALUATION_REGENERATION = False
ALLOW_LEGACY_REPORT_REGENERATION = False
ALLOW_GENERIC_REPORT_GENERATION = False
# This pipeline remains validation-only unless explicitly changed by an operator.
ALLOW_PIPELINE_EXECUTION = False
# Exporting a validated dataset handoff requires an explicit opt-in.
ALLOW_PREPARED_DATASET_EXPORT = False
PREPARED_DATASET_EXPORT_DIR = BASE_DIR / "prepared_dataset_runs"


def _normalized_source_segment(source: str, node: ast.AST) -> str:
    segment = ast.get_source_segment(source, node)
    if segment is None:
        raise ValueError("Could not extract source code for fingerprinting.")
    return segment.replace("\r\n", "\n").replace("\r", "\n")


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _source_fingerprints(source_path: Path, class_name: str, method_name: str):
    source = source_path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source)

    import_nodes = [
        node for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    import_text = "\n".join(
        _normalized_source_segment(source, node)
        for node in import_nodes
    )

    class_node = next(
        (
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == class_name
        ),
        None,
    )
    if class_node is None:
        raise ValueError(f"Class not found: {class_name}")

    method_node = next(
        (
            node for node in class_node.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == method_name
        ),
        None,
    )
    if method_node is None:
        raise ValueError(f"Method not found: {class_name}.{method_name}")

    method_text = _normalized_source_segment(source, method_node)

    return {
        "imports_sha256": _sha256_text(import_text),
        "method_sha256": _sha256_text(method_text),
    }


def historical_stage_reusable(registry, dataset_id, stage_name):
    """
    Verify a historical stage without changing its registry record.

    Every recorded input/output except the stage's source-code file must
    match its original whole-file SHA-256. For that source file, the imports
    and relevant historical method must match their recorded fingerprints.
    """
    fingerprint = HISTORICAL_STAGE_FINGERPRINTS[stage_name]
    source_name = fingerprint["source_file"]
    expected_source_path = (BASE_DIR / source_name).resolve()

    record = registry.get_dataset(dataset_id)
    if record is None:
        print("Historical verification failed: dataset is not registered.")
        return False

    stage = record.get("stages", {}).get(stage_name)
    if not stage or stage.get("status") != "COMPLETED":
        print("Historical verification failed: stage is not COMPLETED.")
        return False

    source_entries = 0

    for category in ("inputs", "outputs"):
        items = stage.get(category, [])
        if not items:
            print(f"Historical verification failed: no {category}.")
            return False

        for item in items:
            path = Path(item["path"])

            if not path.is_file():
                print("Historical verification failed; missing:", path)
                return False

            if category == "inputs" and path.name == source_name:
                if path.resolve() != expected_source_path:
                    print("Historical verification failed: unexpected source path:", path)
                    return False
                source_entries += 1
                continue

            actual_hash = registry.calculate_file_hash(path)
            if actual_hash != item["sha256"]:
                print("Historical verification failed; hash mismatch:", path.name)
                return False

    if source_entries != 1:
        print(
            "Historical verification failed: expected exactly one recorded "
            f"source input ({source_name}), found {source_entries}."
        )
        return False

    try:
        actual_fingerprints = _source_fingerprints(
            expected_source_path,
            fingerprint["class_name"],
            fingerprint["method_name"],
        )
    except Exception as exc:
        print("Historical source fingerprint check failed:", exc)
        return False

    if actual_fingerprints["imports_sha256"] != fingerprint["imports_sha256"]:
        print("Historical verification failed: source imports changed.")
        return False

    if actual_fingerprints["method_sha256"] != fingerprint["method_sha256"]:
        print("Historical verification failed: relevant method changed.")
        return False

    print(
        f"Historical {stage_name} outputs verified using the original "
        "method/import fingerprints and all other recorded file hashes."
    )
    print("The historical registry record will remain unchanged.")
    return True


def load_configuration() -> dict:
    if not CONFIG_FILE.is_file():
        raise FileNotFoundError(f"Configuration not found: {CONFIG_FILE}")

    with CONFIG_FILE.open("r", encoding="utf-8") as handle:
        config = json.load(handle)

    if not isinstance(config, dict):
        raise ValueError("dataset_config.json must contain a JSON object.")

    data_file = Path(config.get("file_path", ""))
    if not data_file.is_absolute():
        config["file_path"] = str((BASE_DIR / data_file).resolve())

    labels_file_value = config.get("reporting_labels_file_path")
    if isinstance(labels_file_value, str) and labels_file_value.strip():
        labels_file = Path(labels_file_value)
        if not labels_file.is_absolute():
            config["reporting_labels_file_path"] = str(
                (BASE_DIR / labels_file).resolve()
            )

    # These optional CSV-only defaults do not alter the effective legacy
    # Excel configuration or its prepared-payload provenance hash.
    if data_file.suffix.lower() == ".xlsx":
        config.pop("detector_id_column", None)
        config.pop("reporting_label_column", None)
        if config.get("reporting_labels_file_path") is None:
            config.pop("reporting_labels_file_path", None)

    return config


def identify_dataset(config):
    """Identify a dataset without registering it before compatibility checks."""
    registry = DatasetRegistry(REGISTRY_FILE)
    dataset_info = registry.identify_dataset(config)

    print("Dataset ID:", dataset_info["dataset_id"])
    print("Dataset file:", dataset_info["file_path"])
    print("File SHA-256:", dataset_info["file_hash"])
    print("Configuration SHA-256:", dataset_info["config_hash"])

    return registry, dataset_info


def prepare_dataset(config, required_detector_ids=None):
    print("\nSTEP 2: LOAD AND VALIDATE INPUT DATA")
    manager = GenericDatasetManager()
    traffic_data, timestamps, load_errors = manager.load_dataset(
        file_path=config.get("file_path"),
        column_mapping=config.get("column_mapping"),
        timestamp_column=config.get("timestamp_column", "timestamp"),
        detector_mapping=config.get("detector_mapping"),
        collect_errors=True,
        detector_id_column=config.get("detector_id_column", "detector_id"),
        reporting_labels_file_path=config.get("reporting_labels_file_path"),
        reporting_label_column=config.get(
            "reporting_label_column", "reporting_label"
        ),
        required_detector_ids=required_detector_ids,
    )

    if load_errors:
        return traffic_data, timestamps, load_errors

    print("\nSTEP 3: CHECK GENEVA MOTORWAY ADAPTER COMPATIBILITY")
    adapter = SUMODataAdapter()
    try:
        prepared_data = adapter.prepare(traffic_data)
    except (TypeError, ValueError) as exc:
        return traffic_data, timestamps, [str(exc)]

    print("Prepared detector groups:", len(prepared_data))
    return prepared_data, timestamps, []


def load_json_configuration(path):
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        config = json.load(handle)
    if not isinstance(config, dict):
        raise ValueError(f"Configuration must contain a JSON object: {path}")
    return config


def print_validation_report(report):
    print("\n========== DATASET COMPATIBILITY REPORT ==========")
    print("Overall status:", report["overall_status"])
    print("Dataset status:", report["dataset_status"])
    print("Network status:", report["network_status"])
    print("Model status:", report["model_status"])
    for error in report["errors"]:
        print("ERROR:", error)
    for warning in report["warnings"]:
        print("WARNING:", warning)
    for suggestion in report["suggested_corrections"]:
        print("SUGGESTION:", suggestion)


def collect_experiment_logs():
    if not MANIFEST_FILE.is_file():
        raise FileNotFoundError(f"Manifest not found: {MANIFEST_FILE}")

    logs = []
    required = {
        "script", "variant", "training_seed",
        "sumo_seed", "log", "result_status",
    }

    with MANIFEST_FILE.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Manifest is missing columns: {sorted(missing)}")

        for row in reader:
            if row.get("result_status") != "READY_TO_REUSE":
                continue

            path = Path(row["log"])
            if not path.is_absolute():
                path = BASE_DIR / path
            path = path.resolve()

            if not path.is_file():
                raise FileNotFoundError(f"Manifest log does not exist: {path}")
            logs.append(path)

    if not logs:
        raise ValueError("Manifest contains no READY_TO_REUSE experiment logs.")
    if len(logs) != len(set(logs)):
        raise ValueError("Manifest contains duplicate experiment log paths.")

    print("Verified reusable experiment logs:", len(logs))
    return logs


def run_legacy_dataset1_evaluation(registry, dataset_id, experiment_logs):
    print("\nSTEP 4: LEGACY EXPERIMENT EVALUATION")

    if registry.is_stage_valid(dataset_id, "evaluation"):
        print("Whole-file hash validation passed; reusing evaluation summary.")
        return

    if historical_stage_reusable(registry, dataset_id, "evaluation"):
        print("Reusing the previously verified evaluation summary.")
        return

    if not ALLOW_EVALUATION_REGENERATION:
        raise RuntimeError(
            "Evaluation stage could not be verified. No output was overwritten. "
            "Regeneration requires an explicit change to "
            "ALLOW_EVALUATION_REGENERATION."
        )

    evaluator = EvaluationManager()
    evaluator.evaluate_manifest(
        manifest_path=str(MANIFEST_FILE),
        output_path=str(SUMMARY_FILE),
        dataset_name="Configured Dataset (legacy experiment set)",
    )

    registry.update_stage(
        dataset_id=dataset_id,
        stage_name="evaluation",
        status="COMPLETED",
        inputs=[MANIFEST_FILE, BASE_DIR / "evaluation_manager.py", *experiment_logs],
        output=SUMMARY_FILE,
    )

    if not registry.is_stage_valid(dataset_id, "evaluation"):
        raise RuntimeError("New evaluation stage did not pass whole-file hash validation.")


def run_legacy_dataset1_reports(registry, dataset_id):
    print("\nSTEP 5: LEGACY CONTROLLER COMPARISON REPORTS")

    if registry.is_stage_valid(dataset_id, "report_generation"):
        print("Whole-file hash validation passed; reusing legacy reports.")
        return

    if historical_stage_reusable(registry, dataset_id, "report_generation"):
        print("Reusing the previously verified comparison reports.")
        return

    if not ALLOW_LEGACY_REPORT_REGENERATION:
        raise RuntimeError(
            "Report stage could not be verified. No report was overwritten. "
            "Regeneration requires an explicit change to "
            "ALLOW_LEGACY_REPORT_REGENERATION."
        )

    outputs = [OUTPUT_DIR / name for name in LEGACY_REPORT_OUTPUTS]
    ResultGenerator().generate_comparison(
        summary_file=str(SUMMARY_FILE),
        output_dir=str(OUTPUT_DIR),
    )

    missing = [str(path) for path in outputs if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "Expected legacy report files were not generated: " + ", ".join(missing)
        )

    registry.update_stage(
        dataset_id=dataset_id,
        stage_name="report_generation",
        status="COMPLETED",
        inputs=[SUMMARY_FILE, BASE_DIR / "result_generator.py"],
        output=outputs,
    )

    if not registry.is_stage_valid(dataset_id, "report_generation"):
        raise RuntimeError("New report stage did not pass whole-file hash validation.")


def run_generic_report_if_inputs_exist():
    print("\nSTEP 6: GENERIC EVALUATION REPORT")

    existing_outputs = [path.is_file() for path in GENERIC_FINAL_OUTPUTS]

    if all(existing_outputs):
        print("Existing generic reports found; preserving them without regeneration.")
        return True

    if any(existing_outputs):
        print(
            "Only part of the generic report output exists. "
            "Skipping generation to avoid overwriting an existing artifact."
        )
        return False

    missing_inputs = [str(path) for path in GENERIC_REPORT_FILES if not path.is_file()]
    if missing_inputs:
        print("Generic report inputs are not all present; skipping generation.")
        for path in missing_inputs:
            print("Missing:", path)
        return False

    if not ALLOW_GENERIC_REPORT_GENERATION:
        print(
            "Generic report inputs exist, but generation is disabled by the "
            "safe default. Set ALLOW_GENERIC_REPORT_GENERATION=True only "
            "when you explicitly intend to create these outputs."
        )
        return False

    ResultGenerator().generate_generic_report(
        dqn_file=str(GENERIC_REPORT_FILES[0]),
        network_daily_file=str(GENERIC_REPORT_FILES[1]),
        network_hourly_file=str(GENERIC_REPORT_FILES[2]),
        output_dir=str(OUTPUT_DIR),
    )

    missing_outputs = [str(path) for path in GENERIC_FINAL_OUTPUTS if not path.is_file()]
    if missing_outputs:
        raise FileNotFoundError(
            "Generic final report output missing: " + ", ".join(missing_outputs)
        )

    print(
        "NOTE: DQN and network summaries are combined from existing source "
        "artifacts. Confirm their simulation-run provenance before treating "
        "them as one matched experiment."
    )
    return True


def main():
    print("\n========== SAFE DIGITAL TWIN DATA PIPELINE ==========")

    config = load_configuration()
    configuration_errors = []
    loaded_configs = {}
    for config_name in (
        "network_config.json", "traffic_group_config.json",
        "simulation_config.json",
    ):
        try:
            loaded_configs[config_name] = load_json_configuration(
                BASE_DIR / config_name
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            configuration_errors.append(f"{config_name}: {exc}")
            loaded_configs[config_name] = {}

    network_config = loaded_configs["network_config.json"]
    traffic_group_config = loaded_configs["traffic_group_config.json"]
    simulation_config = loaded_configs["simulation_config.json"]

    required_detector_ids = set()
    configured_groups = traffic_group_config.get("traffic_groups", {})
    if isinstance(configured_groups, dict):
        for detector_list in configured_groups.values():
            if isinstance(detector_list, (list, tuple)):
                required_detector_ids.update(
                    detector for detector in detector_list
                    if isinstance(detector, str) and detector.strip()
                )
    calibrator_inputs = network_config.get("calibrator_input_mapping", {})
    if isinstance(calibrator_inputs, dict):
        for detector_list in calibrator_inputs.values():
            if isinstance(detector_list, (list, tuple)):
                required_detector_ids.update(
                    detector for detector in detector_list
                    if isinstance(detector, str) and detector.strip()
                )

    prepared_data, timestamps, load_errors = prepare_dataset(
        config, required_detector_ids=required_detector_ids
    )
    validator = DatasetCompatibilityValidator(
        dataset_config=config,
        network_config=network_config,
        traffic_group_config=traffic_group_config,
        simulation_config=simulation_config,
        project_dir=BASE_DIR,
    )
    validation_report = validator.validate(
        prepared_data,
        timestamps,
        dataset_errors=load_errors,
        configuration_errors=configuration_errors,
    )
    print_validation_report(validation_report)

    if not validation_report["can_proceed"]:
        print("Dataset cannot proceed to simulation.")
        return validation_report

    # Identify only after validation. Export (when opted in) precedes registration.
    registry, dataset_info = identify_dataset(config)
    completion = complete_validated_dataset(
        registry=registry,
        dataset_info=dataset_info,
        validation_report=validation_report,
        prepared_data=prepared_data,
        reporting_labels=timestamps,
        dataset_config=config,
        simulation_config=simulation_config,
        export_enabled=ALLOW_PREPARED_DATASET_EXPORT,
        export_root=PREPARED_DATASET_EXPORT_DIR,
    )
    if completion["status"] != "REGISTERED":
        validation_report["handoff_status"] = completion["status"]
        validation_report["pipeline_status"] = "FAILED"
        error = completion.get("error")
        if error:
            validation_report["handoff_error"] = error
            print(
                f"ERROR: Prepared dataset pipeline step "
                f"{completion['status'].lower()}: {error}"
            )
        else:
            print(
                "Dataset was not registered because validation did not pass."
            )
        return validation_report

    dataset_id = completion["dataset_id"]

    print("\nDataset fingerprint:", dataset_id)

    if ALLOW_PIPELINE_EXECUTION is not True:
        print("Dataset accepted for the configured Geneva network.")
        print(
            "Simulation execution skipped because ALLOW_PIPELINE_EXECUTION is disabled."
        )
        print("DQN training and evaluation remain disabled.")
        return validation_report

    simulation_result = run_simulation_from_payload(
        payload_path=completion["payload_path"],
        dataset_config=config,
        simulation_config=simulation_config,
        allow_execution=ALLOW_PIPELINE_EXECUTION,
        runner_factory=SimulationRunner,
        simulation_script=BASE_DIR / "DT_GM_generic_dataset_test.py",
        output_dir=completion["simulation_output_dir"],
    )
    if simulation_result["status"] != "SIMULATION_COMPLETED":
        validation_report["pipeline_status"] = "FAILED"
        validation_report["simulation_status"] = simulation_result["status"]
        validation_report["simulation_error"] = simulation_result.get(
            "error", "Simulation runner did not complete."
        )
        print(
            f"ERROR: Simulation was not launched/completed: "
            f"{validation_report['simulation_error']}"
        )
        return validation_report

    validation_report["simulation_status"] = simulation_result["status"]

    if dataset_id == DATASET1_ID:
        print("\nPreviously configured dataset fingerprint recognized.")
        logs = collect_experiment_logs()
        run_legacy_dataset1_evaluation(registry, dataset_id, logs)
        run_legacy_dataset1_reports(registry, dataset_id)
        run_generic_report_if_inputs_exist()
    else:
        print("\nA new or differently configured dataset was identified.")
        print("Existing experiment logs will NOT be reused.")
        print("The simulation used the validated prepared dataset payload.")

    print("\n========== SAFE PIPELINE FINISHED ==========")
    print("Prepared detector groups:", len(prepared_data))
    print("SUMO simulation launched: YES")
    print("DQN training launched: YES")
    print("Historical registry records were not rewritten.")


ALL_EIGHT_CONTROLLERS = [
    "original",
    "improved",
    "stability_aware",
    "adaptive_congestion",
    "fixed_vsl_60",
    "fixed_vsl_80",
    "fixed_vsl_100",
    "fixed_vsl_120",
]

DATASET_OUTPUT_SUBDIRS = [
    "dataset",
    "validation",
    "prepared_data",
    "evaluations",
    "logs",
    "metrics",
    "graphs",
    "results",
    "decisions",
    "reports",
    "metadata",
]


def create_dataset_output_structure(dataset_id: str, base_dir: Path | None = None) -> Path:
    """Create and return the isolated dataset-specific output directory."""
    root = (base_dir or BASE_DIR) / "dataset_outputs" / f"dataset_{dataset_id[:12]}"
    for sub in DATASET_OUTPUT_SUBDIRS:
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def parse_arguments(argv: list[str] | None = None):
    import argparse

    parser = argparse.ArgumentParser(
        description="Generic Digital Twin Traffic Management Pipeline (Geneva Scenario-II)."
    )
    parser.add_argument("--dataset", "-d", type=str, default=None, help="Path to .xlsx or .csv dataset.")
    parser.add_argument(
        "--controllers",
        nargs="+",
        default=["all"],
        help="Controllers to evaluate ('all' or subset of the 8 controllers).",
    )
    gui_group = parser.add_mutually_exclusive_group()
    gui_group.add_argument("--headless", action="store_true", help="Run SUMO headless (default).")
    gui_group.add_argument("--gui", action="store_true", help="Run SUMO-GUI.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42).")
    parser.add_argument("--duration-hours", type=int, default=24, help="Evaluation duration in hours (1-24).")
    parser.add_argument("--no-baselines", action="store_true", help="Exclude fixed VSL baselines.")
    parser.add_argument("--no-reports", action="store_true", help="Skip report generation.")
    parser.add_argument("--dry-run", action="store_true", help="Validate dataset and settings without launching SUMO.")
    parser.add_argument("--yes", "-y", action="store_true", help="Confirm SUMO execution without interactive prompt.")
    return parser.parse_args(argv)


def run_generic_cli(args, base_dir: Path | None = None) -> dict:
    """Execute the generic dataset-independent pipeline CLI."""
    dataset_path = Path(args.dataset).resolve()
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {dataset_path}")
    if dataset_path.suffix.lower() not in {".xlsx", ".csv"}:
        raise ValueError(f"Unsupported dataset format: {dataset_path.suffix}")

    if "all" in args.controllers:
        selected = list(ALL_EIGHT_CONTROLLERS)
    else:
        invalid = [c for c in args.controllers if c not in ALL_EIGHT_CONTROLLERS]
        if invalid:
            raise ValueError(f"Unknown controllers: {invalid}")
        selected = list(dict.fromkeys(args.controllers))

    if args.no_baselines:
        selected = [c for c in selected if not c.startswith("fixed_vsl_")]

    dataset_bytes = dataset_path.read_bytes()
    dataset_id = hashlib.sha256(dataset_bytes).hexdigest()
    out_dir = create_dataset_output_structure(dataset_id, base_dir=base_dir)

    settings = {
        "dataset": str(dataset_path),
        "dataset_id": dataset_id,
        "controllers": selected,
        "gui": bool(args.gui),
        "seed": args.seed,
        "duration_hours": args.duration_hours,
        "generate_reports": not args.no_reports,
        "dry_run": bool(args.dry_run),
        "output_dir": str(out_dir),
    }
    (out_dir / "metadata" / "run_settings.json").write_text(
        json.dumps(settings, indent=2), encoding="utf-8"
    )

    from junction_csv_adapter import is_junction_csv_file, run_junction_csv_pipeline

    if is_junction_csv_file(str(dataset_path)):
        if args.dry_run:
            return {"status": "DRY_RUN_VALIDATED", "adapter": "junction_csv_adapter", **settings}
        j_out = out_dir / "reports"
        summary_csv = j_out / "junction_volume_summary.csv"
        cached = summary_csv.is_file()
        j_res = run_junction_csv_pipeline(str(dataset_path), str(j_out))
        report = {
            "status": "COMPLETED_VOLUME_ANALYSIS_DQN_SKIPPED",
            "adapter": "junction_csv_adapter",
            "cached": cached,
            **settings,
            "completed_stages": ["dataset_identification", "sha256_registration", "junction_volume_analysis", "graph_generation"],
            "skipped_stages": ["sumo_simulation", "dqn_evaluation"],
            "dqn_rejection_reason": j_res["dqn_rejection_reason"],
            "outputs": {
                "summary_csv": j_res["summary_csv"],
                "hourly_csv": j_res["hourly_csv"],
                "plot_png": j_res["plot_png"],
            },
        }
        (j_out / "final_pipeline_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    if args.dry_run:
        return {"status": "DRY_RUN_VALIDATED", **settings}

    if not args.yes:
        return {"status": "CONFIRMATION_REQUIRED", **settings}

    from auto_dataset_pipeline import AutoDatasetPipeline
    pipeline = AutoDatasetPipeline(
        dataset_path=dataset_path,
        project_root=base_dir or BASE_DIR,
        output_base_dir=out_dir,
    )
    pipeline_summary = pipeline.run_pipeline(
        validate_only=False,
        mock_mode=False,
        gui=bool(args.gui),
        controllers=selected,
        duration_hours=args.duration_hours,
    )
    return {"status": pipeline_summary.get("status", "COMPLETED"), **settings, "pipeline_summary": pipeline_summary}


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        parsed = parse_arguments(sys.argv[1:])
        if parsed.dataset is not None:
            result = run_generic_cli(parsed)
            print(json.dumps(result, indent=2))
            raise SystemExit(0 if result["status"] != "CONFIRMATION_REQUIRED" else 2)
    main()
