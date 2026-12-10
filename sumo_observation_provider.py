"""Session-scoped live observations for the shared SUMO evaluation engine.

The provider performs no aggregation or normalization. The shared engine owns
the existing 0.25-second sample aggregation and DQN adapters own normalization.
"""

from __future__ import annotations

import math
from numbers import Real
from typing import Any

from dqn_evaluation_controllers import TrafficObservation


VSL_EDGE_ID = "N_ES149"
METERS_PER_SECOND_TO_KMH = 3.6


class SumoObservationError(RuntimeError):
    """Raised when a required live SUMO measurement is unavailable or invalid."""


def _measurement(connection: Any, method_name: str, edge_id: str) -> float:
    edge_api = getattr(connection, "edge", None)
    method = getattr(edge_api, method_name, None)
    if not callable(method):
        raise SumoObservationError(
            f"TraCI edge API does not provide {method_name} for edge {edge_id!r}."
        )
    try:
        value = method(edge_id)
    except Exception as exc:
        raise SumoObservationError(
            f"Could not read {method_name} for SUMO edge {edge_id!r}: {exc}"
        ) from exc
    if isinstance(value, bool) or not isinstance(value, Real):
        raise SumoObservationError(
            f"SUMO measurement {method_name} for edge {edge_id!r} must be numeric; "
            f"found {value!r}."
        )
    numeric = float(value)
    if -1e-12 < numeric < 0:
        numeric = 0.0
    if not math.isfinite(numeric) or numeric < 0:
        raise SumoObservationError(
            f"SUMO measurement {method_name} for edge {edge_id!r} must be finite "
            f"and nonnegative; found {value!r}."
        )
    return numeric


class SumoObservationProvider:
    """Read one raw observation from an explicitly supplied session connection.

    ``observe(connection)`` is suitable for direct use. The two callback methods
    match the shared engine's initial- and step-observation callback signatures.
    """

    edge_id = VSL_EDGE_ID

    def observe(self, connection: Any) -> TrafficObservation:
        if connection is None:
            raise SumoObservationError("A session-owned TraCI connection is required.")

        vehicle_count = _measurement(
            connection, "getLastStepVehicleNumber", self.edge_id
        )
        speed_mps = _measurement(
            connection, "getLastStepMeanSpeed", self.edge_id
        )
        occupancy_raw = _measurement(
            connection, "getLastStepOccupancy", self.edge_id
        )
        halting = _measurement(
            connection, "getLastStepHaltingNumber", self.edge_id
        )

        observation = TrafficObservation(
            vehicle_count=vehicle_count,
            mean_speed_kmh=speed_mps * METERS_PER_SECOND_TO_KMH,
            occupancy_raw=occupancy_raw,
            average_halting=halting,
            maximum_halting=halting,
        )
        try:
            observation.validated_values()
        except ValueError as exc:
            raise SumoObservationError(
                f"Invalid live observation for SUMO edge {self.edge_id!r}: {exc}"
            ) from exc
        return observation

    @staticmethod
    def _session_connection(session: Any) -> Any:
        connection = getattr(session, "connection", None)
        if connection is None:
            raise SumoObservationError(
                "The supplied simulation session has no active owned TraCI connection."
            )
        return connection

    def initial_observation(
        self,
        session: Any,
        hour_index: int,
        demand_row_index: int,
        global_time_seconds: float,
    ) -> TrafficObservation:
        """Read an instantaneous sample before the first simulation step."""
        return self.observe(self._session_connection(session))

    def step_observation(
        self,
        session: Any,
        hour_index: int,
        minute_index: int,
        demand_row_index: int,
        step_index: int,
        sample_time_seconds: float,
    ) -> TrafficObservation:
        """Read one sample; the engine aggregates samples at its configured cadence."""
        return self.observe(self._session_connection(session))

