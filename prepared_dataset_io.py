"""Safe JSON handoff for prepared detector data and hourly report labels."""

import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import uuid


SCHEMA_VERSION = 1
REQUIRED_FIELDS = ("carFlows", "carSpeeds", "truckFlows", "truckSpeeds")
REQUIRED_PAYLOAD_KEYS = {
    "schema_version", "metadata", "detector_records", "reporting_labels"
}
REQUIRED_METADATA_KEYS = {
    "dataset_id", "dataset_config_sha256", "simulation_config_sha256"
}
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_INVALID_FILENAME_CHARS = set('<>:"/\\|?*')


def _canonical_config_hash(config, name):
    if not isinstance(config, dict):
        raise ValueError(f"{name} must be a dictionary for handoff metadata.")
    try:
        encoded = json.dumps(
            config, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} is not valid JSON configuration: {exc}") from exc
    return hashlib.sha256(encoded).hexdigest()


def _validate_records(detector_records):
    if not isinstance(detector_records, dict) or not detector_records:
        raise ValueError("detector_records must be a non-empty detector mapping.")

    normalized = {}
    lengths = {}
    for detector, records in detector_records.items():
        if not isinstance(detector, str) or not detector.strip():
            raise ValueError(f"Invalid detector ID: {detector!r}.")
        if not isinstance(records, (list, tuple)) or not records:
            raise ValueError(f"Detector {detector!r} has no records.")

        detector_records_normalized = []
        for index, record in enumerate(records):
            if not isinstance(record, (list, tuple)) or len(record) != 4:
                raise ValueError(
                    f"Detector {detector!r}, record {index} must contain exactly "
                    "four values in order carFlows, carSpeeds, truckFlows, truckSpeeds."
                )
            values = []
            for field, value in zip(REQUIRED_FIELDS, record):
                if isinstance(value, bool):
                    raise ValueError(
                        f"Detector {detector!r}, record {index}, {field} must be numeric."
                    )
                try:
                    numeric = float(value)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError(
                        f"Detector {detector!r}, record {index}, {field} is nonnumeric."
                    ) from exc
                if not math.isfinite(numeric):
                    raise ValueError(
                        f"Detector {detector!r}, record {index}, {field} must be finite."
                    )
                if numeric < 0:
                    raise ValueError(
                        f"Detector {detector!r}, record {index}, {field} cannot be negative."
                    )
                values.append(numeric)
            detector_records_normalized.append(values)

        normalized[detector] = detector_records_normalized
        lengths[detector] = len(detector_records_normalized)

    if len(set(lengths.values())) != 1:
        raise ValueError(f"Detector record lengths are inconsistent: {lengths}.")
    return normalized


def _validate_reporting_labels(reporting_labels):
    if not isinstance(reporting_labels, (list, tuple)) or not reporting_labels:
        raise ValueError("reporting_labels must be a non-empty list of labels.")

    labels = []
    seen = set()
    for index, label in enumerate(reporting_labels):
        if not isinstance(label, str) or not label.strip():
            raise ValueError(
                f"Reporting label at index {index} must be a non-empty string."
            )
        if (any(char in _INVALID_FILENAME_CHARS or ord(char) < 32 for char in label)
                or label in {".", ".."}):
            raise ValueError(
                f"Reporting label at index {index} is not safe for report filenames: "
                f"{label!r}."
            )
        if label in seen:
            raise ValueError(f"Duplicate reporting label: {label!r}.")
        labels.append(label)
        seen.add(label)
    return labels


def _payload_metadata(dataset_id, dataset_config, simulation_config):
    if dataset_id is not None and (
        not isinstance(dataset_id, str) or not dataset_id.strip()
    ):
        raise ValueError("dataset_id must be None or a non-empty string.")
    return {
        "dataset_id": dataset_id,
        "dataset_config_sha256": _canonical_config_hash(
            dataset_config, "dataset_config"
        ),
        "simulation_config_sha256": _canonical_config_hash(
            simulation_config, "simulation_config"
        ),
    }


