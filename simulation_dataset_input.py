"""Import-safe command-line selection for simulation dataset inputs."""

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from dataset_registry import (
    load_effective_dataset_config,
    verify_prepared_dataset_source,
)
from prepared_dataset_io import (
    _canonical_config_hash,
    load_prepared_dataset_with_metadata,
)


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(f"Invalid simulation input arguments: {message}")


def load_simulation_dataset_input(
    argv=None, *, dataset_config=None, simulation_config=None
):
    """Return records, labels and output directory, or None for legacy mode.

    Unknown arguments are left for other command-line consumers. Supplying
    ``--prepared-dataset`` always selects payload mode; payload errors are
    propagated and never fall back to workbook loading.
    """
    parser = _ArgumentParser(add_help=False)
    parser.add_argument("--prepared-dataset", metavar="PATH")
    parser.add_argument("--output-dir", metavar="PATH")
    arguments, _ = parser.parse_known_args(argv)

    if arguments.prepared_dataset is None:
        if arguments.output_dir is not None:
            raise ValueError("--output-dir requires --prepared-dataset.")
        return None

    if arguments.output_dir is None:
        raise ValueError("Prepared-dataset mode requires --output-dir.")

    try:
        output_directory = Path(arguments.output_dir).expanduser().resolve()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise ValueError("The --output-dir path is not valid.") from exc
    if not output_directory.exists() or not output_directory.is_dir():
        raise ValueError(
            f"The --output-dir must be an existing directory: {output_directory}"
        )
    if any(output_directory.iterdir()):
        raise ValueError(
            f"The --output-dir must be empty before prepared simulation: {output_directory}"
        )

    try:
        payload_path = Path(arguments.prepared_dataset).expanduser().resolve()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise ValueError(
            "The --prepared-dataset path is not a valid filesystem path."
        ) from exc
    if not payload_path.exists():
        raise ValueError(
            f"The explicitly supplied prepared dataset does not exist: {payload_path}"
        )
    if not payload_path.is_file():
        raise ValueError(
            f"The explicitly supplied prepared dataset is not a regular file: "
            f"{payload_path}"
        )

    try:
        detector_records, reporting_labels, metadata = (
            load_prepared_dataset_with_metadata(payload_path)
        )
        base_dir = Path(__file__).resolve().parent
        if dataset_config is None:
            dataset_config = load_effective_dataset_config(
                base_dir / "dataset_config.json", base_dir
            )
        if simulation_config is None:
            with (base_dir / "simulation_config.json").open(
                "r", encoding="utf-8-sig"
            ) as handle:
                simulation_config = json.load(handle)
        expected_dataset_hash = _canonical_config_hash(
            dataset_config, "dataset_config"
        )
        expected_simulation_hash = _canonical_config_hash(
            simulation_config, "simulation_config"
        )
        if metadata["dataset_config_sha256"] != expected_dataset_hash:
            raise ValueError(
                "Prepared payload dataset_config_sha256 does not match the "
                "active dataset configuration."
            )
        if metadata["simulation_config_sha256"] != expected_simulation_hash:
            raise ValueError(
                "Prepared payload simulation_config_sha256 does not match the "
                "active simulation configuration."
            )
        verify_prepared_dataset_source(
            dataset_config, metadata.get("dataset_id")
        )
        return detector_records, reporting_labels, output_directory
    except (OSError, ValueError) as exc:
        raise ValueError(
            "Could not load the explicitly supplied --prepared-dataset payload: "
            f"{exc}"
        ) from exc


def simulation_output_path(configured_path, output_dir=None):
    """Keep legacy paths, or place a configured filename in prepared run output."""
    configured = Path(configured_path)
    if output_dir is None:
        return configured
    return Path(output_dir) / configured.name


def prepare_sumo_detector_output_files(sumocfg_path, output_dir):
    """Create an output-local detector XML overlay and return SUMO additional files.

    The configured SUMO additional files stay unchanged. Only active detector
    output filenames are redirected through a run-local XML overlay.
    """
    sumocfg_path = Path(sumocfg_path).resolve()
    output_dir = Path(output_dir).resolve()
    sumocfg_root = ET.parse(sumocfg_path).getroot()
    additional_node = sumocfg_root.find("./input/additional-files")
    if additional_node is None or not additional_node.get("value"):
        raise ValueError(f"SUMO config has no input/additional-files: {sumocfg_path}")

    configured_files = [
        item.strip() for item in additional_node.get("value").split(",")
        if item.strip()
    ]
    resolved_files = []
    output_targets = []
    overlay_index = 0
    for item in configured_files:
        source = Path(item)
        if not source.is_absolute():
            source = sumocfg_path.parent / source
        source = source.resolve()
        if not source.is_file():
            raise FileNotFoundError(f"SUMO additional file does not exist: {source}")

        root = ET.parse(source).getroot()
        detector_nodes = [
            node for node in root.iter("inductionLoop") if node.get("file")
        ]
        if not detector_nodes:
            resolved_files.append(str(source))
            continue

        overlay_index += 1
        overlay_path = output_dir / f"sumo_detectors_{overlay_index}.add.xml"
        for node in detector_nodes:
            output_name = Path(node.get("file")).name
            output_target = output_dir / output_name
            node.set("file", str(output_target))
            output_targets.append(str(output_target))
        with overlay_path.open("xb") as handle:
            ET.ElementTree(root).write(handle, encoding="utf-8", xml_declaration=True)
        resolved_files.append(str(overlay_path))

    if overlay_index == 0:
        return resolved_files, []
    return resolved_files, output_targets
