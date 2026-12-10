
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
import re


class DatasetRegistry:

    def __init__(self, registry_path="dataset_registry.json"):

        self.registry_path = Path(registry_path)

        if self.registry_path.exists():

            with open(self.registry_path, "r", encoding="utf-8") as file:
                self.registry = json.load(file)

        else:
            self.registry = {"datasets": {}}

        self.registry.setdefault("datasets", {})

    # --------------------------------------------------
    # 1. FILE HASH
    # --------------------------------------------------

    @staticmethod
    def calculate_file_hash(file_path):

        path = Path(file_path)

        if not path.exists() or not path.is_file():
            raise FileNotFoundError(path)

        sha256 = hashlib.sha256()

        with open(path, "rb") as file:

            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                sha256.update(chunk)

        return sha256.hexdigest()

    # --------------------------------------------------
    # 2. CONFIGURATION HASH
    # --------------------------------------------------

    @classmethod
    def calculate_config_hash(cls, config):

        relevant_config = {
            "timestamp_column": config.get(
                "timestamp_column", "timestamp"
            ),
            "column_mapping": config.get(
                "column_mapping", {}
            ),
            "detector_mapping": config.get(
                "detector_mapping", {}
            )
        }

        # Unit declarations affect SUMO calibrator/model compatibility. Include
        # them when supplied, while leaving historical fingerprints unchanged
        # for configurations that predate these optional fields.
        for unit_field in ("flow_unit", "speed_unit"):
            if unit_field in config:
                relevant_config[unit_field] = config[unit_field]

        source_path = Path(config.get("file_path", ""))
        if source_path.suffix.lower() == ".csv":
            for field, default in (
                ("detector_id_column", "detector_id"),
                ("reporting_label_column", "reporting_label"),
                ("reporting_labels_file_path", None),
            ):
                relevant_config[field] = config.get(field, default)

            labels_path_value = config.get("reporting_labels_file_path")
            if isinstance(labels_path_value, str) and labels_path_value.strip():
                labels_path = Path(labels_path_value)
                if not labels_path.is_absolute():
                    labels_path = source_path.parent / labels_path
                relevant_config["reporting_labels_file_sha256"] = (
                    cls.calculate_file_hash(labels_path)
                )

        content = json.dumps(
            relevant_config,
            sort_keys=True,
            separators=(",", ":")
        )

        return hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

    # --------------------------------------------------
    # 3. IDENTIFY DATASET
    # --------------------------------------------------

    @classmethod
    def identify_dataset(cls, config):

        file_path = Path(config["file_path"])

        file_hash = cls.calculate_file_hash(file_path)

        config_hash = cls.calculate_config_hash(config)

        identity = file_hash + config_hash

        dataset_id = hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()

        return {
            "dataset_id": dataset_id,
            "file_hash": file_hash,
            "config_hash": config_hash,
            "file_name": file_path.name,
            "file_path": str(file_path.resolve())
        }
    # --------------------------------------------------
    # 4. REGISTER DATASET
    # --------------------------------------------------

    def register_dataset(self, dataset_info):

        dataset_id = dataset_info["dataset_id"]

        if dataset_id in self.registry["datasets"]:

            print("Existing dataset identified.")

            return self.registry["datasets"][dataset_id]

        record = {
            **dataset_info,
            "registered_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "stages": {}
        }

        self.registry["datasets"][dataset_id] = record

        self.save()

        print("New dataset registered.")

        return record

    # --------------------------------------------------
    # 5. GET DATASET
    # --------------------------------------------------

    def get_dataset(self, dataset_id):

        return self.registry["datasets"].get(dataset_id)

    # --------------------------------------------------
    # 6. CALCULATE OUTPUT HASH
    # --------------------------------------------------

    def calculate_output_hash(self, output_path):

        path = Path(output_path)

        if not path.exists() or not path.is_file():
            return None

        return self.calculate_file_hash(path)

    # --------------------------------------------------
    # 7. CALCULATE INPUT AND OUTPUT FILE HASHES
    # --------------------------------------------------

    def calculate_files_hashes(self, items):

        if items is None:
            return []

        if isinstance(items, (str, Path)):
            items = [items]

        files = []

        for item in items:

            path = Path(item)

            if not path.exists() or not path.is_file():
                raise FileNotFoundError(path)

            files.append({
                "path": str(path.resolve()),
                "sha256": self.calculate_file_hash(path)
            })

        return files

    # --------------------------------------------------
    # 8. UPDATE PIPELINE STAGE
    # --------------------------------------------------

    def update_stage(
        self,
        dataset_id,
        stage_name,
        status,
        output=None,
        inputs=None
    ):

        record = self.get_dataset(dataset_id)

        if record is None:
            raise KeyError("Dataset is not registered.")

        input_files = self.calculate_files_hashes(inputs)

        output_files = self.calculate_files_hashes(output)

        if status == "COMPLETED":

            if not input_files:
                raise ValueError(
                    "Completed stages must have input files."
                )

            if not output_files:
                raise ValueError(
                    "Completed stages must have output files."
                )

        record["stages"][stage_name] = {
            "status": status,
            "inputs": input_files,
            "outputs": output_files,
            "updated_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

        self.save()

    # --------------------------------------------------
    # 9. VALIDATE PIPELINE STAGE
    # --------------------------------------------------

    def is_stage_valid(self, dataset_id, stage_name):

        record = self.get_dataset(dataset_id)

        if record is None:
            return False

        stage = record.get("stages", {}).get(stage_name)

        if not stage:
            return False

        if stage.get("status") != "COMPLETED":
            return False

        for category in ("inputs", "outputs"):

            files = stage.get(category, [])

            if not files:
                return False

            for item in files:

                path = Path(item["path"])

                if not path.exists() or not path.is_file():
                    return False

                actual_hash = self.calculate_file_hash(path)

                if actual_hash != item["sha256"]:
                    return False

        return True

    # --------------------------------------------------
    # 10. SAVE REGISTRY
    # --------------------------------------------------

    def save(self):

        self.registry_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            self.registry_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                self.registry,
                file,
                indent=4
            )

        print(
            "Registry saved:",
            self.registry_path.resolve()
        )


