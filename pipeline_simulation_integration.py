"""Import-safe validation and runner handoff for prepared dataset payloads."""

from prepared_dataset_io import (
    _canonical_config_hash,
    load_prepared_dataset_with_metadata,
)
from dataset_registry import verify_prepared_dataset_source
from pathlib import Path


def run_simulation_from_payload(
    payload_path,
    dataset_config,
    simulation_config,
    allow_execution,
    runner_factory,
    simulation_script,
    output_dir=None,
):
    """Validate payload provenance and pass its exact path to SimulationRunner."""
    if allow_execution is not True:
        return {"status": "SKIPPED_DISABLED"}

    if payload_path is None:
        return {
            "status": "PAYLOAD_MISSING",
            "error": (
                "Simulation execution requires an exported prepared dataset payload; "
                "workbook fallback is disabled for this execution path."
            ),
        }

    if output_dir is None:
        return {
            "status": "OUTPUT_DIRECTORY_MISSING",
            "error": "Prepared-dataset execution requires a unique output directory.",
        }
    try:
        output_directory = Path(output_dir).expanduser().resolve()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return {"status": "OUTPUT_DIRECTORY_INVALID", "error": str(exc)}
    if not output_directory.is_dir():
        return {
            "status": "OUTPUT_DIRECTORY_INVALID",
            "error": f"Simulation output directory does not exist: {output_directory}",
        }
    if any(output_directory.iterdir()):
        return {
            "status": "OUTPUT_DIRECTORY_NOT_EMPTY",
            "error": f"Simulation output directory is not empty: {output_directory}",
        }

    try:
        payload_file = Path(payload_path).expanduser()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return {
            "status": "PAYLOAD_INVALID",
            "error": f"Prepared dataset payload path is invalid: {exc}",
        }
    if not payload_file.exists():
        return {
            "status": "PAYLOAD_MISSING",
            "error": f"Prepared dataset payload does not exist: {payload_file}",
        }
    if not payload_file.is_file():
        return {
            "status": "PAYLOAD_INVALID",
            "error": f"Prepared dataset payload is not a file: {payload_file}",
        }

    try:
        _, _, metadata = load_prepared_dataset_with_metadata(payload_path)
    except (OSError, TypeError, ValueError) as exc:
        return {
            "status": "PAYLOAD_INVALID",
            "error": f"Could not validate prepared dataset payload: {exc}",
        }

    try:
        expected_dataset_hash = _canonical_config_hash(
            dataset_config, "dataset_config"
        )
        expected_simulation_hash = _canonical_config_hash(
            simulation_config, "simulation_config"
        )
    except ValueError as exc:
        return {"status": "CONFIGURATION_INVALID", "error": str(exc)}

    if metadata["dataset_config_sha256"] != expected_dataset_hash:
        return {
            "status": "CONFIGURATION_HASH_MISMATCH",
            "error": (
                "Prepared payload dataset_config_sha256 does not match the active "
                "dataset configuration."
            ),
        }
    if metadata["simulation_config_sha256"] != expected_simulation_hash:
        return {
            "status": "CONFIGURATION_HASH_MISMATCH",
            "error": (
                "Prepared payload simulation_config_sha256 does not match the active "
                "simulation configuration."
            ),
        }

    try:
        verify_prepared_dataset_source(
            dataset_config, metadata.get("dataset_id")
        )
    except ValueError as exc:
        return {
            "status": "DATASET_PROVENANCE_FAILED",
            "error": str(exc),
        }

    try:
        runner = runner_factory(simulation_script)
        return_code = runner.run(
            allow_execution=True,
            prepared_dataset_path=payload_path,
            output_dir=output_directory,
            dataset_config=dataset_config,
            simulation_config=simulation_config,
        )
    except Exception as exc:
        return {
            "status": "RUNNER_FAILED",
            "error": str(exc),
        }

    return {
        "status": "SIMULATION_COMPLETED",
        "return_code": return_code,
    }
