"""Default-deny runner entry point for an already prepared dataset payload."""

import argparse
import re
import subprocess
import sys
import uuid
from pathlib import Path

from prepared_dataset_io import (
    _canonical_config_hash,
    load_prepared_dataset_with_metadata,
)
from dataset_registry import verify_prepared_dataset_source
from simulation_runner import SimulationRunner


BASE_DIR = Path(__file__).resolve().parent
PREPARED_DATASET_RUNS_DIR = BASE_DIR / "prepared_dataset_runs"
# The supplied path omitted "93" from the dataset-ID directory; this is the
# existing payload location verified in the workspace.
DEFAULT_PREPARED_DATASET = (
    PREPARED_DATASET_RUNS_DIR
    / "600499955f7e6f892f3d47d8665c783ff14a79bab3af274645ff3e9a61536b93_e82883acd4c24a0191d233241311e0f0"
    / "prepared_dataset_1120f6ba765b4279b8eb4d264c1fa82d.json"
)
ALLOW_PREPARED_SIMULATION_EXECUTION = False
_DATASET_ID_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def load_effective_configurations():
    """Reuse the pipeline's loader without invoking its main pipeline flow."""
    # Importing run_pipeline does not call main(); its entry point is guarded.
    from run_pipeline import load_configuration, load_json_configuration

    dataset_config = load_configuration()
    simulation_config = load_json_configuration(BASE_DIR / "simulation_config.json")
    return dataset_config, simulation_config


def validate_payload_provenance(
    payload_path, dataset_config, simulation_config
):
    """Validate payload structure and its hashes against effective configs."""
    try:
        resolved_payload = Path(payload_path).expanduser().resolve()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise ValueError("Prepared dataset payload path is invalid.") from exc

    if not resolved_payload.exists():
        raise FileNotFoundError(
            f"Prepared dataset payload does not exist: {resolved_payload}"
        )
    if not resolved_payload.is_file():
        raise ValueError(
            f"Prepared dataset payload is not a regular file: {resolved_payload}"
        )

    try:
        detector_records, reporting_labels, metadata = (
            load_prepared_dataset_with_metadata(resolved_payload)
        )
    except (OSError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid prepared dataset payload: {exc}") from exc

    expected_dataset_hash = _canonical_config_hash(
        dataset_config, "dataset_config"
    )
    expected_simulation_hash = _canonical_config_hash(
        simulation_config, "simulation_config"
    )
    for field, expected in (
        ("dataset_config_sha256", expected_dataset_hash),
        ("simulation_config_sha256", expected_simulation_hash),
    ):
        actual = metadata[field]
        if actual != expected:
            raise ValueError(
                f"Prepared payload {field} mismatch: stored {actual}, "
                f"effective configuration {expected}."
            )

    dataset_id = metadata.get("dataset_id")
    verify_prepared_dataset_source(dataset_config, dataset_id)

    return resolved_payload, detector_records, reporting_labels, metadata


def plan_unique_output_paths(dataset_id, runs_root, uuid_factory=uuid.uuid4):
    """Plan a unique output path without creating any directory."""
    if not isinstance(dataset_id, str) or not _DATASET_ID_PATTERN.fullmatch(dataset_id):
        raise ValueError("dataset_id must be a 64-character lowercase SHA-256 identifier.")

    root = Path(runs_root).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Prepared dataset runs directory does not exist: {root}")

    run_id = f"{dataset_id}_{uuid_factory().hex}"
    run_directory = root / run_id
    output_directory = run_directory / "simulation_outputs"
    if run_directory.exists() or output_directory.exists():
        raise FileExistsError(f"Prepared simulation run path already exists: {run_directory}")
    return run_directory, output_directory


def run_prepared_dataset(
    prepared_dataset_path=DEFAULT_PREPARED_DATASET,
    *,
    dataset_config=None,
    simulation_config=None,
    runner_factory=SimulationRunner,
    runs_root=PREPARED_DATASET_RUNS_DIR,
    uuid_factory=uuid.uuid4,
):
    """Validate and preview a prepared-payload run; execute only when enabled."""
    if dataset_config is None or simulation_config is None:
        effective_dataset_config, effective_simulation_config = (
            load_effective_configurations()
        )
        if dataset_config is None:
            dataset_config = effective_dataset_config
        if simulation_config is None:
            simulation_config = effective_simulation_config

    payload_path, _, _, metadata = validate_payload_provenance(
        prepared_dataset_path, dataset_config, simulation_config
    )
    run_directory, output_directory = plan_unique_output_paths(
        metadata["dataset_id"], runs_root, uuid_factory
    )

    runner = runner_factory(
        BASE_DIR / "DT_GM_generic_dataset_test.py",
        allow_execution=ALLOW_PREPARED_SIMULATION_EXECUTION,
    )

    if ALLOW_PREPARED_SIMULATION_EXECUTION is not True:
        command = runner.build_command(
            prepared_dataset_path=payload_path,
            output_dir=output_directory,
            allow_not_created_output_dir=True,
            dataset_config=dataset_config,
            simulation_config=simulation_config,
        )
        print("Prepared dataset validated:", payload_path)
        print("Planned run directory:", run_directory)
        print("Planned simulation output directory:", output_directory)
        print("Validated command:", subprocess.list2cmdline(command))
        print("Execution disabled: ALLOW_PREPARED_SIMULATION_EXECUTION is False.")
        return {
            "status": "EXECUTION_DISABLED",
            "payload_path": payload_path,
            "run_directory": run_directory,
            "output_directory": output_directory,
            "command": command,
        }

    # Exclusive creation prevents reuse. Existing output is never removed or cleaned.
    run_directory.mkdir(exist_ok=False)
    output_directory.mkdir(exist_ok=False)
    if any(output_directory.iterdir()):
        raise ValueError(
            f"New simulation output directory is unexpectedly non-empty: {output_directory}"
        )

    print("Prepared dataset validated:", payload_path)
    print("Simulation output directory:", output_directory)
    return_code = runner.run(
        allow_execution=ALLOW_PREPARED_SIMULATION_EXECUTION,
        prepared_dataset_path=payload_path,
        output_dir=output_directory,
        dataset_config=dataset_config,
        simulation_config=simulation_config,
    )
    return {
        "status": "EXECUTED",
        "return_code": return_code,
        "payload_path": payload_path,
        "run_directory": run_directory,
        "output_directory": output_directory,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate and optionally run an existing prepared dataset payload."
    )
    parser.add_argument(
        "--prepared-dataset",
        default=str(DEFAULT_PREPARED_DATASET),
        help="Existing prepared dataset JSON payload.",
    )
    args = parser.parse_args(argv)
    try:
        result = run_prepared_dataset(args.prepared_dataset)
    except (FileNotFoundError, OSError, TypeError, ValueError) as exc:
        print(f"Prepared dataset preflight failed: {exc}", file=sys.stderr)
        return 2
    if result["status"] == "EXECUTION_DISABLED":
        return 0
    return 0 if result.get("return_code") == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
