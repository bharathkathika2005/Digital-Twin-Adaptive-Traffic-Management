"""Static suitability checks for datasets targeting the configured Geneva network."""

import math
from pathlib import Path
import xml.etree.ElementTree as ET

from traffic_group_calculator import TrafficGroupCalculator


class DatasetCompatibilityValidator:
    SUPPORTED_DATASET_EXTENSIONS = {".xlsx", ".csv"}
    REQUIRED_FIELDS = (
        "carFlows", "carSpeeds", "truckFlows", "truckSpeeds"
    )
    REQUIRED_CALIBRATOR_INPUTS = ("E_NS", "S_NE", "N_ES")
    REQUIRED_CALIBRATOR_GROUP_COUNT = 7
    CALIBRATOR_FIELDS = (
        "file", "edge", "car_calibrator", "truck_calibrator",
        "route_id", "route_edges"
    )
    FLOW_UNITS = {
        "veh/h", "veh/hr", "vehicle/hour", "vehicleperhour"
    }
    SPEED_UNITS = {"km/h", "kmh", "kph"}

    def __init__(
        self,
        dataset_config,
        network_config,
        traffic_group_config,
        simulation_config,
        project_dir=None,
    ):
        self.dataset_config = dataset_config
        self.network_config = network_config
        self.traffic_group_config = traffic_group_config
        self.simulation_config = simulation_config
        self.project_dir = Path(project_dir or Path.cwd()).resolve()
        self.errors = []
        self.warnings = []
        self._network_edge_ids = set()

    def _resolve_path(self, value):
        if not isinstance(value, str) or not value.strip():
            return None
        path = Path(value)
        if not path.is_absolute():
            path = self.project_dir / path
        return path.resolve()

    @staticmethod
    def _field_values(record):
        return dict(zip(DatasetCompatibilityValidator.REQUIRED_FIELDS, record))

    def validate_dataset(
        self, prepared_data, reporting_labels, dataset_errors=None
    ):
        stage_errors = []
        config = self.dataset_config if isinstance(self.dataset_config, dict) else {}

        for message in dataset_errors or []:
            stage_errors.append(f"DATASET REJECTED: {message}")

        source_path = self._resolve_path(config.get("file_path"))
        if source_path is None:
            stage_errors.append(
                "DATASET REJECTED: dataset_config.json must provide a non-empty file_path."
            )
        else:
            if not source_path.is_file():
                stage_errors.append(
                    f"DATASET REJECTED: Dataset file does not exist: {source_path}."
                )
            if source_path.suffix.lower() not in self.SUPPORTED_DATASET_EXTENSIONS:
                stage_errors.append(
                    "DATASET REJECTED: Unsupported file format "
                    f"{source_path.suffix or '<no extension>'}; use .xlsx or .csv."
                )
            elif source_path.suffix.lower() == ".csv":
                detector_id_column = config.get(
                    "detector_id_column", "detector_id"
                )
                if (not isinstance(detector_id_column, str)
                        or not detector_id_column.strip()):
                    stage_errors.append(
                        "DATASET REJECTED: CSV detector_id_column must be a "
                        "non-empty source column name."
                    )
                reporting_label_column = config.get(
                    "reporting_label_column", "reporting_label"
                )
                if (not isinstance(reporting_label_column, str)
                        or not reporting_label_column.strip()):
                    stage_errors.append(
                        "DATASET REJECTED: CSV reporting_label_column must be a "
                        "non-empty source column name."
                    )
                labels_path = self._resolve_path(
                    config.get("reporting_labels_file_path")
                )
                if labels_path is None:
                    stage_errors.append(
                        "DATASET REJECTED: CSV input requires an explicit "
                        "reporting_labels_file_path; detector timestamps cannot "
                        "be used as reporting labels."
                    )
                elif not labels_path.is_file():
                    stage_errors.append(
                        "DATASET REJECTED: Reporting-label CSV does not exist: "
                        f"{labels_path}."
                    )
                elif labels_path.suffix.lower() != ".csv":
                    stage_errors.append(
                        "DATASET REJECTED: reporting_labels_file_path must refer "
                        "to a .csv file."
                    )

        mapping = config.get("column_mapping")
        if mapping is None:
            mapping = {field: field for field in self.REQUIRED_FIELDS}
        if not isinstance(mapping, dict):
            stage_errors.append(
                "DATASET REJECTED: column_mapping must be an object mapping "
                "required traffic fields to source columns."
            )
        else:
            for field in self.REQUIRED_FIELDS:
                if field not in mapping:
                    stage_errors.append(
                        f"DATASET REJECTED: Missing required field {field} "
                        "in column_mapping."
                    )
                elif not isinstance(mapping[field], str) or not mapping[field].strip():
                    stage_errors.append(
                        f"DATASET REJECTED: Source column for {field} must be "
                        "a non-empty string."
                    )
            configured_columns = [
                mapping[field] for field in self.REQUIRED_FIELDS
                if isinstance(mapping.get(field), str) and mapping[field].strip()
            ]
            if len(configured_columns) != len(set(configured_columns)):
                stage_errors.append(
                    "DATASET REJECTED: column_mapping must use a distinct "
                    "source column for each required traffic field."
                )
            extra_fields = sorted(set(mapping) - set(self.REQUIRED_FIELDS))
            if extra_fields:
                stage_errors.append(
                    f"DATASET REJECTED: Unexpected standardized fields in "
                    f"column_mapping: {extra_fields}."
                )

        timestamp_column = config.get("timestamp_column")
        if not isinstance(timestamp_column, str) or not timestamp_column.strip():
            stage_errors.append(
                "DATASET REJECTED: timestamp_column must name a source timestamp field."
            )
        # ``reporting_labels`` are hourly labels from the timestamp sheet.
        # Detector records are indexed independently by the simulation's timeID.
        if not isinstance(reporting_labels, (list, tuple)) or not reporting_labels:
            stage_errors.append(
                "DATASET REJECTED: No hourly reporting labels were loaded; "
                "configure timestamp_column and provide reporting labels."
            )
        else:
            invalid_filename_chars = set('<>:"/\\|?*')
            seen_labels = set()
            for index, value in enumerate(reporting_labels):
                if not isinstance(value, str) or not value.strip():
                    stage_errors.append(
                        f"DATASET REJECTED: Reporting label at index {index} "
                        "must be a non-empty string."
                    )
                    continue
                if (any(char in invalid_filename_chars or ord(char) < 32
                        for char in value) or value in {".", ".."}):
                    stage_errors.append(
                        f"DATASET REJECTED: Reporting label at index {index} "
                        f"is not a safe report filename component: {value!r}."
                    )
                if value in seen_labels:
                    stage_errors.append(
                        f"DATASET REJECTED: Duplicate reporting label {value!r} "
                        "would overwrite an hourly report."
                    )
                seen_labels.add(value)

            simulation_config = (
                self.simulation_config
                if isinstance(self.simulation_config, dict) else {}
            )
            hours = simulation_config.get("simulation_duration_hours")
            if (isinstance(hours, bool) or not isinstance(hours, int)
                    or hours <= 0):
                stage_errors.append(
                    "DATASET REJECTED: simulation_config.simulation_duration_hours "
                    "must be a positive integer to validate reporting-label coverage."
                )
            elif len(reporting_labels) < hours:
                stage_errors.append(
                    "DATASET REJECTED: Insufficient hourly reporting labels: "
                    f"{len(reporting_labels)} loaded for {hours} configured simulation hours."
                )

        detector_mapping = config.get("detector_mapping")
        if detector_mapping is None:
            detector_mapping = {}
        if not isinstance(detector_mapping, dict):
            stage_errors.append(
                "DATASET REJECTED: detector_mapping must be an object mapping "
                "source sheet names to detector names."
            )
            detector_mapping = {}
        else:
            invalid_entries = [
                source for source, target in detector_mapping.items()
                if (not isinstance(source, str) or not source.strip()
                    or not isinstance(target, str) or not target.strip())
            ]
            if invalid_entries:
                stage_errors.append(
                    "DATASET REJECTED: Detector mapping has empty or invalid "
                    f"source/target names: {invalid_entries}."
                )
            targets = [
                target for target in detector_mapping.values()
                if isinstance(target, str) and target.strip()
            ]
            if len(targets) != len(set(targets)):
                stage_errors.append(
                    "DATASET REJECTED: detector_mapping maps multiple source "
                    "sheets to the same target detector."
                )

        if not isinstance(prepared_data, dict) or not prepared_data:
            stage_errors.append(
                "DATASET REJECTED: No standardized detector records are available."
            )
            prepared_data = {}

        record_counts = {}
        for detector, records in prepared_data.items():
            if not isinstance(detector, str) or not detector.strip():
                stage_errors.append(
                    f"DATASET REJECTED: Invalid detector name {detector!r}."
                )
                continue
            if not isinstance(records, (list, tuple)) or not records:
                stage_errors.append(
                    f"DATASET REJECTED: Detector {detector} has no records."
                )
                continue

            record_counts[detector] = len(records)
            for row_index, record in enumerate(records):
                if not isinstance(record, (list, tuple)):
                    stage_errors.append(
                        f"DATASET REJECTED: Detector {detector}, row {row_index} "
                        "is not a four-value record."
                    )
                    continue
                if len(record) != len(self.REQUIRED_FIELDS):
                    stage_errors.append(
                        f"DATASET REJECTED: Detector {detector}, row {row_index} "
                        f"has {len(record)} values; expected 4 in order "
                        "carFlows, carSpeeds, truckFlows, truckSpeeds."
                    )
                    continue

                for field, value in self._field_values(record).items():
                    if isinstance(value, bool):
                        stage_errors.append(
                            f"DATASET REJECTED: Detector {detector}, row {row_index}, "
                            f"field {field} is not numeric traffic data."
                        )
                        continue
                    try:
                        numeric_value = float(value)
                    except (TypeError, ValueError):
                        stage_errors.append(
                            f"DATASET REJECTED: Detector {detector}, row {row_index}, "
                            f"field {field} is non-numeric."
                        )
                        continue
                    if not math.isfinite(numeric_value):
                        stage_errors.append(
                            f"DATASET REJECTED: Detector {detector}, row {row_index}, "
                            f"field {field} is infinite or otherwise non-finite."
                        )
                    elif numeric_value < 0:
                        stage_errors.append(
                            f"DATASET REJECTED: Detector {detector}, row {row_index}, "
                            f"field {field} has invalid negative value {numeric_value}."
                        )

        unique_counts = set(record_counts.values())
        if len(unique_counts) > 1:
            expected_count = min(unique_counts)
            for detector, count in record_counts.items():
                if count != expected_count:
                    stage_errors.append(
                        f"DATASET REJECTED: Detector {detector} has {count} records; "
                        f"expected {expected_count} for consistent record lengths."
                    )
        for source, target in detector_mapping.items():
            if isinstance(target, str) and target.strip() and target not in prepared_data:
                stage_errors.append(
                    f"DATASET REJECTED: Configured source sheet {source!r} maps to "
                    f"{target!r}, but that detector is absent from prepared data."
                )

        self.errors.extend(stage_errors)
        return stage_errors

    def _read_xml_ids(self, path, wanted_tag):
        found = set()
        try:
            for _, element in ET.iterparse(path, events=("start",)):
                tag = element.tag.rsplit("}", 1)[-1]
                if tag == wanted_tag and element.get("id"):
                    found.add(element.get("id"))
                element.clear()
        except (ET.ParseError, OSError) as exc:
            return found, str(exc)
        return found, None

    def _network_edges(self):
        network_path = self._resolve_path(
            self.network_config.get("network_file")
            if isinstance(self.network_config, dict) else None
        )
        if network_path is None or not network_path.is_file():
            return set(), None
        return self._read_xml_ids(network_path, "edge")

    def validate_network_compatibility(self, prepared_data):
        stage_errors = []
        network = self.network_config if isinstance(self.network_config, dict) else {}
        groups_config = (
            self.traffic_group_config
            if isinstance(self.traffic_group_config, dict) else {}
        )
        prepared_names = set(prepared_data) if isinstance(prepared_data, dict) else set()

        groups = groups_config.get("traffic_groups")
        if not isinstance(groups, dict):
            stage_errors.append(
                "NETWORK COMPATIBILITY FAILED: traffic_groups must be an object."
            )
            groups = {}
        for group_name in sorted(TrafficGroupCalculator.REQUIRED_GROUPS - set(groups)):
            stage_errors.append(
                f"NETWORK COMPATIBILITY FAILED: Required traffic group {group_name} is missing."
            )
        for group_name, detectors in groups.items():
            if (not isinstance(detectors, (list, tuple)) or not detectors
                    or any(not isinstance(name, str) or not name.strip()
                           for name in detectors)):
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: Traffic group {group_name} "
                    "must contain a non-empty list of detector names."
                )
                continue
            for detector in detectors:
                if detector not in prepared_names:
                    stage_errors.append(
                        f"NETWORK COMPATIBILITY FAILED: Detector {detector} "
                        f"referenced by traffic group {group_name} is missing from "
                        "prepared data; map its source sheet in detector_mapping."
                    )

        speed_groups = groups_config.get("speed_groups")
        if not isinstance(speed_groups, dict):
            stage_errors.append(
                "NETWORK COMPATIBILITY FAILED: speed_groups must be an object."
            )
            speed_groups = {}
        for speed_name in sorted(
            TrafficGroupCalculator.REQUIRED_SPEED_GROUPS - set(speed_groups)
        ):
            stage_errors.append(
                f"NETWORK COMPATIBILITY FAILED: Required speed-reference group "
                f"{speed_name} is missing."
            )
        for speed_name, flow_name in speed_groups.items():
            if not isinstance(flow_name, str) or flow_name not in groups:
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: Speed reference {speed_name} "
                    f"points to invalid traffic group {flow_name!r}."
                )

        self._network_edge_ids, network_xml_error = self._network_edges()
        if network_xml_error:
            stage_errors.append(
                f"NETWORK COMPATIBILITY FAILED: Cannot parse configured network file: "
                f"{network_xml_error}."
            )
        elif not self._network_edge_ids:
            stage_errors.append(
                "NETWORK COMPATIBILITY FAILED: No edge IDs could be read from the "
                "configured SUMO network; calibrator edges cannot be verified."
            )

        input_mapping = network.get("calibrator_input_mapping")
        if not isinstance(input_mapping, dict):
            stage_errors.append(
                "NETWORK COMPATIBILITY FAILED: calibrator_input_mapping must be an object."
            )
            input_mapping = {}
        for key in self.REQUIRED_CALIBRATOR_INPUTS:
            if key not in input_mapping:
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: Calibrator input mapping {key} is missing."
                )
        for group_name, detectors in input_mapping.items():
            if not isinstance(detectors, (list, tuple)) or not detectors:
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: Calibrator input mapping "
                    f"{group_name} must be a non-empty detector list."
                )
                continue
            for detector in detectors:
                if not isinstance(detector, str) or not detector.strip():
                    stage_errors.append(
                        f"NETWORK COMPATIBILITY FAILED: Calibrator input mapping "
                        f"{group_name} contains an invalid detector name {detector!r}."
                    )
                elif detector not in prepared_names:
                    stage_errors.append(
                        f"NETWORK COMPATIBILITY FAILED: Detector {detector} in "
                        f"calibrator_input_mapping[{group_name!r}] is absent from "
                        "prepared data; add a detector_mapping entry or correct the mapping."
                    )

        calibrators = network.get("calibrator_groups")
        if not isinstance(calibrators, list):
            stage_errors.append(
                "NETWORK COMPATIBILITY FAILED: calibrator_groups must be a list."
            )
            calibrators = []
        if len(calibrators) != self.REQUIRED_CALIBRATOR_GROUP_COUNT:
            stage_errors.append(
                "NETWORK COMPATIBILITY FAILED: Expected 7 calibrator configurations "
                f"for this Scenario-II network; found {len(calibrators)}."
            )

        seen_ids = set()
        seen_routes = set()
        configured_additional_files = network.get("additional_files", [])
        if not isinstance(configured_additional_files, list):
            stage_errors.append(
                "NETWORK COMPATIBILITY FAILED: network_config.additional_files "
                "must be a list of file paths."
            )
            configured_additional_files = []
        additional_files = {
            value for value in configured_additional_files
            if isinstance(value, str)
        }
        for additional_index, additional_file in enumerate(configured_additional_files):
            additional_path = self._resolve_path(additional_file)
            if additional_path is None or not additional_path.is_file():
                stage_errors.append(
                    "NETWORK COMPATIBILITY FAILED: "
                    f"network_config.additional_files[{additional_index}] "
                    f"does not resolve to an existing file: {additional_file!r}."
                )
        for index, calibrator in enumerate(calibrators):
            if not isinstance(calibrator, dict):
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: calibrator_groups[{index}] "
                    "must be an object."
                )
                continue
            for field in self.CALIBRATOR_FIELDS:
                value = calibrator.get(field)
                if field == "route_edges":
                    valid = isinstance(value, list) and bool(value) and all(
                        isinstance(edge, str) and edge.strip() for edge in value
                    )
                else:
                    valid = isinstance(value, str) and bool(value.strip())
                if not valid:
                    stage_errors.append(
                        f"NETWORK COMPATIBILITY FAILED: calibrator_groups[{index}] "
                        f"has missing or invalid {field}."
                    )

            edge = calibrator.get("edge")
            if isinstance(edge, str) and edge.strip() and self._network_edge_ids:
                if edge not in self._network_edge_ids:
                    stage_errors.append(
                        "NETWORK COMPATIBILITY FAILED: "
                        f"calibrator_groups[{index}].edge references invalid network "
                        f"edge {edge!r}."
                    )

            route_edges = calibrator.get("route_edges")
            if isinstance(route_edges, list) and self._network_edge_ids:
                for edge_index, route_edge in enumerate(route_edges):
                    if (isinstance(route_edge, str) and route_edge.strip()
                            and route_edge not in self._network_edge_ids):
                        stage_errors.append(
                            "NETWORK COMPATIBILITY FAILED: "
                            f"calibrator_groups[{index}].route_edges[{edge_index}] "
                            f"references invalid network edge {route_edge!r}."
                        )

            car_id = calibrator.get("car_calibrator")
            truck_id = calibrator.get("truck_calibrator")
            route_id = calibrator.get("route_id")
            identifiers = [value for value in (car_id, truck_id) if isinstance(value, str)]
            if len(identifiers) != 2 or any(not value.strip() for value in identifiers):
                continue
            for identifier in identifiers:
                if identifier in seen_ids:
                    stage_errors.append(
                        f"NETWORK COMPATIBILITY FAILED: Duplicate calibrator ID {identifier}."
                    )
                seen_ids.add(identifier)
            if isinstance(route_id, str) and route_id.strip():
                if route_id in seen_routes:
                    stage_errors.append(
                        f"NETWORK COMPATIBILITY FAILED: Duplicate calibrator route ID {route_id}."
                    )
                seen_routes.add(route_id)

            file_value = calibrator.get("file")
            calibrator_path = self._resolve_path(file_value)
            if calibrator_path is None or not calibrator_path.is_file():
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: Calibrator file {file_value!r} "
                    "does not exist."
                )
                continue
            if file_value not in additional_files:
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: Calibrator file {file_value!r} "
                    "is not listed in network_config.additional_files."
                )

            calibrator_ids, xml_error = self._read_xml_ids(calibrator_path, "calibrator")
            route_ids, route_error = self._read_xml_ids(calibrator_path, "route")
            if xml_error or route_error:
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: Cannot parse calibrator file "
                    f"{file_value!r}: {xml_error or route_error}."
                )
                continue
            for identifier in identifiers:
                if identifier not in calibrator_ids:
                    stage_errors.append(
                        f"NETWORK COMPATIBILITY FAILED: Calibrator ID {identifier} "
                        f"is not defined in {file_value}."
                    )
            if isinstance(route_id, str) and route_id not in route_ids:
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: Route ID {route_id} is not "
                    f"defined in {file_value}."
                )

        for config_key in ("network_file", "sumocfg"):
            configured_path = self._resolve_path(network.get(config_key))
            if configured_path is None or not configured_path.is_file():
                stage_errors.append(
                    f"NETWORK COMPATIBILITY FAILED: network_config.{config_key} "
                    "does not resolve to an existing file."
                )

        self.errors.extend(stage_errors)
        return stage_errors

    def validate_model_compatibility(self, prepared_data):
        stage_errors = []
        simulation = self.simulation_config if isinstance(self.simulation_config, dict) else {}
        dataset = self.dataset_config if isinstance(self.dataset_config, dict) else {}

        speed_unit = dataset.get("speed_unit")
        normalized_speed_unit = (
            speed_unit.strip().lower().replace(" ", "")
            if isinstance(speed_unit, str) else ""
        )
        if normalized_speed_unit not in self.SPEED_UNITS:
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: dataset_config.json must declare "
                "speed_unit as km/h; the calibrator conversion assumes source speeds "
                "are km/h before dividing by 3.6."
            )

        flow_unit = dataset.get("flow_unit")
        normalized_flow_unit = (
            flow_unit.strip().lower().replace(" ", "")
            if isinstance(flow_unit, str) else ""
        )
        normalized_flow_unit = normalized_flow_unit.replace("vehicles", "vehicle")
        if normalized_flow_unit not in self.FLOW_UNITS:
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: dataset_config.json must declare "
                "flow_unit as vehicles/hour; calibrated flows are passed through "
                "without a unit conversion."
            )

        vsl = simulation.get("vsl")
        if not isinstance(vsl, dict):
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: simulation_config.vsl must define "
                "the configured VSL state source and actions."
            )
            vsl = {}
        control_edge = vsl.get("control_edge")
        if not isinstance(control_edge, str) or not control_edge.strip():
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: VSL control_edge is missing."
            )
        elif self._network_edge_ids and control_edge not in self._network_edge_ids:
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: VSL control edge "
                f"{control_edge} is not present in the configured network file."
            )
        elif not self._network_edge_ids:
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: Cannot verify the VSL control edge "
                "against the configured network file."
            )

        state_config = simulation.get("state")
        if not isinstance(state_config, dict):
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: simulation_config.state must define "
                "positive vehicle-count and speed normalization values."
            )
            state_config = {}
        for key in ("vehicle_count_normalization", "speed_normalization"):
            value = state_config.get(key)
            try:
                valid = not isinstance(value, bool) and math.isfinite(float(value)) and float(value) > 0
            except (TypeError, ValueError):
                valid = False
            if not valid:
                stage_errors.append(
                    f"MODEL COMPATIBILITY FAILED: state.{key} must be a positive finite number."
                )

        actions = vsl.get("actions")
        if not isinstance(actions, list) or not actions:
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: vsl.actions must be a non-empty list."
            )
        else:
            for index, action in enumerate(actions):
                try:
                    valid_action = (
                        not isinstance(action, bool)
                        and math.isfinite(float(action))
                        and float(action) > 0
                    )
                except (TypeError, ValueError):
                    valid_action = False
                if not valid_action:
                    stage_errors.append(
                        f"MODEL COMPATIBILITY FAILED: VSL action at index {index} "
                        "must be a positive finite speed."
                    )

        if not isinstance(simulation.get("original_dqn"), dict):
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: original_dqn configuration is missing."
            )

        if not isinstance(prepared_data, dict) or not prepared_data:
            stage_errors.append(
                "MODEL COMPATIBILITY FAILED: Dataset records cannot supply the "
                "configured traffic-group flow and speed calculations."
            )
        else:
            groups_config = (
                self.traffic_group_config
                if isinstance(self.traffic_group_config, dict) else {}
            )
            groups = groups_config.get("traffic_groups")
            speed_groups = groups_config.get("speed_groups")
            if isinstance(groups, dict) and isinstance(speed_groups, dict):
                calculator = TrafficGroupCalculator.__new__(TrafficGroupCalculator)
                calculator.GROUPS = groups
                calculator.SPEED_GROUPS = speed_groups
                # calculate() emits one flow result per GROUPS key and one
                # speed result per SPEED_GROUPS key.
                expected_outputs = set(groups) | set(speed_groups)
                row_counts = [
                    len(records) for records in prepared_data.values()
                    if isinstance(records, (list, tuple))
                ]
                try:
                    for row_index in range(min(row_counts, default=0)):
                        results = calculator.calculate(prepared_data, row_index)
                        if not isinstance(results, dict):
                            raise ValueError(
                                "TrafficGroupCalculator.calculate() must return a "
                                f"dictionary; received {type(results).__name__} at row {row_index}."
                            )
                        if not results:
                            stage_errors.append(
                                "MODEL COMPATIBILITY FAILED: TrafficGroupCalculator "
                                f"returned empty output at row {row_index}."
                            )
                            break

                        missing_outputs = expected_outputs - set(results)
                        if missing_outputs:
                            stage_errors.append(
                                "MODEL COMPATIBILITY FAILED: TrafficGroupCalculator "
                                f"omitted expected output(s) {sorted(missing_outputs)} "
                                f"at row {row_index}."
                            )
                            break

                        invalid_output = None
                        for output_name, value in results.items():
                            try:
                                valid_value = (
                                    not isinstance(value, bool)
                                    and math.isfinite(float(value))
                                )
                            except (TypeError, ValueError, OverflowError):
                                valid_value = False
                            if not valid_value:
                                invalid_output = output_name
                                break
                        if invalid_output is not None:
                            stage_errors.append(
                                "MODEL COMPATIBILITY FAILED: TrafficGroupCalculator "
                                f"output {invalid_output!r} is non-numeric or non-finite "
                                f"at row {row_index}."
                            )
                            break
                except (IndexError, KeyError, TypeError, ValueError) as exc:
                    stage_errors.append(
                        "MODEL COMPATIBILITY FAILED: Required vehicle-flow and "
                        f"average-speed traffic inputs cannot be constructed: {exc}."
                    )

        self.warnings.extend([
            "The DQN state has two values: vehicle count and average speed. "
            "The script obtains both from live SUMO observations at the configured "
            "VSL edge; they are not supplied by workbook columns.",
            "Static compatibility checks do not run SUMO, verify live TraCI "
            "samples, or evaluate DQN performance."
        ])
        self.errors.extend(stage_errors)
        return stage_errors

    def validate(
        self, prepared_data, reporting_labels, dataset_errors=None,
        configuration_errors=None
    ):
        self.errors = []
        self.warnings = []
        self._network_edge_ids = set()

        for message in configuration_errors or []:
            self.errors.append(f"CONFIGURATION REJECTED: {message}")

        start = len(self.errors)
        self.validate_dataset(prepared_data, reporting_labels, dataset_errors)
        dataset_status = "FAILED" if len(self.errors) > start else "PASSED"

        start = len(self.errors)
        self.validate_network_compatibility(prepared_data)
        network_status = "FAILED" if len(self.errors) > start else "PASSED"

        start = len(self.errors)
        self.validate_model_compatibility(prepared_data)
        model_status = "FAILED" if len(self.errors) > start else "PASSED"

        # Preserve order while avoiding duplicate messages from the loader and validator.
        self.errors = list(dict.fromkeys(self.errors))
        can_proceed = not self.errors
        return {
            "overall_status": "ACCEPTED" if can_proceed else "REJECTED",
            "dataset_status": dataset_status,
            "network_status": network_status,
            "model_status": model_status,
            "errors": list(self.errors),
            "warnings": list(dict.fromkeys(self.warnings)),
            "suggested_corrections": self._suggested_corrections(self.errors),
            "can_proceed": can_proceed,
        }

    @staticmethod
    def _suggested_corrections(errors):
        suggestions = []
        for error in errors:
            if "simulation_config.json:" in error or "network_config.json:" in error or "traffic_group_config.json:" in error:
                suggestions.append(
                    "Correct the named JSON configuration file and rerun the "
                    "validation stage before attempting simulation."
                )
            elif "Dataset file does not exist" in error or "Unsupported file format" in error:
                suggestions.append(
                    "Set file_path to an existing supported Excel or CSV dataset."
                )
            elif "speed_unit" in error:
                suggestions.append(
                    "Declare the dataset's actual speed unit in dataset_config.json; "
                    "use km/h only if confirmed from the source data."
                )
            elif "flow_unit" in error:
                suggestions.append(
                    "Declare the dataset's actual flow unit in dataset_config.json; "
                    "do not convert or relabel values without confirming the source unit."
                )
            elif "missing from prepared data" in error or "absent from prepared data" in error:
                suggestions.append(
                    "Add a detector_mapping entry for the real source sheet or correct "
                    "the configured network detector reference."
                )
            elif "timestamp" in error.lower():
                suggestions.append(
                    "Set timestamp_column to the source reporting-label field and provide "
                    "enough valid hourly labels for the configured simulation duration; "
                    "reporting-label count is independent of detector-record count."
                )
            elif (
                "column_mapping" in error or "required field" in error
                or "source columns" in error
            ):
                suggestions.append(
                    "Map each required standardized field to its actual source column."
                )
            elif "non-numeric" in error or "negative value" in error or "non-finite" in error:
                suggestions.append(
                    "Correct the identified detector and row in the source data; "
                    "the validator does not substitute traffic values."
                )
            elif "NETWORK COMPATIBILITY FAILED" in error:
                suggestions.append(
                    "Correct the named Geneva network or traffic-group reference, "
                    "or map the real source sheet to the required detector name."
                )
        return list(dict.fromkeys(suggestions))
