"""Deterministic mapping from evaluation simulation time to dataset demand rows.

The configured evaluation covers 24 hours as 1,440 half-open, 60-second
demand intervals. Dataset row 1,440 is reserved for the terminal observation;
it is never returned as an active demand row.

This module is deliberately independent of SUMO, TraCI, project configuration,
and file I/O so all evaluation controllers can share the same clock contract.
"""

from __future__ import annotations

import math
from numbers import Real


HOURS_PER_EVALUATION = 24
MINUTES_PER_HOUR = 60
DEMAND_INTERVAL_SECONDS = 60
SIMULATION_STEP_SECONDS = 0.25
SIMULATION_DURATION_SECONDS = HOURS_PER_EVALUATION * 60 * 60
DEMAND_INTERVAL_COUNT = SIMULATION_DURATION_SECONDS // DEMAND_INTERVAL_SECONDS
TERMINAL_OBSERVATION_INDEX = DEMAND_INTERVAL_COUNT


class EvaluationDatasetClock:
    """Map hour/minute coordinates or simulation time to a demand row.

    ``demand_row_at`` returns ``None`` exactly at the terminal boundary
    (86,400 seconds). The terminal observation is exposed separately through
    ``terminal_observation_index``.
    """

    hours_per_evaluation = HOURS_PER_EVALUATION
    minutes_per_hour = MINUTES_PER_HOUR
    demand_interval_seconds = DEMAND_INTERVAL_SECONDS
    simulation_step_seconds = SIMULATION_STEP_SECONDS
    simulation_duration_seconds = SIMULATION_DURATION_SECONDS
    demand_interval_count = DEMAND_INTERVAL_COUNT
    terminal_observation_index = TERMINAL_OBSERVATION_INDEX

    def demand_row_for_hour_minute(self, hour_index: int, minute_index: int) -> int:
        """Return the demand row for a zero-based hour and minute."""
        if isinstance(hour_index, bool) or not isinstance(hour_index, int):
            raise TypeError("hour_index must be an integer.")
        if isinstance(minute_index, bool) or not isinstance(minute_index, int):
            raise TypeError("minute_index must be an integer.")
        if not 0 <= hour_index < self.hours_per_evaluation:
            raise ValueError(
                f"hour_index must be in [0, {self.hours_per_evaluation - 1}]."
            )
        if not 0 <= minute_index < self.minutes_per_hour:
            raise ValueError(
                f"minute_index must be in [0, {self.minutes_per_hour - 1}]."
            )

        row_index = hour_index * self.minutes_per_hour + minute_index
        if row_index >= self.demand_interval_count:
            raise RuntimeError("Computed row is outside the demand interval range.")
        return row_index

    def demand_row_at(self, simulation_time_seconds: Real) -> int | None:
        """Return the active demand row at simulation time.

        Demand intervals are half-open: row ``n`` applies on
        ``[n * 60, (n + 1) * 60)``. At exactly the 24-hour boundary there is
        no active demand interval, so this method returns ``None``.
        """
        if isinstance(simulation_time_seconds, bool) or not isinstance(
            simulation_time_seconds, Real
        ):
            raise TypeError("simulation_time_seconds must be a finite number.")

        simulation_time = float(simulation_time_seconds)
        if not math.isfinite(simulation_time):
            raise ValueError("simulation_time_seconds must be finite.")
        if simulation_time < 0:
            raise ValueError("simulation_time_seconds cannot be negative.")
        if simulation_time > self.simulation_duration_seconds:
            raise ValueError(
                "simulation_time_seconds cannot exceed "
                f"{self.simulation_duration_seconds} seconds."
            )
        if simulation_time == self.simulation_duration_seconds:
            return None

        row_index = math.floor(simulation_time / self.demand_interval_seconds)
        if not 0 <= row_index < self.demand_interval_count:
            raise RuntimeError("Computed row is outside the demand interval range.")
        return row_index

    def is_terminal_time(self, simulation_time_seconds: Real) -> bool:
        """Return whether the supplied valid time is the 24-hour boundary."""
        return (
            self.demand_row_at(simulation_time_seconds) is None
        )