def write_prepared_dataset(
    detector_records,
    reporting_labels,
    output_dir,
    dataset_config,
    simulation_config,
    *,
    dataset_id=None,
    filename=None,
):
    """Write a validated JSON payload and return its unique path.

    A UUID filename is selected by default. If ``filename`` is supplied, an
    existing target is treated as a collision and is never overwritten.
    The completed same-directory temporary file is atomically published with
    an exclusive hard link, which also prevents a concurrent writer from
    replacing an existing payload.
    """
    records = _validate_records(detector_records)
    labels = _validate_reporting_labels(reporting_labels)
    metadata = _payload_metadata(dataset_id, dataset_config, simulation_config)

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    if filename is None:
        filename = f"prepared_dataset_{uuid.uuid4().hex}.json"
    if (not isinstance(filename, str) or not filename.strip()
            or Path(filename).name != filename or filename in {".", ".."}):
        raise ValueError("filename must be a simple file name, not a path.")
    target = directory / filename
    if target.exists():
        raise FileExistsError(f"Prepared dataset payload already exists: {target}")

    payload = {
        "schema_version": SCHEMA_VERSION,
        "metadata": metadata,
        "detector_records": records,
        "reporting_labels": labels,
    }
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=directory,
            prefix=f".{target.name}.", suffix=".tmp", delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(
                payload, temporary_file, ensure_ascii=False, allow_nan=False,
                separators=(",", ":"),
            )
            temporary_file.flush()
            os.fsync(temporary_file.fileno())

        # link() creates the final name atomically and fails if it already exists.
        os.link(temporary_path, target)
        temporary_path.unlink()
        temporary_path = None
    except FileExistsError as exc:
        raise FileExistsError(
            f"Prepared dataset payload already exists: {target}"
        ) from exc
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
    return target


def _reject_json_constant(value):
    raise ValueError(f"Invalid non-finite JSON number: {value}.")


def load_prepared_dataset_with_metadata(payload_path):
    """Load a validated payload and return records, labels, and metadata."""
    path = Path(payload_path)
    try:
        with path.open("r", encoding="utf-8") as payload_file:
            payload = json.load(payload_file, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed or incomplete prepared dataset JSON: {exc}.") from exc
    except OSError as exc:
        raise ValueError(f"Could not read prepared dataset payload {path}: {exc}.") from exc

    if not isinstance(payload, dict):
        raise ValueError("Prepared dataset payload must be a JSON object.")
    missing_keys = REQUIRED_PAYLOAD_KEYS - set(payload)
    if missing_keys:
        raise ValueError(f"Prepared dataset payload is missing keys: {sorted(missing_keys)}.")
    extra_keys = set(payload) - REQUIRED_PAYLOAD_KEYS
    if extra_keys:
        raise ValueError(f"Prepared dataset payload has unsupported keys: {sorted(extra_keys)}.")

    version = payload["schema_version"]
    if (isinstance(version, bool) or not isinstance(version, int)
            or version != SCHEMA_VERSION):
        raise ValueError(
            f"Unsupported prepared dataset schema_version {version!r}; "
            f"expected {SCHEMA_VERSION}."
        )

    metadata = payload["metadata"]
    if not isinstance(metadata, dict):
        raise ValueError("Payload metadata must be a JSON object.")
    if set(metadata) != REQUIRED_METADATA_KEYS:
        missing = REQUIRED_METADATA_KEYS - set(metadata)
        extra = set(metadata) - REQUIRED_METADATA_KEYS
        raise ValueError(
            f"Payload metadata keys are invalid; missing={sorted(missing)}, "
            f"unsupported={sorted(extra)}."
        )
    dataset_id = metadata["dataset_id"]
    if dataset_id is not None and (
        not isinstance(dataset_id, str) or not dataset_id.strip()
    ):
        raise ValueError("Payload metadata dataset_id must be null or a non-empty string.")
    for field in ("dataset_config_sha256", "simulation_config_sha256"):
        value = metadata[field]
        if not isinstance(value, str) or not _SHA256_PATTERN.fullmatch(value):
            raise ValueError(f"Payload metadata {field} must be a lowercase SHA-256 digest.")

    records = _validate_records(payload["detector_records"])
    labels = _validate_reporting_labels(payload["reporting_labels"])
    return records, labels, dict(metadata)


def load_prepared_dataset(payload_path):
    """Load and validate a payload; return (detector_records, reporting_labels)."""
    records, labels, _ = load_prepared_dataset_with_metadata(payload_path)
    return records, labels
