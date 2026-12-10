
import json
import math
from pathlib import Path
import pandas as pd


class GenericDatasetManager:

    SUPPORTED_EXTENSIONS = {".xlsx", ".csv"}

    REQUIRED_FIELDS = [
        "carFlows",
        "carSpeeds",
        "truckFlows",
        "truckSpeeds"
    ]

    def __init__(self):
        self.timestamps = []

    def load_dataset(
        self,
        file_path,
        column_mapping=None,
        timestamp_column="timestamp",
        detector_mapping=None,
        collect_errors=False,
        detector_id_column="detector_id",
        reporting_labels_file_path=None,
        reporting_label_column="reporting_label",
        required_detector_ids=None,
    ):
        path = Path(file_path)

        if not path.exists():
            message = f"Dataset file does not exist: {path}"
            if collect_errors:
                self.timestamps = []
                return {}, [], [message]
            raise FileNotFoundError(path)

        mapping = column_mapping
        if mapping is None:
            mapping = {field: field for field in self.REQUIRED_FIELDS}

        if not isinstance(mapping, dict):
            message = "Column mapping must be a dictionary."
            if collect_errors:
                self.timestamps = []
                return {}, [], [message]
            raise ValueError(message)

        config_errors = []
        if set(mapping.keys()) != set(self.REQUIRED_FIELDS):
            missing_fields = sorted(set(self.REQUIRED_FIELDS) - set(mapping))
            extra_fields = sorted(set(mapping) - set(self.REQUIRED_FIELDS))
            if missing_fields:
                config_errors.append(
                    f"Column mapping is missing required fields: {missing_fields}."
                )
            if extra_fields:
                config_errors.append(
                    f"Column mapping contains unexpected fields: {extra_fields}."
                )

        source_columns = [mapping.get(field) for field in self.REQUIRED_FIELDS]

        invalid_columns = [
            field for field, column in zip(self.REQUIRED_FIELDS, source_columns)
            if column is not None
            and (not isinstance(column, str) or not column.strip())
        ]
        if invalid_columns:
            config_errors.append(
                "Source column names must be non-empty strings for fields: "
                f"{invalid_columns}."
            )

        valid_source_columns = [
            column for column in source_columns
            if isinstance(column, str) and column.strip()
        ]
        if len(set(valid_source_columns)) != len(valid_source_columns):
            config_errors.append("Source columns must be unique.")

        if config_errors:
            if collect_errors:
                self.timestamps = []
                return {}, [], config_errors
            raise ValueError(" ".join(config_errors))

        if detector_mapping is None:
            detector_mapping = {}
        if not isinstance(detector_mapping, dict):
            message = "Detector mapping must be a dictionary."
            if collect_errors:
                self.timestamps = []
                return {}, [], [message]
            raise ValueError(message)

        detector_mapping_errors = []
        invalid_targets = [
            source for source, target in detector_mapping.items()
            if (not isinstance(source, str) or not source.strip()
                or not isinstance(target, str) or not target.strip())
        ]
        if invalid_targets:
            detector_mapping_errors.append(
                "Detector mapping source and target names must be "
                f"non-empty strings: {invalid_targets}."
            )

        valid_targets = [
            target for target in detector_mapping.values()
            if isinstance(target, str) and target.strip()
        ]
        if len(set(valid_targets)) != len(valid_targets):
            detector_mapping_errors.append(
                "Detector mapping contains duplicate target names."
            )
        if detector_mapping_errors:
            if collect_errors:
                self.timestamps = []
                return {}, [], detector_mapping_errors
            raise ValueError(" ".join(detector_mapping_errors))

        if not isinstance(timestamp_column, str) or not timestamp_column.strip():
            message = "Timestamp column must be a non-empty string."
            if collect_errors:
                self.timestamps = []
                return {}, [], [message]
            raise ValueError(message)

        if path.suffix.lower() == ".csv":
            try:
                standardized_data, reporting_labels, csv_errors = (
                    self._load_long_format_csv(
                        path=path,
                        source_columns=source_columns,
                        detector_mapping=detector_mapping,
                        timestamp_column=timestamp_column,
                        detector_id_column=detector_id_column,
                        reporting_labels_file_path=reporting_labels_file_path,
                        reporting_label_column=reporting_label_column,
                        required_detector_ids=required_detector_ids,
                    )
                )
            except (OSError, pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
                standardized_data, reporting_labels = {}, []
                csv_errors = [f"Could not read CSV dataset: {exc}"]

            self.timestamps = reporting_labels
            if collect_errors:
                return standardized_data, reporting_labels, csv_errors
            if csv_errors:
                raise ValueError("\n".join(csv_errors))
            return standardized_data

        try:
            if path.suffix.lower() == ".xlsx":
                sheets = pd.read_excel(path, sheet_name=None)
            else:
                message = "Only Excel and CSV are supported."
                if collect_errors:
                    self.timestamps = []
                    return {}, [], [message]
                raise ValueError(message)
        except Exception as exc:
            if collect_errors:
                self.timestamps = []
                return {}, [], [f"Could not read dataset file {path}: {exc}"]
            raise

        standardized_data = {}
        sheets_missing_columns = {}
        errors = []
        self.timestamps = []
        timestamps_seen = False

        for name, df in sheets.items():
            df.columns = [str(col).strip() for col in df.columns]

            if timestamp_column in df.columns:
                sheet_timestamps = (
                    df[timestamp_column].dropna().astype(str).tolist()
                )
                if timestamps_seen and sheet_timestamps != self.timestamps:
                    errors.append(
                        f"Inconsistent timestamp values in sheet {name!r}."
                    )
                elif not timestamps_seen:
                    self.timestamps = sheet_timestamps
                    timestamps_seen = True

            missing_columns = [
                column for column in source_columns
                if column not in df.columns
            ]
            if missing_columns:
                sheets_missing_columns[name] = missing_columns
                if name in detector_mapping or any(
                    column in df.columns for column in source_columns
                ):
                    errors.append(
                        f"Sheet {name!r} is configured as a detector but is "
                        "missing required source columns: "
                        f"{missing_columns}."
                    )
                continue

            data = df[source_columns].copy()
            data.columns = self.REQUIRED_FIELDS

            if data.empty:
                errors.append(f"Detector sheet {name!r} contains no records.")
                continue

            sheet_errors = []
            converted_columns = {}
            for field, source_column in zip(self.REQUIRED_FIELDS, source_columns):
                original_values = data[field].copy()
                converted = pd.to_numeric(original_values, errors="coerce")
                converted_columns[field] = converted

                for row_index, (original, value) in enumerate(
                    zip(original_values.tolist(), converted.tolist())
                ):
                    if pd.isna(original):
                        sheet_errors.append(
                            f"Sheet {name!r}, row {row_index}: missing value "
                            f"for {field}."
                        )
                        continue
                    if pd.isna(value):
                        sheet_errors.append(
                            f"Sheet {name!r}, row {row_index}: non-numeric "
                            f"value for {field}."
                        )
                        continue
                    numeric_value = float(value)
                    if not math.isfinite(numeric_value):
                        sheet_errors.append(
                            f"Sheet {name!r}, row {row_index}: infinite or "
                            f"invalid value for {field}."
                        )
                    elif numeric_value < 0:
                        sheet_errors.append(
                            f"Sheet {name!r}, row {row_index}: negative value "
                            f"for {field}."
                        )

            if sheet_errors:
                errors.extend(sheet_errors)
                continue

            for field, values in converted_columns.items():
                data[field] = values

            target_name = detector_mapping.get(name, name)

            if target_name in standardized_data:
                errors.append(f"Duplicate detector target: {target_name!r}.")
                continue

            standardized_data[target_name] = data.values.tolist()

        if not standardized_data:
            errors.append(
                "No valid traffic detector sheets found. Required source "
                f"columns: {source_columns}. Missing by sheet: "
                f"{sheets_missing_columns}."
            )

        record_lengths = {
            detector: len(records)
            for detector, records in standardized_data.items()
        }
        distinct_lengths = set(record_lengths.values())
        if len(distinct_lengths) > 1:
            expected_length = min(distinct_lengths)
            for detector, length in record_lengths.items():
                if length != expected_length:
                    errors.append(
                        f"Detector {detector!r} has {length} records; "
                        f"expected {expected_length} for consistent lengths."
                    )

        if collect_errors:
            return standardized_data, self.timestamps, errors
        if errors:
            raise ValueError("\n".join(errors))

        print("Dataset loaded successfully.")
        print("Number of detectors:", len(standardized_data))
        print("Number of timestamps:", len(self.timestamps))

        return standardized_data

    def _load_long_format_csv(
        self,
        *,
        path,
        source_columns,
        detector_mapping,
        timestamp_column,
        detector_id_column,
        reporting_labels_file_path,
        reporting_label_column,
        required_detector_ids,
    ):
        errors = []
        labels = []

        if not isinstance(detector_id_column, str) or not detector_id_column.strip():
            errors.append("CSV detector_id_column must be a non-empty string.")
        if (not isinstance(reporting_label_column, str)
                or not reporting_label_column.strip()):
            errors.append(
                "CSV reporting_label_column must be a non-empty string."
            )
        if not isinstance(reporting_labels_file_path, (str, Path)) or not str(
            reporting_labels_file_path
        ).strip():
            errors.append(
                "CSV input requires an explicit reporting_labels_file_path; "
                "detector timestamps are not reporting labels."
            )

        required = set()
        if required_detector_ids is not None and not isinstance(
            required_detector_ids, (list, tuple, set, frozenset)
        ):
            errors.append(
                "CSV required_detector_ids must be a list, tuple, or set of "
                "configured detector names."
            )
        elif required_detector_ids is not None:
            required = {
                value for value in required_detector_ids
                if isinstance(value, str) and value.strip()
            }
        if not required:
            errors.append(
                "CSV input requires configured required_detector_ids so unknown "
                "and missing Geneva detectors can be validated."
            )

        try:
            traffic = pd.read_csv(path, dtype=str, keep_default_na=False)
        except pd.errors.EmptyDataError:
            return {}, [], errors + [f"Traffic CSV is empty: {path}"]
        traffic.columns = [str(column).strip() for column in traffic.columns]
        if traffic.empty:
            errors.append(f"Traffic CSV contains no data rows: {path}.")

        traffic_required_columns = [
            timestamp_column, detector_id_column, *source_columns
        ]
        if len(traffic_required_columns) != len(set(traffic_required_columns)):
            errors.append(
                "CSV timestamp, detector ID, and measurement source columns "
                "must be distinct."
            )
        missing_columns = [
            column for column in traffic_required_columns
            if column not in traffic.columns
        ]
        if missing_columns:
            errors.append(
                f"Traffic CSV is missing required column(s): {missing_columns}."
            )

        labels_path = None
        if isinstance(reporting_labels_file_path, (str, Path)) and str(
            reporting_labels_file_path
        ).strip():
            labels_path = Path(reporting_labels_file_path)
            if labels_path.suffix.lower() != ".csv":
                errors.append(
                    "reporting_labels_file_path must refer to a .csv file."
                )
            elif not labels_path.is_file():
                errors.append(
                    f"Reporting-label CSV does not exist: {labels_path}."
                )
            else:
                try:
                    label_frame = pd.read_csv(
                        labels_path, dtype=str, keep_default_na=False
                    )
                except pd.errors.EmptyDataError:
                    errors.append(f"Reporting-label CSV is empty: {labels_path}.")
                    label_frame = pd.DataFrame()
                label_frame.columns = [
                    str(column).strip() for column in label_frame.columns
                ]
                if reporting_label_column not in label_frame.columns:
                    errors.append(
                        "Reporting-label CSV is missing required column "
                        f"{reporting_label_column!r}."
                    )
                elif label_frame.empty:
                    errors.append(
                        f"Reporting-label CSV contains no labels: {labels_path}."
                    )
                else:
                    for index, value in enumerate(
                        label_frame[reporting_label_column].tolist()
                    ):
                        if pd.isna(value) or not str(value).strip():
                            errors.append(
                                f"Reporting label at row {index} is empty."
                            )
                            continue
                        labels.append(str(value))
                    if len(labels) != len(set(labels)):
                        errors.append(
                            "Reporting-label CSV contains duplicate reporting labels."
                        )

        # A missing required traffic column prevents safe row interpretation.
        if missing_columns or traffic.empty or not required:
            return {}, labels, errors

        records_by_detector = {}
        timestamps_by_detector = {}
        source_by_target = {}
        seen_pairs = set()
        detectors_at_timestamp = {}
        expected_ids = required

        for row_index, row in traffic.iterrows():
            raw_detector = row[detector_id_column]
            if pd.isna(raw_detector) or not str(raw_detector).strip():
                errors.append(f"Traffic CSV row {row_index + 2}: detector ID is empty.")
                continue
            source_detector = str(raw_detector).strip()
            detector = detector_mapping.get(source_detector, source_detector)
            if detector not in expected_ids:
                errors.append(
                    f"Traffic CSV row {row_index + 2}: unknown detector ID "
                    f"{source_detector!r} (mapped to {detector!r})."
                )
                continue

            prior_source = source_by_target.setdefault(detector, source_detector)
            if prior_source != source_detector:
                errors.append(
                    f"Multiple source detector IDs {prior_source!r} and "
                    f"{source_detector!r} map to {detector!r}."
                )
                continue

            raw_timestamp = row[timestamp_column]
            if pd.isna(raw_timestamp) or not str(raw_timestamp).strip():
                errors.append(f"Traffic CSV row {row_index + 2}: timestamp is empty.")
                continue
            timestamp = str(raw_timestamp).strip()
            pair = (detector, timestamp)
            if pair in seen_pairs:
                errors.append(
                    f"Duplicate detector/timestamp combination: {detector!r}, "
                    f"{timestamp!r}."
                )
                continue
            seen_pairs.add(pair)

            values = []
            row_has_invalid_measurement = False
            for field, source_column in zip(self.REQUIRED_FIELDS, source_columns):
                original = row[source_column]
                if pd.isna(original) or (
                    isinstance(original, str) and not original.strip()
                ):
                    errors.append(
                        f"Traffic CSV row {row_index + 2}: missing measurement "
                        f"for {field}."
                    )
                    row_has_invalid_measurement = True
                    continue
                converted = pd.to_numeric(original, errors="coerce")
                if pd.isna(converted):
                    if str(original).strip().lower() in {
                        "nan", "+nan", "-nan"
                    }:
                        errors.append(
                            f"Traffic CSV row {row_index + 2}: non-finite "
                            f"measurement for {field}."
                        )
                    else:
                        errors.append(
                            f"Traffic CSV row {row_index + 2}: nonnumeric "
                            f"measurement for {field}."
                        )
                    row_has_invalid_measurement = True
                    continue
                numeric = float(converted)
                if not math.isfinite(numeric):
                    errors.append(
                        f"Traffic CSV row {row_index + 2}: non-finite measurement "
                        f"for {field}."
                    )
                    row_has_invalid_measurement = True
                elif numeric < 0:
                    errors.append(
                        f"Traffic CSV row {row_index + 2}: negative measurement "
                        f"for {field}."
                    )
                    row_has_invalid_measurement = True
                else:
                    values.append(numeric)
            if row_has_invalid_measurement:
                continue

            records_by_detector.setdefault(detector, []).append(values)
            timestamps_by_detector.setdefault(detector, []).append(timestamp)
            detectors_at_timestamp.setdefault(timestamp, set()).add(detector)

        missing_detectors = sorted(expected_ids - set(records_by_detector))
        if missing_detectors:
            errors.append(
                f"Traffic CSV is missing required detector records: {missing_detectors}."
            )

        for timestamp, present in detectors_at_timestamp.items():
            absent = sorted(expected_ids - present)
            if absent:
                errors.append(
                    f"Traffic CSV timestamp {timestamp!r} is missing detector "
                    f"record(s): {absent}."
                )

        sequences = list(timestamps_by_detector.items())
        if sequences:
            reference_detector, reference_timestamps = sequences[0]
            reference_set = set(reference_timestamps)
            for detector, detector_timestamps in sequences[1:]:
                if detector_timestamps != reference_timestamps:
                    if set(detector_timestamps) != reference_set:
                        errors.append(
                            f"Detector {detector!r} has an inconsistent timestamp "
                            f"set compared with {reference_detector!r}."
                        )
                    else:
                        errors.append(
                            f"Detector {detector!r} has a different source timestamp "
                            f"order compared with {reference_detector!r}."
                        )

        counts = {name: len(records) for name, records in records_by_detector.items()}
        if len(set(counts.values())) > 1:
            errors.append(f"Detector record counts are unequal: {counts}.")

        return records_by_detector, labels, errors

    def load_from_config(self, config_path, required_detector_ids=None):
        with open(config_path, "r") as file:
            config = json.load(file)

        return self.load_dataset(
            file_path=config["file_path"],
            column_mapping=config.get("column_mapping"),
            timestamp_column=config.get("timestamp_column", "timestamp"),
            detector_mapping=config.get("detector_mapping"),
            detector_id_column=config.get("detector_id_column", "detector_id"),
            reporting_labels_file_path=config.get(
                "reporting_labels_file_path"
            ),
            reporting_label_column=config.get(
                "reporting_label_column", "reporting_label"
            ),
            required_detector_ids=(
                required_detector_ids
                if required_detector_ids is not None
                else config.get("required_detector_ids")
            ),
        )
