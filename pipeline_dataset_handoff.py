"""Pipeline-side validation, export, and registry ordering for dataset handoff."""

from pathlib import Path
import uuid

from prepared_dataset_io import write_prepared_dataset


def complete_validated_dataset(
    registry,
    dataset_info,
    validation_report,
    prepared_data,
    reporting_labels,
    dataset_config,
    simulation_config,
    export_enabled,
    export_root,
):
    """Optionally export a validated handoff, then register its dataset record."""
    if not validation_report.get("can_proceed"):
        return {"status": "VALIDATION_REJECTED"}

    dataset_id = (
        dataset_info.get("dataset_id")
        if isinstance(dataset_info, dict) else None
    )
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        return {
            "status": "IDENTIFICATION_FAILED",
            "error": "Registry identification did not return a valid dataset ID.",
        }

    payload_path = None
    run_id = None
    simulation_output_dir = None
    if export_enabled:
        try:
            run_id = f"{dataset_id}_{uuid.uuid4().hex}"
            run_directory = Path(export_root) / run_id
            run_directory.mkdir(parents=True, exist_ok=False)
            simulation_output_dir = run_directory / "simulation_outputs"
            simulation_output_dir.mkdir(exist_ok=False)
            payload_path = write_prepared_dataset(
                prepared_data,
                reporting_labels,
                run_directory,
                dataset_config,
                simulation_config,
                dataset_id=dataset_id,
            )
            print("Prepared dataset payload exported:", payload_path)
        except Exception as exc:
            return {
                "status": "EXPORT_FAILED",
                "error": str(exc),
                "run_id": run_id,
            }

    try:
        registry.register_dataset(dataset_info)
    except Exception as exc:
        return {
            "status": "REGISTRATION_FAILED",
            "error": str(exc),
            "payload_path": str(payload_path) if payload_path else None,
            "run_id": run_id,
            "simulation_output_dir": (
                str(simulation_output_dir) if simulation_output_dir else None
            ),
        }

    return {
        "status": "REGISTERED",
        "dataset_id": dataset_id,
        "payload_path": str(payload_path) if payload_path else None,
        "run_id": run_id,
        "simulation_output_dir": (
            str(simulation_output_dir) if simulation_output_dir else None
        ),
    }
