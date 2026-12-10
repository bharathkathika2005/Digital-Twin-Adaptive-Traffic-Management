"""Isolated mock tests for the N_ES149 SUMO VSL adapter."""

from __future__ import annotations

import math
import unittest

from sumo_vsl_adapter import (
    ALLOWED_VSL_SPEEDS_KMH,
    SumoVSLAdapter,
    SumoVSLAdapterError,
    VSL_EDGE_ID,
)


class FakeEdgeAPI:
    def __init__(self, lanes=None, error=None):
        self.lanes = ["N_ES149_0", "N_ES149_1"] if lanes is None else lanes
        self.error = error
        self.calls = []

    def getLaneNumber(self, edge_id):
        self.calls.append(edge_id)
        if self.error:
            raise self.error
        if edge_id != VSL_EDGE_ID:
            raise AssertionError(f"Unexpected edge requested: {edge_id}")
        if self.lanes is None:
            return None
        return len(self.lanes)


class FakeLaneAPI:
    def __init__(self, error_lane=None):
        self.error_lane = error_lane
        self.calls = []
        self.edge_id_calls = []

    def getEdgeID(self, lane_id):
        self.edge_id_calls.append(lane_id)
        if not lane_id.startswith("N_ES149_"):
            raise RuntimeError("lane does not exist")
        return VSL_EDGE_ID

    def setMaxSpeed(self, lane_id, speed_mps):
        if lane_id == self.error_lane:
            raise RuntimeError("lane update failed")
        self.calls.append((lane_id, speed_mps))


class FakeConnection:
    def __init__(self, lanes=None, edge_error=None, error_lane=None):
        self.edge = FakeEdgeAPI(lanes, edge_error)
        self.lane = FakeLaneAPI(error_lane)


class FakeSession:
    def __init__(self, connection):
        self.connection = connection


class SumoVSLAdapterTests(unittest.TestCase):
    def setUp(self):
        self.adapter = SumoVSLAdapter()

    def test_all_four_speeds_are_converted_and_applied_to_every_edge_lane(self):
        for speed_kmh in ALLOWED_VSL_SPEEDS_KMH:
            with self.subTest(speed_kmh=speed_kmh):
                connection = FakeConnection()
                self.adapter.apply(connection, speed_kmh)
                self.assertEqual(connection.edge.calls, ["N_ES149"])
                self.assertEqual(
                    connection.lane.edge_id_calls, ["N_ES149_0", "N_ES149_1"]
                )
                self.assertEqual(
                    connection.lane.calls,
                    [
                        ("N_ES149_0", speed_kmh / 3.6),
                        ("N_ES149_1", speed_kmh / 3.6),
                    ],
                )

    def test_engine_callback_uses_the_session_owned_connection(self):
        connection = FakeConnection()
        self.adapter(FakeSession(connection), 80)
        self.assertEqual(connection.lane.calls, [
            ("N_ES149_0", 80 / 3.6),
            ("N_ES149_1", 80 / 3.6),
        ])

    def test_invalid_speeds_are_rejected_before_traci_calls(self):
        for invalid in (0, 50, 60.5, 140, math.nan, math.inf, True, "80"):
            with self.subTest(invalid=invalid):
                connection = FakeConnection()
                with self.assertRaises(ValueError):
                    self.adapter.apply(connection, invalid)
                self.assertEqual(connection.edge.calls, [])
                self.assertEqual(connection.lane.calls, [])

    def test_missing_lanes_are_rejected(self):
        connection = FakeConnection(lanes=[])
        with self.assertRaisesRegex(SumoVSLAdapterError, "no available lanes"):
            self.adapter.apply(connection, 60)
        self.assertEqual(connection.lane.calls, [])

        connection = FakeConnection()
        connection.edge.lanes = None
        with self.assertRaisesRegex(SumoVSLAdapterError, "no available lanes"):
            self.adapter.apply(connection, 60)
        self.assertEqual(connection.lane.calls, [])

    def test_lane_discovery_failure_is_reported(self):
        connection = FakeConnection(edge_error=RuntimeError("edge query failed"))
        with self.assertRaisesRegex(SumoVSLAdapterError, "edge query failed"):
            self.adapter.apply(connection, 100)
        self.assertEqual(connection.lane.calls, [])

    def test_discovered_lane_must_belong_to_the_configured_edge(self):
        connection = FakeConnection(lanes=["N_ES149_0"])
        connection.lane.getEdgeID = lambda lane_id: "OTHER_EDGE"
        with self.assertRaisesRegex(SumoVSLAdapterError, "belongs to 'OTHER_EDGE'"):
            self.adapter.apply(connection, 60)
        self.assertEqual(connection.lane.calls, [])

    def test_lane_ownership_lookup_failure_is_reported(self):
        connection = FakeConnection(lanes=["N_ES149_0"])
        connection.lane.getEdgeID = lambda lane_id: (_ for _ in ()).throw(
            RuntimeError("lane lookup failed")
        )
        with self.assertRaisesRegex(SumoVSLAdapterError, "lane lookup failed"):
            self.adapter.apply(connection, 60)
        self.assertEqual(connection.lane.calls, [])

    def test_lane_update_failure_identifies_lane_and_possible_partial_update(self):
        connection = FakeConnection(error_lane="N_ES149_1")
        with self.assertRaisesRegex(SumoVSLAdapterError, "N_ES149_1") as raised:
            self.adapter.apply(connection, 120)
        self.assertIn("earlier lanes may already have been updated", str(raised.exception))
        self.assertEqual(connection.lane.calls, [("N_ES149_0", 120 / 3.6)])

    def test_missing_session_connection_and_none_connection_are_rejected(self):
        with self.assertRaisesRegex(SumoVSLAdapterError, "no active owned"):
            self.adapter(FakeSession(None), 60)
        with self.assertRaisesRegex(SumoVSLAdapterError, "session-owned"):
            self.adapter.apply(None, 60)

    def test_adapter_uses_no_module_global_traci_api(self):
        connection = FakeConnection()
        self.adapter.apply(connection, 60)
        self.assertFalse(hasattr(self.adapter, "traci"))
        self.assertEqual(connection.edge.calls, ["N_ES149"])


if __name__ == "__main__":
    unittest.main()
