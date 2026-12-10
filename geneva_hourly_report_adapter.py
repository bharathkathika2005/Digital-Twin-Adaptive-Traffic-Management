"""Isolated hourly report adapter for Geneva Scenario-II.

The adapter implements the shared engine's step-observation,
interval-report-provider, and hour-complete-sink callback contracts. It never
opens a global TraCI connection. A reference-values callback must supply the
exact per-row values already used by the traffic/Simplex calculation; this
avoids independently re-solving the randomized ramp-flow optimization.
"""

from __future__ import annotations

import math
from numbers import Real
from pathlib import Path
from typing import Any, BinaryIO, Callable, Mapping, Sequence

from dqn_evaluation_controllers import TrafficObservation
from shared_sumo_evaluation_engine import (
    GENEVA_REPORT_SCHEMA,
    HourCompleteEvent,
    IntervalCompletionEvent,
    IntervalReportMeasurements,
)


class GenevaReportError(RuntimeError):
    """Raised when report measurements or output cannot be safely produced."""


REPORT_COLUMNS = GENEVA_REPORT_SCHEMA.columns
REFERENCE_FIELDS = (
    "f_E_in_ref", "f_N_in_ref", "f_S_in_ref",
    "f_E_out_ref", "f_N_out_ref", "f_S_out_ref",
    "f_on_ramp_x12_N_ref", "f_on_ramp_x11_S_ref",
    "f_on_ramp_x15_E_ref", "f_on_ramp_x16_N_ref",
    "f_off_ramp_x13_S_ref", "f_off_ramp_x9_N_ref",
)
LIVE_FIELDS = tuple(
    field for field in REPORT_COLUMNS
    if field != "TTS" and not field.endswith("_ref")
)

# Report field -> (network_config traffic_measurement_edges key, second edge).
LIVE_EDGE_PAIRS = {
    "f_E_in": ("eastbound", 1),
    "f_N_in": ("northbound", 1),
    "f_S_in": ("southbound", 1),
    "f_E_out": ("outgoing_east", 1),
    "f_N_out": ("outgoing_north", 1),
    "f_S_out": ("outgoing_south", 1),
    "f_on_ramp_x12_N": ("on_ramp_x12_N", 1),
    "f_on_ramp_x11_S": ("on_ramp_x11_S", 1),
    "f_on_ramp_x15_E": ("on_ramp_x15_E", 1),
    "f_on_ramp_x16_N": ("on_ramp_x16_N", 1),
    "f_off_ramp_x13_S": ("off_ramp_x13_S", 1),
    "f_off_ramp_x9_N": ("off_ramp_x9_N", 1),
}

ReferenceValuesProvider = Callable[
    [Mapping[str, Sequence[Sequence[Real]]], IntervalCompletionEvent],
    Mapping[str, Real],
]
Writer = Callable[[BinaryIO, Sequence[Mapping[str, Real]], Sequence[str]], None]


