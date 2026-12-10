"""Unit tests for the standalone evaluation dataset clock."""

import math
import unittest

from evaluation_dataset_clock import (
    DEMAND_INTERVAL_COUNT,
    SIMULATION_DURATION_SECONDS,
    TERMINAL_OBSERVATION_INDEX,
    EvaluationDatasetClock,
)


class EvaluationDatasetClockTests(unittest.TestCase):
    def setUp(self):
        self.clock = EvaluationDatasetClock()

    def test_all_demand_intervals_map_to_one_unique_row(self):
        rows = [
            self.clock.demand_row_at(minute * 60)
            for minute in range(DEMAND_INTERVAL_COUNT)
        ]
        self.assertEqual(rows, list(range(DEMAND_INTERVAL_COUNT)))
        self.assertEqual(len(set(rows)), DEMAND_INTERVAL_COUNT)

    def test_required_hour_minute_examples(self):
        examples = [
            ((0, 0), 0),
            ((0, 59), 59),
            ((1, 0), 60),
            ((12, 30), 750),
            ((23, 59), 1439),
        ]
        for (hour, minute), expected_row in examples:
            with self.subTest(hour=hour, minute=minute):
                self.assertEqual(
                    self.clock.demand_row_for_hour_minute(hour, minute),
                    expected_row,
                )

    def test_half_open_interval_boundary_selects_next_row(self):
        self.assertEqual(self.clock.demand_row_at(0), 0)
        self.assertEqual(self.clock.demand_row_at(59.75), 0)
        self.assertEqual(self.clock.demand_row_at(60), 1)
        self.assertEqual(self.clock.demand_row_at(120), 2)

    def test_every_hour_boundary_maps_to_next_global_row(self):
        for hour in range(1, 24):
            with self.subTest(hour=hour):
                self.assertEqual(
                    self.clock.demand_row_at(hour * 3600), hour * 60
                )
                self.assertEqual(
                    self.clock.demand_row_for_hour_minute(hour, 0), hour * 60
                )

    def test_hour_transition_does_not_reset_to_row_zero(self):
        self.assertEqual(self.clock.demand_row_at(3599.75), 59)
        self.assertEqual(self.clock.demand_row_at(3600), 60)
        self.assertNotEqual(self.clock.demand_row_at(3600), 0)

    def test_fractional_simulation_times_map_consistently(self):
        cases = (
            (0.25, 0),
            (59.75, 0),
            (60.25, 1),
            (86399.75, 1439),
        )
        for simulation_time, expected_row in cases:
            with self.subTest(simulation_time=simulation_time):
                self.assertEqual(
                    self.clock.demand_row_at(simulation_time), expected_row
                )

    def test_repeated_requests_are_deterministic(self):
        requested_times = (0, 60, 3600, 45000, 86399.75, 86400)
        for simulation_time in requested_times:
            with self.subTest(simulation_time=simulation_time):
                first = self.clock.demand_row_at(simulation_time)
                second = self.clock.demand_row_at(simulation_time)
                self.assertEqual(first, second)

    def test_terminal_boundary_is_not_a_demand_row(self):
        self.assertEqual(SIMULATION_DURATION_SECONDS, 86400)
        self.assertEqual(TERMINAL_OBSERVATION_INDEX, 1440)
        self.assertIsNone(self.clock.demand_row_at(86400))
        self.assertTrue(self.clock.is_terminal_time(86400))
        self.assertFalse(self.clock.is_terminal_time(86399.75))

    def test_index_1440_is_never_returned_as_a_demand_row(self):
        demand_rows = [
            self.clock.demand_row_at(minute * 60)
            for minute in range(DEMAND_INTERVAL_COUNT)
        ]
        self.assertNotIn(TERMINAL_OBSERVATION_INDEX, demand_rows)
        self.assertIsNone(self.clock.demand_row_at(SIMULATION_DURATION_SECONDS))

    def test_invalid_hours_and_minutes_are_rejected(self):
        for hour in (-1, 24):
            with self.subTest(hour=hour):
                with self.assertRaises(ValueError):
                    self.clock.demand_row_for_hour_minute(hour, 0)
        for minute in (-1, 60):
            with self.subTest(minute=minute):
                with self.assertRaises(ValueError):
                    self.clock.demand_row_for_hour_minute(0, minute)

    def test_non_integer_hour_or_minute_is_rejected(self):
        with self.assertRaises(TypeError):
            self.clock.demand_row_for_hour_minute(1.0, 0)
        with self.assertRaises(TypeError):
            self.clock.demand_row_for_hour_minute(0, 1.0)
        with self.assertRaises(TypeError):
            self.clock.demand_row_for_hour_minute(True, 0)

    def test_invalid_simulation_times_are_rejected(self):
        for simulation_time in (-0.25, 86400.25):
            with self.subTest(simulation_time=simulation_time):
                with self.assertRaises(ValueError):
                    self.clock.demand_row_at(simulation_time)
        for simulation_time in (math.nan, math.inf, -math.inf):
            with self.subTest(simulation_time=simulation_time):
                with self.assertRaises(ValueError):
                    self.clock.demand_row_at(simulation_time)
        for simulation_time in ("60", True, None):
            with self.subTest(simulation_time=simulation_time):
                with self.assertRaises(TypeError):
                    self.clock.demand_row_at(simulation_time)


if __name__ == "__main__":
    unittest.main()
