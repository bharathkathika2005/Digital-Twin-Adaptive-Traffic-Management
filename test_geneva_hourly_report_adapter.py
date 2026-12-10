import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dqn_evaluation_controllers import TrafficObservation
from geneva_hourly_report_adapter import (
    GenevaHourlyReportAdapter,
    GenevaReportError,
    LIVE_EDGE_PAIRS,
    LIVE_FIELDS,
    REFERENCE_FIELDS,
    REPORT_COLUMNS,
)
from shared_sumo_evaluation_engine import (
    GENEVA_REPORT_SCHEMA,
    HourCompleteEvent,
    IntervalCompletionEvent,
    IntervalReportMeasurements,
)


ROOT = Path(__file__).resolve().parent
with (ROOT / "network_config.json").open(encoding="utf-8") as handle:
    NETWORK_CONFIG = json.load(handle)


class FakeObservationProvider:
    def __init__(self):
        self.calls = []

    def step_observation(self, *args):
        self.calls.append(args)
        return TrafficObservation(3, 72.0, 0.2, 1.0, 2.0)


class FakeConnection:
    def __init__(self, edge_values=None, vehicle_count=30):
        self.edge_values = edge_values or {}
        self.edge_calls = []
        self.speed_calls = []
        self.vehicle_count = vehicle_count
        self.edge = self
        self.vehicle = self

    def getLastStepVehicleIDs(self, edge_id):
        self.edge_calls.append(edge_id)
        value = self.edge_values.get(edge_id, ())
        return value() if callable(value) else value

    def getSpeed(self, vehicle_id):
        self.speed_calls.append(vehicle_id)
        return 10.0

    def getIDCount(self):
        return self.vehicle_count


class InMemoryWriter:
    def __init__(self):
        self.calls = []

    def __call__(self, file_handle, rows, columns):
        self.calls.append((list(rows), tuple(columns)))
        file_handle.write(b"mock-xlsx")


def reference_values(offset=0):
    return {key: float(offset + index + 1) for index, key in enumerate(REFERENCE_FIELDS)}


def interval_event(hour, minute, label="2026-11-21-00-00", *, refs=None,
                   live=None, tts=1.25):
    row = hour * 60 + minute
    return IntervalCompletionEvent(
        hour_index=hour,
        minute_index=minute,
        demand_row_index=row,
        global_start_time_seconds=row * 60,
        global_end_time_seconds=(row + 1) * 60,
        session_start_time_seconds=minute * 60,
        session_end_time_seconds=(minute + 1) * 60,
        completed_observation=TrafficObservation(3, 72.0, 0.2, 1.0, 2.0),
        action_index=0,
        applied_vsl_kmh=60,
        reference_flow_values=refs if refs is not None else reference_values(row * 100),
        live_flow_measurements=live if live is not None else {key: float(row + 5) for key in LIVE_FIELDS},
        tts_contribution=0.5,
        tts_cumulative=tts,
        reporting_label=label,
    )


def hour_event(hour=0, label="2026-11-21-00-00", intervals=None):
    if intervals is None:
        intervals = tuple(interval_event(hour, minute, label) for minute in range(60))
    return HourCompleteEvent(
        hour_index=hour,
        global_start_time_seconds=hour * 3600,
        global_end_time_seconds=(hour + 1) * 3600,
        reporting_label=label,
        intervals=tuple(intervals),
    )


class GenevaHourlyReportAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.run_dir = Path(self.temporary.name) / "strategy" / "run-unique"
        self.hour_dir = self.run_dir / "hour_00"
        self.hour_dir.mkdir(parents=True)
        self.observations = FakeObservationProvider()
        self.connection = FakeConnection()
        self.session = type("Session", (), {"connection": self.connection})()
        self.session.output_directory = self.hour_dir
        self.writer = InMemoryWriter()
        self.references = []

        def reference_provider(_prepared, event):
            self.references.append(event.demand_row_index)
            return reference_values(event.demand_row_index * 100)

        self.adapter = GenevaHourlyReportAdapter(
            network_config=NETWORK_CONFIG,
            run_output_directory=self.run_dir,
            observation_provider=self.observations,
            reference_values_provider=reference_provider,
            writer=self.writer,
        )

    def _prime_interval(self, hour, minute):
        row = hour * 60 + minute
        for step_index in range(240):
            self.adapter.step_observation(
                self.session, hour, minute, row, step_index,
                row * 60 + (step_index + 1) * 0.25,
            )
        event = interval_event(hour, minute)
        return self.adapter.interval_report_provider(self.session, {}, event)

    def test_exact_25_column_order(self):
        self.assertEqual(len(REPORT_COLUMNS), 25)
        self.assertEqual(REPORT_COLUMNS, GENEVA_REPORT_SCHEMA.columns)
        self.assertEqual(REPORT_COLUMNS, (
            "f_E_in_ref", "f_E_in", "f_N_in_ref", "f_N_in",
            "f_S_in_ref", "f_S_in", "f_E_out_ref", "f_E_out",
            "f_N_out_ref", "f_N_out", "f_S_out_ref", "f_S_out",
            "TTS", "f_on_ramp_x12_N_ref", "f_on_ramp_x12_N",
            "f_on_ramp_x11_S_ref", "f_on_ramp_x11_S",
            "f_on_ramp_x15_E_ref", "f_on_ramp_x15_E",
            "f_on_ramp_x16_N_ref", "f_on_ramp_x16_N",
            "f_off_ramp_x13_S_ref", "f_off_ramp_x13_S",
            "f_off_ramp_x9_N_ref", "f_off_ramp_x9_N",
        ))

    def test_dataset_references_and_live_measurements_remain_separate(self):
        result = self._prime_interval(0, 0)
        self.assertEqual(result.reference_flow_values, reference_values(0))
        self.assertEqual(set(result.live_flow_measurements), set(LIVE_FIELDS))
        self.assertEqual(set(result.reference_flow_values).intersection(LIVE_FIELDS), set())
        self.assertEqual(result.tts_contribution, 0.5)
        self.assertEqual(result.tts_cumulative, 0.5)
        self.assertEqual(self.references, [0])

    def test_all_inbound_outbound_onramp_and_offramp_edge_mappings(self):
        expected = {
            "f_E_in": ("eastbound", "E_NS5", "E_NS6"),
            "f_N_in": ("northbound", "N_ES148", "N_ES149"),
            "f_S_in": ("southbound", "S_NE12", "S_NE13"),
            "f_E_out": ("outgoing_east", "SN_E5", "SN_E6"),
            "f_N_out": ("outgoing_north", "ES_N17", "ES_N18"),
            "f_S_out": ("outgoing_south", "EN_S2", "EN_S3"),
            "f_on_ramp_x12_N": ("on_ramp_x12_N", "ES_N56_onramp1.90", "ES_N57_onramp1"),
            "f_on_ramp_x11_S": ("on_ramp_x11_S", "N_ES152_onramp1.89", "N_ES152_onramp1.762"),
            "f_on_ramp_x15_E": ("on_ramp_x15_E", "E11.196", "E7"),
            "f_on_ramp_x16_N": ("on_ramp_x16_N", "E10.25", "E10.138"),
            "f_off_ramp_x13_S": ("off_ramp_x13_S", "N_ES151_offramp1", "N_ES151_offramp1.431"),
            "f_off_ramp_x9_N": ("off_ramp_x9_N", "ES_N11_offramp1", "ES_N11_offramp1.206"),
        }
        self.assertEqual(set(LIVE_EDGE_PAIRS), set(expected))
        for field, (config_key, first, second) in expected.items():
            with self.subTest(field=field):
                self.assertEqual(LIVE_EDGE_PAIRS[field], (config_key, 1))
                self.assertEqual(self.adapter.edge_pairs[field], (first, second))

    def test_vehicle_entry_duplicate_filter_and_prior_edge_tracking(self):
        entry = "E_NS5"
        next_edge = "E_NS6"
        next_values = iter([[], [], ["veh-1"], []])
        self.connection.edge_values[entry] = ["veh-1"]
        self.connection.edge_values[next_edge] = lambda: next(next_values)
        for _ in range(4):
            self.adapter._sample_vehicle_entries(self.session)
        self.assertEqual(self.adapter._interval_counts["f_E_in"], 2)
        self.assertEqual(self.adapter.prior_edge_vehicle_ids["f_E_in"], ["veh-1"])
        self.assertEqual(self.connection.speed_calls.count("veh-1"), 2)

    def test_one_second_guard_and_observation_delegation(self):
        for step_index in range(5):
            observation = self.adapter.step_observation(
                self.session, 0, 0, 0, step_index, (step_index + 1) * 0.25
            )
        self.assertIsInstance(observation, TrafficObservation)
        self.assertEqual(len(self.observations.calls), 5)
        self.assertEqual(self.adapter._interval_sample_count, 2)

    def test_tts_accumulates_in_vehicle_hours_and_resets_after_hour(self):
        first = self._prime_interval(0, 0)
        second = self._prime_interval(0, 1)
        self.assertEqual(first.tts_contribution, 0.5)
        self.assertEqual(first.tts_cumulative, 0.5)
        self.assertEqual(second.tts_cumulative, 1.0)
        self.adapter.hour_complete_sink(hour_event())
        self.assertEqual(self.adapter._tts_cumulative, 0.0)

    def test_hourly_label_selects_filename_and_rows_use_exact_column_order(self):
        event = hour_event(label="2026-11-21-13-00")
        self.adapter._active_hour = 0
        self.adapter._active_output_directory = self.hour_dir.resolve()
        path = self.adapter.hour_complete_sink(event)
        self.assertEqual(path, self.hour_dir / "cF2026-11-21-13-00.xlsx")
        self.assertTrue(path.is_file())
        rows, columns = self.writer.calls[0]
        self.assertEqual(columns, REPORT_COLUMNS)
        self.assertEqual(len(rows), 60)
        self.assertEqual(rows[0]["f_E_in_ref"], 1.0)
        self.assertEqual(rows[0]["f_E_in"], 5.0)
        self.assertEqual(rows[0]["TTS"], 1)
        self.assertEqual(rows[-1]["f_E_in_ref"], 5901.0)

    def test_hourly_accumulators_reset_but_vehicle_tracking_is_not_routing_state(self):
        self.adapter._active_hour = 0
        self.adapter._active_output_directory = self.hour_dir.resolve()
        self.adapter._tts_cumulative = 9.0
        self.adapter.prior_edge_vehicle_ids["f_E_in"].append("carried-vehicle")
        self.adapter.hour_complete_sink(hour_event())
        self.assertEqual(self.adapter._interval_counts["f_E_in"], 0)
        self.assertEqual(self.adapter._tts_cumulative, 0.0)
        self.assertEqual(self.adapter.prior_edge_vehicle_ids["f_E_in"], ["carried-vehicle"])
        self.assertFalse(hasattr(self.adapter, "routing_state"))

    def test_missing_invalid_references_and_missing_measurements_are_rejected(self):
        self._prime_interval(0, 0)
        with self.assertRaisesRegex(GenevaReportError, "keys do not match"):
            self.adapter._validate_value_mapping({}, REFERENCE_FIELDS, "references")
        bad = reference_values()
        bad[REFERENCE_FIELDS[0]] = float("nan")
        with self.assertRaisesRegex(GenevaReportError, "finite and nonnegative"):
            self.adapter._validate_value_mapping(bad, REFERENCE_FIELDS, "references")
        incomplete = interval_event(0, 0, refs=reference_values(), live={})
        with self.assertRaisesRegex(GenevaReportError, "keys do not match"):
            self.adapter.hour_complete_sink(hour_event(intervals=(incomplete,) * 60))

    def test_existing_report_collision_is_rejected_without_second_writer_call(self):
        event = hour_event()
        self.adapter._active_hour = 0
        self.adapter._active_output_directory = self.hour_dir.resolve()
        path = self.adapter.hour_complete_sink(event)
        writer_calls = len(self.writer.calls)
        another = GenevaHourlyReportAdapter(
            network_config=NETWORK_CONFIG,
            run_output_directory=self.run_dir,
            observation_provider=self.observations,
            reference_values_provider=lambda _data, _event: reference_values(),
            writer=self.writer,
        )
        another._active_hour = 0
        another._active_output_directory = self.hour_dir.resolve()
        with self.assertRaisesRegex(FileExistsError, "Refusing to overwrite"):
            another.hour_complete_sink(event)
        self.assertTrue(path.is_file())
        self.assertEqual(len(self.writer.calls), writer_calls)

    def test_missing_or_invalid_step_measurement_propagates(self):
        self.connection.edge_values["E_NS5"] = lambda: (_ for _ in ()).throw(RuntimeError("edge unavailable"))
        with self.assertRaisesRegex(GenevaReportError, "Could not inspect Geneva measurement edges"):
            self.adapter.step_observation(self.session, 0, 0, 0, 0, 0.25)

    def test_writer_failure_is_reported_and_partial_file_removed(self):
        def failing_writer(_file, _rows, _columns):
            raise OSError("disk full")

        adapter = GenevaHourlyReportAdapter(
            network_config=NETWORK_CONFIG,
            run_output_directory=self.run_dir,
            observation_provider=self.observations,
            reference_values_provider=lambda _data, _event: reference_values(),
            writer=failing_writer,
        )
        adapter._active_hour = 0
        adapter._active_output_directory = self.hour_dir.resolve()
        with self.assertRaisesRegex(GenevaReportError, "disk full"):
            adapter.hour_complete_sink(hour_event())
        self.assertFalse((self.hour_dir / "cF2026-11-21-00-00.xlsx").exists())

    def test_report_path_requires_existing_hour_directory_and_safe_label(self):
        (self.run_dir / "hour_00").rmdir()
        self.adapter._active_hour = 0
        self.adapter._active_output_directory = self.hour_dir.resolve()
        with self.assertRaisesRegex(GenevaReportError, "must already exist"):
            self.adapter.hour_complete_sink(hour_event())
        self.hour_dir.mkdir()
        self.adapter._active_hour = 0
        self.adapter._active_output_directory = self.hour_dir.resolve()
        with self.assertRaisesRegex(GenevaReportError, "safe Windows filename"):
            self.adapter.hour_complete_sink(hour_event(label="bad:label"))


if __name__ == "__main__":
    unittest.main()