def verify_prepared_dataset_source(dataset_config, payload_dataset_id):
    """Verify a payload ID against current source contents using registry identity."""
    if not isinstance(payload_dataset_id, str) or not re.fullmatch(
        r"[0-9a-f]{64}", payload_dataset_id
    ):
        raise ValueError(
            "Prepared payload dataset_id is missing or is not a 64-character "
            "lowercase SHA-256 identifier."
        )

    try:
        current_identity = DatasetRegistry.identify_dataset(dataset_config)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "Prepared payload source provenance could not be verified: "
            f"the configured source is missing, unreadable, or invalid ({exc})."
        ) from exc

    if current_identity["dataset_id"] != payload_dataset_id:
        raise ValueError(
            "Prepared payload source provenance mismatch: its dataset_id does "
            "not match the current source file contents and effective dataset "
            "configuration."
        )
    return current_identity


def load_effective_dataset_config(config_path, base_dir=None):
    """Load dataset config with the path normalization used by run_pipeline."""
    config_path = Path(config_path)
    root = Path(base_dir) if base_dir is not None else config_path.resolve().parent
    with config_path.open("r", encoding="utf-8-sig") as handle:
        config = json.load(handle)
    if not isinstance(config, dict):
        raise ValueError("dataset_config.json must contain a JSON object.")

    source_path = Path(config.get("file_path", ""))
    if not source_path.is_absolute():
        config["file_path"] = str((root / source_path).resolve())

    labels_path_value = config.get("reporting_labels_file_path")
    if isinstance(labels_path_value, str) and labels_path_value.strip():
        labels_path = Path(labels_path_value)
        if not labels_path.is_absolute():
            config["reporting_labels_file_path"] = str(
                (root / labels_path).resolve()
            )

    if source_path.suffix.lower() == ".xlsx":
        config.pop("detector_id_column", None)
        config.pop("reporting_label_column", None)
        if config.get("reporting_labels_file_path") is None:
            config.pop("reporting_labels_file_path", None)
    return config
