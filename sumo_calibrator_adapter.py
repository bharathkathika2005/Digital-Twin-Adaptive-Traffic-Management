"""Geneva Scenario-II prepared-data updates for configured SUMO calibrators.

The shared evaluation assembler wires this adapter's ``update`` method into
the engine's calibrator callback. Updates use an explicit, session-owned
TraCI connection supplied by the engine.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
import xml.etree.ElementTree as ET

from evaluation_dataset_clock import EvaluationDatasetClock
from shared_sumo_evaluation_engine import CalibratorInterval


KMH_TO_MPS = 3.6
SPEED_AVERAGE_EPSILON = 0.001
RAMP_FLOW_KEYS = ("N_ES_ramp", "ES_N_ramp", "x15_E_ramp", "x16_N_ramp")
EXPECTED_TRAFFIC_OUTPUTS = frozenset(
    [f"q{index}" for index in range(1, 7)]
    + [
        "v_E_ref", "v_E_ref_in", "v_N_ref", "v_N_ref_in",
        "v_S_ref", "v_S_ref_in",
    ]
)

# These values identify the existing Geneva Scenario-II network contract.
# Runtime calibrator IDs, edges, routes and XML definitions are still read from
# network_config and checked against this contract before use.
EXPECTED_CALIBRATOR_MAPPING = (
    ("E_NS", "E_NS4", "caliCar1_E_NS5_0", "caliTruck1_E_NS5_0", "route_cali_E_NS5"),
    ("S_NE", "S_NE11", "caliCar1_S_NE11_0", "caliTruck1_S_NE11_0", "route_cali_S_NE11"),
    ("N_ES", "N_ES147", "caliCar1_N_ES147_0", "caliTruck1_N_ES147_0", "route_cali_N_ES147"),
    ("N_ES_ramp", "N_ES152_onramp1", "caliCar1_N_ES_onRamp1", "caliTruck1_N_ES_onRamp1", "route_cali_N_ES152_onRamp1"),
    ("ES_N_ramp", "ES_N56_onramp1", "caliCar1_ES_N_onRamp1", "caliTruck1_ES_N_onRamp1", "route_cali_ES_N56_onRamp1"),
    ("x15_E_ramp", "E11", "caliCar1_x15_E_onRamp", "caliTruck1_x15_E_onRamp", "route_cali_x15_E_onRamp"),
    ("x16_N_ramp", "E10", "caliCar1_x16_N_onRamp", "caliTruck1_x16_N_onRamp", "route_cali_x16_N_onRamp"),
)


class CalibratorAdapterError(ValueError):
    """Raised for invalid dataset rows, mappings, or interval coordinates."""


class PartialCalibratorUpdateError(RuntimeError):
    """Raised when TraCI fails partway through the 14-update interval batch."""


@dataclass(frozen=True)
class CalibratorDefinition:
    key: str
    edge: str
    car_id: str
    truck_id: str
    route_id: str
    traffic_group: str | None
    ramp_flow_key: str | None
    nominal_truck_speed_mps: float
    nominal_car_speed_mps: float = 27.78


@dataclass(frozen=True)
class CalibratorFlow:
    calibrator_id: str
    begin_seconds: float
    end_seconds: float
    flow_per_hour: float
    speed_mps: float
    vehicle_type: str
    route_id: str
    group_key: str


RampFlowProvider = Callable[
    [Mapping[str, float], int, int], Mapping[str, Real]
]


def _finite_nonnegative(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise CalibratorAdapterError(f"{label} must be a numeric value.")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0:
        raise CalibratorAdapterError(
            f"{label} must be finite and nonnegative; found {value!r}."
        )
    return numeric


def _record_for(
    prepared_data: Mapping[str, Sequence[Sequence[Real]]],
    detector_id: str,
    demand_row_index: int,
) -> tuple[float, float, float, float]:
    if detector_id not in prepared_data:
        raise CalibratorAdapterError(
            f"Calibrator input detector {detector_id!r} is missing from prepared data."
        )
    records = prepared_data[detector_id]
    try:
        if not 0 <= demand_row_index < len(records):
            raise IndexError
        record = records[demand_row_index]
    except (TypeError, IndexError) as exc:
        raise CalibratorAdapterError(
            f"Prepared record {demand_row_index} is unavailable for detector "
            f"{detector_id!r}."
        ) from exc
    if isinstance(record, (str, bytes)) or not isinstance(record, Sequence) or len(record) != 4:
        raise CalibratorAdapterError(
            f"Prepared record {demand_row_index} for detector {detector_id!r} "
            "must contain [car flow, car speed, truck flow, truck speed]."
        )
    return tuple(
        _finite_nonnegative(value, f"{detector_id}[{demand_row_index}][{index}]")
        for index, value in enumerate(record)
    )


def calculate_vehicle_class_inputs(
    prepared_data: Mapping[str, Sequence[Sequence[Real]]],
    detector_ids: Sequence[str],
    demand_row_index: int,
) -> tuple[float, float, float, float]:
    """Preserve the legacy detector summation and positive-speed averaging."""
    if isinstance(demand_row_index, bool) or not isinstance(demand_row_index, int):
        raise CalibratorAdapterError("demand_row_index must be an integer.")
    if demand_row_index < 0:
        raise CalibratorAdapterError("demand_row_index cannot be negative.")
    if not detector_ids:
        raise CalibratorAdapterError("A calibrator input detector list cannot be empty.")

    records = [
        _record_for(prepared_data, detector_id, demand_row_index)
        for detector_id in detector_ids
    ]
    car_flow = sum(record[0] for record in records)
    truck_flow = sum(record[2] for record in records)
    car_speeds = [record[1] / KMH_TO_MPS for record in records]
    truck_speeds = [record[3] / KMH_TO_MPS for record in records]
    car_denominator = SPEED_AVERAGE_EPSILON + sum(speed > 0 for speed in car_speeds)
    truck_denominator = SPEED_AVERAGE_EPSILON + sum(speed > 0 for speed in truck_speeds)
    car_speed_mps = sum(car_speeds) / car_denominator
    truck_speed_mps = sum(truck_speeds) / truck_denominator
    return (
        _finite_nonnegative(car_flow, "summed car flow"),
        _finite_nonnegative(car_speed_mps, "averaged car speed"),
        _finite_nonnegative(truck_flow, "summed truck flow"),
        _finite_nonnegative(truck_speed_mps, "averaged truck speed"),
    )


class GenevaCalibratorAdapter:
    """Build and apply all 14 configured calibrator updates for one interval."""

    def __init__(
        self,
        *,
        network_config: Mapping[str, Any],
        simulation_config: Mapping[str, Any],
        traffic_group_calculator: Any,
        ramp_flow_provider: RampFlowProvider,
        dataset_clock: EvaluationDatasetClock | None = None,
        project_root: str | Path | None = None,
    ) -> None:
        if not isinstance(network_config, Mapping):
            raise CalibratorAdapterError("network_config must be a mapping.")
        if not isinstance(simulation_config, Mapping):
            raise CalibratorAdapterError("simulation_config must be a mapping.")
        if not callable(getattr(traffic_group_calculator, "calculate", None)):
            raise CalibratorAdapterError(
                "traffic_group_calculator must provide calculate(prepared_data, row)."
            )
        if not callable(ramp_flow_provider):
            raise CalibratorAdapterError(
                "ramp_flow_provider is required; ramp flows must not be fabricated."
            )

        vehicle_types = network_config.get("vehicle_types")
        if vehicle_types != ["vtype_car1", "vtype_truck1"]:
            raise CalibratorAdapterError(
                "Scenario-II vehicle_types must be ordered as "
                "['vtype_car1', 'vtype_truck1']."
            )
        self.car_vehicle_type, self.truck_vehicle_type = vehicle_types
        self.default_ramp_speed_mps = _finite_nonnegative(
            simulation_config.get("calibrator_default_speed_mps"),
            "simulation_config.calibrator_default_speed_mps",
        )
        if self.default_ramp_speed_mps <= 0:
            raise CalibratorAdapterError(
                "calibrator_default_speed_mps must be greater than zero."
            )
        decision_interval = simulation_config.get("decision_interval_seconds")
        if decision_interval != 60:
            raise CalibratorAdapterError(
                "Scenario-II calibrator decision interval must be exactly 60 seconds."
            )

        self.dataset_clock = dataset_clock or EvaluationDatasetClock()
        self.traffic_group_calculator = traffic_group_calculator
        self.ramp_flow_provider = ramp_flow_provider
        self.project_root = Path(project_root or Path(__file__).resolve().parent).resolve()
        self.input_mapping = self._validate_input_mapping(
            network_config.get("calibrator_input_mapping")
        )
        self.definitions = self._load_definitions(network_config.get("calibrator_groups"))

        self._active_connection: Any | None = None
        self._last_local_end: float | None = None
        self._failed_connection: Any | None = None

    @staticmethod
    def _validate_input_mapping(raw_mapping: Any) -> dict[str, tuple[str, ...]]:
        expected_keys = {"E_NS", "S_NE", "N_ES"}
        if not isinstance(raw_mapping, Mapping) or set(raw_mapping) != expected_keys:
            raise CalibratorAdapterError(
                "calibrator_input_mapping must define exactly E_NS, S_NE, and N_ES."
            )
        result: dict[str, tuple[str, ...]] = {}
        expected_detectors = {
            "E_NS": ("X_0224_01", "X_0224_02"),
            "S_NE": ("X_0200_01", "X_0200_02", "X_0200_03"),
            "N_ES": ("X_0272_03", "X_0272_04"),
        }
        for key, expected in expected_detectors.items():
            value = raw_mapping[key]
            if not isinstance(value, (list, tuple)) or tuple(value) != expected:
                raise CalibratorAdapterError(
                    f"calibrator_input_mapping[{key!r}] must be {list(expected)!r}; "
                    f"found {value!r}."
                )
            result[key] = expected
        return result

    def _load_definitions(self, raw_groups: Any) -> tuple[CalibratorDefinition, ...]:
        if not isinstance(raw_groups, list) or len(raw_groups) != len(EXPECTED_CALIBRATOR_MAPPING):
            raise CalibratorAdapterError(
                "network_config.calibrator_groups must contain all seven Geneva groups."
            )
        if any(not isinstance(group, Mapping) for group in raw_groups):
            raise CalibratorAdapterError("Each calibrator_groups entry must be an object.")

        by_route = {}
        for group in raw_groups:
            route_id = group.get("route_id")
            if not isinstance(route_id, str) or route_id in by_route:
                raise CalibratorAdapterError(
                    f"Missing or duplicate calibrator route_id: {route_id!r}."
                )
            by_route[route_id] = group

        definitions = []
        all_ids = set()
        for key, edge, car_id, truck_id, route_id in EXPECTED_CALIBRATOR_MAPPING:
            group = by_route.get(route_id)
            if group is None:
                raise CalibratorAdapterError(
                    f"network_config is missing calibrator route {route_id!r}."
                )
            expected_fields = {
                "edge": edge,
                "car_calibrator": car_id,
                "truck_calibrator": truck_id,
                "route_id": route_id,
            }
            for field, expected in expected_fields.items():
                if group.get(field) != expected:
                    raise CalibratorAdapterError(
                        f"Calibrator mapping {route_id!r} has {field}="
                        f"{group.get(field)!r}; expected {expected!r}."
                    )
            for calibrator_id in (car_id, truck_id):
                if calibrator_id in all_ids:
                    raise CalibratorAdapterError(
                        f"Duplicate configured calibrator ID {calibrator_id!r}."
                    )
                all_ids.add(calibrator_id)
            nominal_truck_speed, nominal_car_speed = self._verify_xml_definition(
                group.get("file"), edge, car_id, truck_id, route_id
            )
            is_ramp = key in RAMP_FLOW_KEYS
            definitions.append(CalibratorDefinition(
                key=key,
                edge=edge,
                car_id=car_id,
                truck_id=truck_id,
                route_id=route_id,
                traffic_group=None if is_ramp else key,
                ramp_flow_key=key if is_ramp else None,
                nominal_truck_speed_mps=nominal_truck_speed,
                nominal_car_speed_mps=nominal_car_speed,
            ))
        if len(all_ids) != 14:
            raise CalibratorAdapterError("Exactly 14 unique calibrator IDs are required.")
        return tuple(definitions)

    def _verify_xml_definition(
        self, configured_file: Any, edge: str, car_id: str,
        truck_id: str, route_id: str,
    ) -> tuple[float, float]:
        if not isinstance(configured_file, str) or not configured_file.strip():
            raise CalibratorAdapterError(
                f"Missing calibrator XML file for route {route_id!r}."
            )
        xml_path = (self.project_root / configured_file).resolve()
        if not xml_path.is_file():
            raise CalibratorAdapterError(
                f"Calibrator XML file for {route_id!r} is missing: {xml_path}."
            )
        try:
            root = ET.parse(xml_path).getroot()
        except (OSError, ET.ParseError) as exc:
            raise CalibratorAdapterError(
                f"Could not parse calibrator XML {xml_path}: {exc}"
            ) from exc
        calibrators = [node for node in root.iter("calibrator")]
        for calibrator_id, vehicle_type in (
            (car_id, self.car_vehicle_type),
            (truck_id, self.truck_vehicle_type),
        ):
            matches = [node for node in calibrators if node.get("id") == calibrator_id]
            if len(matches) != 1:
                raise CalibratorAdapterError(
                    f"Calibrator XML {xml_path} must define {calibrator_id!r} exactly once; "
                    f"found {len(matches)} definitions."
                )
            calibrator = matches[0]
            if calibrator.get("edge") != edge:
                raise CalibratorAdapterError(
                    f"Calibrator {calibrator_id!r} in {xml_path} uses edge "
                    f"{calibrator.get('edge')!r}; expected {edge!r}."
                )
            flows = calibrator.findall("./flow")
            if not flows or any(
                flow.get("route") != route_id or flow.get("type") != vehicle_type
                for flow in flows
            ):
                raise CalibratorAdapterError(
                    f"Calibrator {calibrator_id!r} in {xml_path} must use route "
                    f"{route_id!r} and vehicle type {vehicle_type!r} in its XML flows."
                )
        truck_calibrator = next(node for node in calibrators if node.get("id") == truck_id)
        truck_flows = truck_calibrator.findall("./flow")
        nominal_truck_speed = float(truck_flows[0].get("speed"))
        validated_truck_speed = _finite_nonnegative(nominal_truck_speed, f"{truck_id} XML speed")

        car_calibrator = next(node for node in calibrators if node.get("id") == car_id)
        car_flows = car_calibrator.findall("./flow")
        car_speed_attr = car_flows[0].get("speed")
        if car_speed_attr is not None:
            nominal_car_speed = float(car_speed_attr)
        else:
            nominal_car_speed = self.default_ramp_speed_mps
        validated_car_speed = _finite_nonnegative(nominal_car_speed, f"{car_id} XML speed")
        return validated_truck_speed, validated_car_speed

    @staticmethod
    def _validate_traffic_values(values: Any, demand_row_index: int) -> dict[str, float]:
        if not isinstance(values, Mapping):
            raise CalibratorAdapterError(
                f"TrafficGroupCalculator returned no mapping for row {demand_row_index}."
            )
        missing = sorted(EXPECTED_TRAFFIC_OUTPUTS - set(values))
        if missing:
            raise CalibratorAdapterError(
                f"TrafficGroupCalculator is missing outputs for row {demand_row_index}: "
                f"{missing}."
            )
        return {
            key: _finite_nonnegative(values[key], f"traffic_values[{key!r}]")
            for key in EXPECTED_TRAFFIC_OUTPUTS
        }

    def _validate_interval(
        self,
        connection: Any,
        demand_row_index: int,
        global_time_seconds: int,
        interval: CalibratorInterval,
    ) -> tuple[int, int, float, float]:
        if isinstance(demand_row_index, bool) or not isinstance(demand_row_index, int):
            raise CalibratorAdapterError("demand_row_index must be an integer.")
        if isinstance(global_time_seconds, bool) or not isinstance(global_time_seconds, int):
            raise CalibratorAdapterError("global_time_seconds must be an integer.")
        if not isinstance(interval, CalibratorInterval):
            raise CalibratorAdapterError("interval must be a CalibratorInterval.")
        # The legacy evaluation consumes the detector record for the interval
        # that just completed when it installs the next calibrator interval.
        if self.dataset_clock.demand_row_at(global_time_seconds) is None:
            raise CalibratorAdapterError(
                "The terminal observation boundary is not a demand interval."
            )
        expected_row = self.dataset_clock.demand_row_at(global_time_seconds - 60)
        if expected_row is None:
            raise CalibratorAdapterError(
                "The terminal observation boundary is not a demand interval."
            )
        if expected_row != demand_row_index:
            raise CalibratorAdapterError(
                f"Dataset clock maps the completed interval before "
                f"{global_time_seconds}s to row {expected_row}, "
                f"not supplied row {demand_row_index}."
            )
        hour_index, remainder = divmod(global_time_seconds, 3600)
        minute_index, remainder_seconds = divmod(remainder, 60)
        if remainder_seconds != 0:
            raise CalibratorAdapterError("Global demand time must align to 60 seconds.")
        begin = float(interval.begin_seconds)
        end = float(interval.end_seconds)
        if begin != float(minute_index * 60) or end != begin + 60 or end > 3600:
            raise CalibratorAdapterError(
                f"Session interval [{begin}, {end}) does not match global time "
                f"{global_time_seconds}s in hour {hour_index}."
            )
        if connection is None:
            raise CalibratorAdapterError("A session-owned TraCI connection is required.")

        if connection is not self._active_connection:
            self._active_connection = connection
            self._last_local_end = None
            self._failed_connection = None
        if self._failed_connection is connection:
            raise PartialCalibratorUpdateError(
                "This session's calibrator batch previously failed partway through; "
                "refusing to continue with uncertain calibrator state."
            )
        if self._last_local_end is None:
            expected_begin = begin if begin in (0.0, 60.0) else 0.0
        else:
            expected_begin = self._last_local_end
        if begin != expected_begin:
            raise CalibratorAdapterError(
                f"Expected the next non-overlapping session interval to begin at "
                f"{expected_begin}; received [{begin}, {end})."
            )
        return hour_index, minute_index, begin, end

    def _build_flows(
        self,
        prepared_data: Mapping[str, Sequence[Sequence[Real]]],
        demand_row_index: int,
        begin: float,
        end: float,
        ramp_flows: Mapping[str, Real],
    ) -> tuple[CalibratorFlow, ...]:
        if not isinstance(ramp_flows, Mapping):
            raise CalibratorAdapterError("ramp_flow_provider must return a mapping.")
        missing_ramps = sorted(set(RAMP_FLOW_KEYS) - set(ramp_flows))
        if missing_ramps:
            raise CalibratorAdapterError(
                f"Ramp flow provider is missing car-flow values: {missing_ramps}."
            )
        validated_ramps = {
            key: _finite_nonnegative(ramp_flows[key], f"ramp_flows[{key!r}]")
            for key in RAMP_FLOW_KEYS
        }

        flows: list[CalibratorFlow] = []
        for definition in self.definitions:
            if definition.traffic_group is not None:
                detector_ids = self.input_mapping[definition.traffic_group]
                car_flow, car_speed, truck_flow, truck_speed = calculate_vehicle_class_inputs(
                    prepared_data, detector_ids, demand_row_index
                )
                effective_car_speed = (
                    definition.nominal_car_speed_mps
                    if car_flow == 0.0 and car_speed == 0.0
                    else car_speed
                )
                car_tuple = (car_flow, effective_car_speed)
                effective_truck_speed = (
                    definition.nominal_truck_speed_mps
                    if truck_flow == 0.0 and truck_speed == 0.0
                    else truck_speed
                )
                truck_tuple = (truck_flow, effective_truck_speed)
            else:
                ramp_car_flow = validated_ramps[definition.ramp_flow_key]
                # Legacy ramp behavior uses the explicit solver's car flow,
                # zero truck flow, and configured default speed for both types.
                car_tuple = (ramp_car_flow, self.default_ramp_speed_mps)
                truck_tuple = (0.0, self.default_ramp_speed_mps)

            for calibrator_id, (flow, speed), vehicle_type in (
                (definition.car_id, car_tuple, self.car_vehicle_type),
                (definition.truck_id, truck_tuple, self.truck_vehicle_type),
            ):
                flows.append(CalibratorFlow(
                    calibrator_id=calibrator_id,
                    begin_seconds=begin,
                    end_seconds=end,
                    flow_per_hour=_finite_nonnegative(flow, f"{calibrator_id} flow"),
                    speed_mps=_finite_nonnegative(speed, f"{calibrator_id} speed"),
                    vehicle_type=vehicle_type,
                    route_id=definition.route_id,
                    group_key=definition.key,
                ))
        if len(flows) != 14:
            raise CalibratorAdapterError(
                f"Expected 14 calibrator updates, constructed {len(flows)}."
            )
        return tuple(flows)

    def update(
        self,
        session: Any,
        prepared_data: Mapping[str, Sequence[Sequence[Real]]],
        demand_row_index: int,
        global_time_seconds: int,
        interval: CalibratorInterval,
    ) -> tuple[CalibratorFlow, ...]:
        """Shared-engine callback for one global demand row and local interval."""
        connection = getattr(session, "connection", None)
        hour_index, _minute_index, begin, end = self._validate_interval(
            connection, demand_row_index, global_time_seconds, interval
        )
        if not isinstance(prepared_data, Mapping):
            raise CalibratorAdapterError("prepared_data must map detector IDs to records.")

        try:
            raw_traffic_values = self.traffic_group_calculator.calculate(
                prepared_data, demand_row_index
            )
        except Exception as exc:
            raise CalibratorAdapterError(
                f"Traffic group calculation failed for demand row {demand_row_index}: {exc}"
            ) from exc
        traffic_values = self._validate_traffic_values(
            raw_traffic_values, demand_row_index
        )
        try:
            # Preserve the legacy detector-row/time alignment. The row's
            # timestamp is the beginning of the completed interval.
            raw_ramp_flows = self.ramp_flow_provider(
                traffic_values,
                demand_row_index,
                global_time_seconds - 60,
            )
        except Exception as exc:
            raise CalibratorAdapterError(
                f"Ramp flow calculation failed for demand row {demand_row_index}: {exc}"
            ) from exc
        flows = self._build_flows(
            prepared_data, demand_row_index, begin, end, raw_ramp_flows
        )

        calibrator_api = getattr(connection, "calibrator", None)
        set_flow = getattr(calibrator_api, "setFlow", None)
        if not callable(set_flow):
            raise CalibratorAdapterError(
                "The supplied session connection has no calibrator.setFlow API."
            )

        try:
            for flow in flows:
                set_flow(
                    flow.calibrator_id,
                    flow.begin_seconds,
                    flow.end_seconds,
                    flow.flow_per_hour,
                    flow.speed_mps,
                    flow.vehicle_type,
                    flow.route_id,
                    departLane="free",
                    departSpeed="max",
                )
        except Exception as exc:
            self._failed_connection = connection
            raise PartialCalibratorUpdateError(
                f"TraCI failed while applying calibrator {flow.calibrator_id!r} "
                f"for interval [{begin}, {end}); earlier updates in this interval "
                f"may already have been applied: {exc}"
            ) from exc

        self._last_local_end = end
        return flows

    def __call__(
        self,
        session: Any,
        prepared_data: Mapping[str, Sequence[Sequence[Real]]],
        demand_row_index: int,
        global_time_seconds: int,
        interval: CalibratorInterval,
    ) -> tuple[CalibratorFlow, ...]:
        return self.update(
            session, prepared_data, demand_row_index, global_time_seconds, interval
        )