def _finite_nonnegative(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise GenevaReportError(f"{label} must be numeric; found {value!r}.")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise GenevaReportError(f"{label} must be finite and nonnegative; found {value!r}.")
    return number


def _validate_ids(values: Any, label: str) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise GenevaReportError(f"{label} must be a sequence of vehicle IDs.")
    ids = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise GenevaReportError(f"{label} contains an invalid vehicle ID {value!r}.")
        ids.append(value)
    # Keep duplicates as legacy edgeVehParameters does not deduplicate the
    # source list; its old-ID check filters entries across measurement ticks.
    return tuple(ids)


def _write_excel(file_handle: BinaryIO, rows: Sequence[Mapping[str, Real]],
                 columns: Sequence[str]) -> None:
    """Default project writer; pandas is imported only when a report is written."""
    try:
        import pandas as pd
        with pd.ExcelWriter(file_handle, engine="openpyxl") as workbook:
            pd.DataFrame(rows, columns=list(columns)).to_excel(
                workbook, index=False
            )
    except Exception as exc:
        raise GenevaReportError(f"Could not write Geneva Excel report: {exc}") from exc


class GenevaHourlyReportAdapter:
    """Collect one-second vehicle entries and write 60-row hourly Excel reports.

    ``run_output_directory`` is the strategy/run directory containing the
    backend's already-created ``hour_00`` ... ``hour_23`` directories. The
    report callback never creates directories and never overwrites files.
    ``reference_values_provider`` returns all twelve ``*_ref`` report fields
    from the same dataset row and Simplex solution used by the calibrator path.
    """

    def __init__(self, *, network_config: Mapping[str, Any],
                 run_output_directory: str | Path,
                 observation_provider: Any,
                 reference_values_provider: ReferenceValuesProvider,
                 step_length_seconds: float = 0.25,
                 measurement_interval_seconds: int = 1,
                 decision_interval_seconds: int = 60,
                 seconds_per_minute: int = 60,
                 seconds_per_hour: int = 3600,
                 writer: Writer | None = None):
        if not isinstance(network_config, Mapping):
            raise GenevaReportError("network_config must be a mapping.")
        if not callable(getattr(observation_provider, "step_observation", None)):
            raise GenevaReportError("observation_provider must provide step_observation().")
        if not callable(reference_values_provider):
            raise GenevaReportError("reference_values_provider must be callable.")
        if writer is not None and not callable(writer):
            raise GenevaReportError("writer must be callable or None.")
        self.run_output_directory = Path(run_output_directory).expanduser().resolve()
        if not self.run_output_directory.exists() or not self.run_output_directory.is_dir():
            raise GenevaReportError(
                f"Strategy/run output directory must already exist: {self.run_output_directory}"
            )
        step = _finite_nonnegative(step_length_seconds, "step_length_seconds")
        if step <= 0:
            raise GenevaReportError("step_length_seconds must be greater than zero.")
        for name, value in (
            ("measurement_interval_seconds", measurement_interval_seconds),
            ("decision_interval_seconds", decision_interval_seconds),
            ("seconds_per_minute", seconds_per_minute),
            ("seconds_per_hour", seconds_per_hour),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise GenevaReportError(f"{name} must be a positive integer.")
        steps_per_sample = measurement_interval_seconds / step
        if not float(steps_per_sample).is_integer():
            raise GenevaReportError(
                "measurement_interval_seconds must be an integer multiple of step_length_seconds."
            )
        if decision_interval_seconds != 60 or seconds_per_minute != 60 or seconds_per_hour != 3600:
            raise GenevaReportError("Geneva hourly reporting requires 60-second intervals and 3600-second hours.")
        samples_per_interval = decision_interval_seconds // measurement_interval_seconds
        if samples_per_interval * measurement_interval_seconds != decision_interval_seconds:
            raise GenevaReportError("The decision interval must contain whole measurement intervals.")

        self.observation_provider = observation_provider
        self.reference_values_provider = reference_values_provider
        self.step_length_seconds = step
        self.measurement_interval_seconds = measurement_interval_seconds
        self.steps_per_sample = int(steps_per_sample)
        self.expected_samples_per_interval = samples_per_interval
        self.decision_interval_seconds = decision_interval_seconds
        self.seconds_per_minute = seconds_per_minute
        self.seconds_per_hour = seconds_per_hour
        self.writer = writer or _write_excel
        self.edge_pairs = self._validate_edges(network_config.get("traffic_measurement_edges"))
        self.prior_edge_vehicle_ids = {field: [] for field in LIVE_FIELDS}
        self._active_hour: int | None = None
        self._active_output_directory: Path | None = None
        self._active_row: int | None = None
        self._interval_counts = {field: 0 for field in LIVE_FIELDS}
        self._interval_sample_count = 0
        self._tts_cumulative = 0.0

    @staticmethod
    def _validate_edges(raw: Any) -> dict[str, tuple[str, str]]:
        if not isinstance(raw, Mapping):
            raise GenevaReportError("network_config.traffic_measurement_edges must be an object.")
        result = {}
        for report_field, (config_key, next_index) in LIVE_EDGE_PAIRS.items():
            pair = raw.get(config_key)
            if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                    or any(not isinstance(edge, str) or not edge.strip() for edge in pair)):
                raise GenevaReportError(
                    f"traffic_measurement_edges[{config_key!r}] must contain two edge IDs."
                )
            result[report_field] = (pair[0], pair[next_index])
        return result

    @staticmethod
    def _validate_context(hour_index: Any, minute_index: Any, row_index: Any,
                          sample_time: Any) -> tuple[int, int, int, float]:
        for name, value in (("hour_index", hour_index), ("minute_index", minute_index),
                            ("demand_row_index", row_index)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise GenevaReportError(f"{name} must be an integer.")
        if not 0 <= hour_index < 24 or not 0 <= minute_index < 60:
            raise GenevaReportError("hour_index/minute_index are outside the 24-hour Geneva schedule.")
        expected_row = hour_index * 60 + minute_index
        if row_index != expected_row:
            raise GenevaReportError(
                f"demand_row_index {row_index} does not match hour/minute row {expected_row}."
            )
        return hour_index, minute_index, row_index, _finite_nonnegative(sample_time, "sample_time_seconds")

    def step_observation(self, session: Any, hour_index: int, minute_index: int,
                         demand_row_index: int, step_index: int,
                         sample_time_seconds: float) -> TrafficObservation:
        """Engine step callback: delegate observation and sample legacy flows once/second."""
        hour_index, minute_index, row_index, sample_time = self._validate_context(
            hour_index, minute_index, demand_row_index, sample_time_seconds
        )
        if isinstance(step_index, bool) or not isinstance(step_index, int) or step_index < 0:
            raise GenevaReportError("step_index must be a nonnegative integer.")
        expected_steps = int(round(60.0 / self.step_length_seconds))
        if step_index >= expected_steps:
            raise GenevaReportError("step_index exceeds the current 60-second demand interval.")
        expected_sample_time = (
            row_index * 60 + (step_index + 1) * self.step_length_seconds
        )
        if not math.isclose(sample_time, expected_sample_time, rel_tol=0.0, abs_tol=1e-9):
            raise GenevaReportError(
                f"sample_time_seconds {sample_time} does not match engine step {expected_sample_time}."
            )
        if self._active_hour is None:
            self._active_hour = hour_index
        if self._active_hour != hour_index:
            raise GenevaReportError("Hourly report state was not finalized before the next hour.")
        raw_session_directory = getattr(session, "output_directory", None)
        if raw_session_directory is None:
            raise GenevaReportError(
                "Session must expose its run-local output_directory for report isolation."
            )
        session_directory = Path(raw_session_directory).expanduser().resolve()
        expected_session_directory = (
            self.run_output_directory / f"hour_{hour_index:02d}"
        ).resolve()
        if session_directory != expected_session_directory:
            raise GenevaReportError(
                f"Session output directory {session_directory} does not match the "
                f"current run/hour directory {expected_session_directory}."
            )
        if not session_directory.is_dir():
            raise GenevaReportError(
                f"Current session output directory does not exist: {session_directory}"
            )
        if self._active_output_directory is None:
            self._active_output_directory = session_directory
        elif self._active_output_directory != session_directory:
            raise GenevaReportError("Session output directory changed during one reporting hour.")
        if self._active_row is None:
            self._active_row = row_index
        if self._active_row != row_index:
            raise GenevaReportError(
                f"Live measurements for row {self._active_row} were not finalized before row {row_index}."
            )

        try:
            observation = self.observation_provider.step_observation(
                session, hour_index, minute_index, row_index,
                step_index, sample_time,
            )
        except Exception as exc:
            raise GenevaReportError(f"Could not obtain shared live observation: {exc}") from exc
        if not isinstance(observation, TrafficObservation):
            raise GenevaReportError("Observation provider did not return TrafficObservation.")
        try:
            observation.validated_values()
        except ValueError as exc:
            raise GenevaReportError(f"Step observation is invalid: {exc}") from exc

        # Legacy guard: step % (1-second / 0.25-second) == 0. It is per
        # decision interval because each 60-second interval has 240 steps.
        if step_index % self.steps_per_sample == 0:
            self._sample_vehicle_entries(session)
        return observation

    def _sample_vehicle_entries(self, session: Any) -> None:
        connection = getattr(session, "connection", None)
        edge_api = getattr(connection, "edge", None)
        get_ids = getattr(edge_api, "getLastStepVehicleIDs", None)
        vehicle_api = getattr(connection, "vehicle", None)
        get_speed = getattr(vehicle_api, "getSpeed", None)
        if connection is None or not callable(get_ids) or not callable(get_speed):
            raise GenevaReportError(
                "Session-owned connection must provide edge.getLastStepVehicleIDs and vehicle.getSpeed."
            )

        for report_field, (entry_edge, next_edge) in self.edge_pairs.items():
            old_ids = self.prior_edge_vehicle_ids[report_field]
            try:
                next_ids = _validate_ids(get_ids(next_edge), f"vehicle IDs on {next_edge}")
                intersection = set(old_ids).intersection(next_ids)
                for vehicle_id in list(intersection):
                    old_ids.remove(vehicle_id)  # legacy list.index/remove first match
                current_ids = _validate_ids(get_ids(entry_edge), f"vehicle IDs on {entry_edge}")
            except Exception as exc:
                if isinstance(exc, GenevaReportError):
                    raise
                raise GenevaReportError(
                    f"Could not inspect Geneva measurement edges {entry_edge!r}/{next_edge!r}: {exc}"
                ) from exc

            new_ids = [vehicle_id for vehicle_id in current_ids if vehicle_id not in old_ids]
            for vehicle_id in new_ids:
                try:
                    speed = _finite_nonnegative(
                        get_speed(vehicle_id), f"vehicle speed for {vehicle_id!r}"
                    )
                except Exception as exc:
                    if isinstance(exc, GenevaReportError):
                        raise
                    raise GenevaReportError(
                        f"Could not read speed for newly counted vehicle {vehicle_id!r}: {exc}"
                    ) from exc
                # edgeVehParameters accumulates speed as well as flow. Speed
                # is intentionally not included in the legacy 25-column file.
                del speed
                old_ids.append(vehicle_id)
            self._interval_counts[report_field] += len(new_ids)
        self._interval_sample_count += 1

    def interval_report_provider(self, session: Any,
                                 prepared_data: Mapping[str, Sequence[Sequence[Real]]],
                                 event: IntervalCompletionEvent) -> IntervalReportMeasurements:
        """Return same-row references, one-minute live flows, and legacy TTS."""
        if not isinstance(event, IntervalCompletionEvent):
            raise GenevaReportError("event must be IntervalCompletionEvent.")
        self._validate_context(
            event.hour_index, event.minute_index, event.demand_row_index,
            event.global_end_time_seconds,
        )
        if (event.global_start_time_seconds != event.demand_row_index * 60
                or event.global_end_time_seconds != event.global_start_time_seconds + 60
                or event.session_start_time_seconds != event.minute_index * 60
                or event.session_end_time_seconds != event.session_start_time_seconds + 60):
            raise GenevaReportError("Interval event time coordinates do not match its demand row.")
        if self._active_hour != event.hour_index or self._active_row != event.demand_row_index:
            raise GenevaReportError("Report interval does not match accumulated live measurements.")
        if self._interval_sample_count != self.expected_samples_per_interval:
            raise GenevaReportError(
                f"Row {event.demand_row_index} collected {self._interval_sample_count} one-second samples; "
                f"expected {self.expected_samples_per_interval}."
            )

        try:
            raw_references = self.reference_values_provider(prepared_data, event)
        except Exception as exc:
            raise GenevaReportError(
                f"Reference values unavailable for demand row {event.demand_row_index}: {exc}"
            ) from exc
        references = self._validate_value_mapping(
            raw_references, REFERENCE_FIELDS, "reference flow values"
        )
        live = {
            field: _finite_nonnegative(
                self._interval_counts[field] * self.seconds_per_minute,
                f"live_flow_measurements[{field!r}]",
            )
            for field in LIVE_FIELDS
        }

        connection = getattr(session, "connection", None)
        get_id_count = getattr(getattr(connection, "vehicle", None), "getIDCount", None)
        if connection is None or not callable(get_id_count):
            raise GenevaReportError("Session-owned connection must provide vehicle.getIDCount for TTS.")
        try:
            vehicle_count = get_id_count()
        except Exception as exc:
            raise GenevaReportError(f"Could not read live vehicle count for TTS: {exc}") from exc
        numeric_vehicle_count = _finite_nonnegative(vehicle_count, "live vehicle count for TTS")
        contribution = numeric_vehicle_count * (
            self.decision_interval_seconds / self.seconds_per_hour
        )
        next_tts = self._tts_cumulative + contribution
        if not math.isfinite(next_tts) or next_tts < 0:
            raise GenevaReportError("Cumulative TTS became invalid.")
        self._tts_cumulative = next_tts

        # Legacy resets per-minute flow sums immediately after writing the row.
        self._interval_counts = {field: 0 for field in LIVE_FIELDS}
        self._interval_sample_count = 0
        self._active_row = None
        return IntervalReportMeasurements(
            reference_flow_values=references,
            live_flow_measurements=live,
            tts_contribution=contribution,
            tts_cumulative=self._tts_cumulative,
        )

    @staticmethod
    def _validate_value_mapping(values: Any, keys: Sequence[str], label: str) -> dict[str, float]:
        if not isinstance(values, Mapping):
            raise GenevaReportError(f"{label} provider must return a mapping.")
        missing = sorted(set(keys) - set(values))
        extra = sorted(set(values) - set(keys))
        if missing or extra:
            raise GenevaReportError(
                f"{label} keys do not match the report contract; missing={missing}, extra={extra}."
            )
        return {
            key: _finite_nonnegative(values[key], f"{label}[{key!r}]")
            for key in keys
        }

    def hour_complete_sink(self, event: HourCompleteEvent) -> Path:
        """Write exactly one collision-protected workbook for this reporting label."""
        if not isinstance(event, HourCompleteEvent):
            raise GenevaReportError("event must be HourCompleteEvent.")
        if (isinstance(event.hour_index, bool) or not isinstance(event.hour_index, int)
                or not 0 <= event.hour_index < 24):
            raise GenevaReportError("hour_index must be an integer from 0 through 23.")
        if (event.global_start_time_seconds != event.hour_index * 3600
                or event.global_end_time_seconds != (event.hour_index + 1) * 3600):
            raise GenevaReportError("Hour-complete event has invalid global time coordinates.")
        if self._active_hour != event.hour_index:
            raise GenevaReportError("Hour-complete event does not match active report state.")
        if len(event.intervals) != 60:
            raise GenevaReportError(
                f"Hourly report requires 60 completed intervals; found {len(event.intervals)}."
            )
        rows = []
        for minute_index, interval in enumerate(event.intervals):
            if (not isinstance(interval, IntervalCompletionEvent)
                    or interval.hour_index != event.hour_index
                    or interval.minute_index != minute_index
                    or interval.demand_row_index != event.hour_index * 60 + minute_index
                    or interval.reporting_label != event.reporting_label):
                raise GenevaReportError(
                    f"Hour {event.hour_index} interval {minute_index} has inconsistent row or label metadata."
                )
            references = self._validate_value_mapping(
                interval.reference_flow_values, REFERENCE_FIELDS,
                f"row {interval.demand_row_index} reference values",
            )
            live = self._validate_value_mapping(
                interval.live_flow_measurements, LIVE_FIELDS,
                f"row {interval.demand_row_index} live measurements",
            )
            tts = _finite_nonnegative(
                interval.tts_cumulative, f"row {interval.demand_row_index} cumulative TTS"
            )
            values = {**references, **live, "TTS": round(tts)}
            rows.append({column: values[column] for column in REPORT_COLUMNS})

        label = event.reporting_label
        if (not isinstance(label, str) or not label.strip() or label in {".", ".."}
                or any(character in label for character in '<>:"/\\|?*')
                or label.endswith((".", " "))):
            raise GenevaReportError(
                f"Reporting label {label!r} cannot be used as a safe Windows filename component."
            )
        hour_directory = self._active_output_directory
        if hour_directory is None:
            raise GenevaReportError(
                "No active session output directory was recorded for this reporting hour."
            )
        try:
            hour_directory.relative_to(self.run_output_directory)
        except ValueError as exc:
            raise GenevaReportError("Resolved hourly output path escapes the current run directory.") from exc
        if not hour_directory.is_dir():
            raise GenevaReportError(
                f"Hourly output directory must already exist: {hour_directory}"
            )
        output_path = (hour_directory / f"cF{label}.xlsx").resolve()
        try:
            output_path.relative_to(hour_directory)
        except ValueError as exc:
            raise GenevaReportError("Resolved report filename escapes the hourly output directory.") from exc

        try:
            with output_path.open("xb") as output_handle:
                self.writer(output_handle, rows, REPORT_COLUMNS)
                output_handle.flush()
                if output_handle.tell() <= 0:
                    raise GenevaReportError("Report writer produced an empty output file.")
        except FileExistsError:
            raise FileExistsError(
                f"Refusing to overwrite existing Geneva report: {output_path}"
            )
        except Exception as exc:
            # The file was exclusively created by this call; remove a partial
            # artifact from the current isolated run so it cannot look complete.
            try:
                if output_path.exists():
                    output_path.unlink()
            except OSError as cleanup_error:
                raise GenevaReportError(
                    f"Report writer failed for {output_path}: {exc}; partial-file cleanup failed: {cleanup_error}"
                ) from exc
            raise GenevaReportError(f"Report writer failed for {output_path}: {exc}") from exc

        # Hourly reset matches legacy TTS/controlFile reset. Prior-edge vehicle
        # tracking remains independent and survives across hour boundaries.
        self._tts_cumulative = 0.0
        self._active_hour = None
        self._active_output_directory = None
        self._active_row = None
        self._interval_counts = {field: 0 for field in LIVE_FIELDS}
        self._interval_sample_count = 0
        return output_path

