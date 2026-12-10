"""Isolated mock tests for SUMO live observations."""

from __future__ import annotations

import math
import unittest

from dqn_evaluation_controllers import (
    AdaptiveCongestionDQNAdapter,
    ImprovedDQNAdapter,
    OriginalDQNAdapter,
    StabilityAwareDQNAdapter,
    TrafficObservation,
)
from shared_sumo_evaluation_engine import _ObservationAccumulator
from sumo_observation_provider import (
    SumoObservationError,
    SumoObservationProvider,
    VSL_EDGE_ID,
)


class FakeEdgeAPI:
    def __init__(self, values=None, error_methods=None):
        self.values = values or {}
        self.error_methods = error_methods or {}
        self.calls = []

    def _read(self, method, edge_id):
        self.calls.append((method, edge_id))
        if edge_id != VSL_EDGE_ID:
            raise AssertionError(f"Unexpected edge requested: {edge_id}")
        if method in self.error_methods:
            raise self.error_methods[method]
        return self.values[method]

    def getLastStepVehicleNumber(self, edge_id):
        return self._read("getLastStepVehicleNumber", edge_id)

    def getLastStepMeanSpeed(self, edge_id):
        return self._read("getLastStepMeanSpeed", edge_id)

    def getLastStepOccupancy(self, edge_id):
        return self._read("getLastStepOccupancy", edge_id)

    def getLastStepHaltingNumber(self, edge_id):
        return self._read("getLastStepHaltingNumber", edge_id)


class FakeConnection:
    def __init__(self, values=None, error_methods=None):
        self.edge = FakeEdgeAPI(values, error_methods)


class FakeSession:
    def __init__(self, connection):
        self.connection = connection


class SumoObservationProviderTests(unittest.TestCase):
    def setUp(self):
        self.provider = SumoObservationProvider()

    def connection(self, *, vehicles=12, speed_mps=10, occupancy=37.5, halting=4):
        return FakeConnection({
            "getLastStepVehicleNumber": vehicles,
            "getLastStepMeanSpeed": speed_mps,
            "getLastStepOccupancy": occupancy,
            "getLastStepHaltingNumber": halting,
        })

    def test_reads_expected_edge_and_all_raw_measurements(self):
        connection = self.connection()
        observation = self.provider.observe(connection)
        self.assertEqual(observation.vehicle_count, 12)
        self.assertEqual(observation.mean_speed_kmh, 36.0)
        self.assertEqual(observation.occupancy_raw, 37.5)
        self.assertEqual(observation.average_halting, 4)
        self.assertEqual(observation.maximum_halting, 4)
        self.assertEqual(
            connection.edge.calls,
            [
                ("getLastStepVehicleNumber", "N_ES149"),
                ("getLastStepMeanSpeed", "N_ES149"),
                ("getLastStepOccupancy", "N_ES149"),
                ("getLastStepHaltingNumber", "N_ES149"),
            ],
        )

    def test_initial_callback_reads_instantaneously_from_owned_connection(self):
        connection = self.connection(vehicles=3, speed_mps=5, occupancy=12, halting=2)
        result = self.provider.initial_observation(
            FakeSession(connection), 0, 0, 0
        )
        self.assertEqual(result, TrafficObservation(3, 18, 12, 2, 2))
        self.assertEqual(len(connection.edge.calls), 4)

    def test_step_callback_returns_one_raw_sample_without_aggregation(self):
        connection = self.connection(vehicles=8, speed_mps=4, occupancy=11, halting=6)
        result = self.provider.step_observation(
            FakeSession(connection), 2, 7, 127, 93, 4807.25
        )
        self.assertEqual(result, TrafficObservation(8, 14.4, 11, 6, 6))
        self.assertEqual(len(connection.edge.calls), 4)

    def test_engine_accumulator_computes_average_and_maximum_halting(self):
        samples = [
            self.provider.observe(self.connection(vehicles=2, speed_mps=10, occupancy=20, halting=1)),
            self.provider.observe(self.connection(vehicles=4, speed_mps=20, occupancy=40, halting=5)),
            self.provider.observe(self.connection(vehicles=0, speed_mps=0, occupancy=60, halting=3)),
        ]
        accumulator = _ObservationAccumulator()
        for sample in samples:
            accumulator.add(sample)
        result = accumulator.value()
        self.assertEqual(result.vehicle_count, 2.0)
        self.assertEqual(result.mean_speed_kmh, 54.0)
        self.assertEqual(result.occupancy_raw, 40.0)
        self.assertEqual(result.average_halting, 3.0)
        self.assertEqual(result.maximum_halting, 5.0)

    def test_observation_builds_states_for_all_four_family_adapters(self):
        observation = self.provider.observe(
            self.connection(vehicles=20, speed_mps=10, occupancy=40, halting=6)
        )
        self.assertEqual(OriginalDQNAdapter().build_state(observation), (1.0, 0.3))
        self.assertEqual(
            ImprovedDQNAdapter().build_state(observation), (1.0, 0.3, 0.4, 0.6)
        )
        self.assertEqual(
            StabilityAwareDQNAdapter().build_state(observation),
            (1.0, 0.3, 0.4, 0.6),
        )
        self.assertEqual(
            AdaptiveCongestionDQNAdapter().build_state(observation),
            (20 / 23, 0.3, 1.0, 0.6),
        )

    def test_invalid_and_unavailable_measurements_are_rejected(self):
        for invalid in (-1, math.nan, math.inf, True, None, "bad"):
            with self.subTest(invalid=invalid):
                connection = self.connection()
                connection.edge.values["getLastStepVehicleNumber"] = invalid
                with self.assertRaises(SumoObservationError):
                    self.provider.observe(connection)

        unavailable = self.connection()
        unavailable.edge.error_methods["getLastStepMeanSpeed"] = RuntimeError(
            "edge not available"
        )
        with self.assertRaisesRegex(SumoObservationError, "edge not available"):
            self.provider.observe(unavailable)

    def test_subnormal_negative_occupancy_clamped_to_zero(self):
        for subnormal in (-1e-17, -8.452804374971451e-18):
            with self.subTest(subnormal=subnormal):
                connection = self.connection(occupancy=subnormal)
                observation = self.provider.observe(connection)
                self.assertEqual(observation.occupancy_raw, 0.0)

    def test_genuine_negative_occupancy_is_rejected(self):
        for genuine_negative in (-0.01, -1.0):
            with self.subTest(genuine_negative=genuine_negative):
                connection = self.connection(occupancy=genuine_negative)
                with self.assertRaises(SumoObservationError):
                    self.provider.observe(connection)

    def test_valid_occupancy_remains_unchanged(self):
        for valid in (0.0, 15.5, 37.5, 100.0):
            with self.subTest(valid=valid):
                connection = self.connection(occupancy=valid)
                observation = self.provider.observe(connection)
                self.assertEqual(observation.occupancy_raw, valid)

    def test_missing_active_connection_is_rejected(self):
        with self.assertRaisesRegex(SumoObservationError, "no active owned"):
            self.provider.initial_observation(FakeSession(None), 0, 0, 0)

    def test_provider_uses_only_the_explicit_connection(self):
        connection = self.connection()
        self.provider.observe(connection)
        self.assertFalse(hasattr(self.provider, "traci"))
        self.assertIsNotNone(connection.edge.calls)


if __name__ == "__main__":
    unittest.main()
