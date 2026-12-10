"""Session-scoped VSL speed application for the existing N_ES149 edge."""

from __future__ import annotations

import math
from numbers import Real
from typing import Any


VSL_EDGE_ID = "N_ES149"
ALLOWED_VSL_SPEEDS_KMH = (60, 80, 100, 120)
KMH_PER_MPS = 3.6


class SumoVSLAdapterError(RuntimeError):
    """Raised when a selected VSL cannot be applied to the configured edge."""


class SumoVSLAdapter:
    """Apply a permitted VSL to every lane of N_ES149 using one connection."""

    edge_id = VSL_EDGE_ID

    @staticmethod
    def _validated_speed(speed_kmh: Any) -> int:
        if isinstance(speed_kmh, bool) or not isinstance(speed_kmh, Real):
            raise ValueError("VSL speed must be one of 60, 80, 100, or 120 km/h.")
        numeric = float(speed_kmh)
        if not math.isfinite(numeric) or numeric not in ALLOWED_VSL_SPEEDS_KMH:
            raise ValueError(
                "VSL speed must be one of 60, 80, 100, or 120 km/h; "
                f"found {speed_kmh!r}."
            )
        return int(numeric)

    @staticmethod
    def _session_connection(session: Any) -> Any:
        connection = getattr(session, "connection", None)
        if connection is None:
            raise SumoVSLAdapterError(
                "The supplied simulation session has no active owned TraCI connection."
            )
        return connection

    def apply(self, connection: Any, speed_kmh: Any) -> None:
        """Apply one allowed speed to all lanes using the supplied connection."""
        speed = self._validated_speed(speed_kmh)
        if connection is None:
            raise SumoVSLAdapterError("A session-owned TraCI connection is required.")

        edge_api = getattr(connection, "edge", None)
        get_lane_number = getattr(edge_api, "getLaneNumber", None)
        if not callable(get_lane_number):
            raise SumoVSLAdapterError("TraCI edge API does not provide getLaneNumber().")
        try:
            lane_count = get_lane_number(self.edge_id)
        except Exception as exc:
            raise SumoVSLAdapterError(
                f"Could not read the lane count for VSL edge {self.edge_id!r}: {exc}"
            ) from exc
        if isinstance(lane_count, bool) or not isinstance(lane_count, int) or lane_count <= 0:
            raise SumoVSLAdapterError(
                f"VSL edge {self.edge_id!r} has no available lanes."
            )

        lane_api = getattr(connection, "lane", None)
        set_max_speed = getattr(lane_api, "setMaxSpeed", None)
        if not callable(set_max_speed):
            raise SumoVSLAdapterError("TraCI lane API does not provide setMaxSpeed().")
        get_edge_id = getattr(lane_api, "getEdgeID", None)
        if not callable(get_edge_id):
            raise SumoVSLAdapterError("TraCI lane API does not provide getEdgeID().")

        lane_ids = [f"{self.edge_id}_{index}" for index in range(lane_count)]
        for lane_id in lane_ids:
            try:
                owning_edge = get_edge_id(lane_id)
            except Exception as exc:
                raise SumoVSLAdapterError(
                    f"Could not discover lane {lane_id!r} for VSL edge "
                    f"{self.edge_id!r}: {exc}"
                ) from exc
            if owning_edge != self.edge_id:
                raise SumoVSLAdapterError(
                    f"Discovered lane {lane_id!r} belongs to {owning_edge!r}, "
                    f"not VSL edge {self.edge_id!r}."
                )

        speed_mps = speed / KMH_PER_MPS
        for lane_id in lane_ids:
            try:
                set_max_speed(lane_id, speed_mps)
            except Exception as exc:
                raise SumoVSLAdapterError(
                    f"Could not apply {speed} km/h to lane {lane_id!r} of edge "
                    f"{self.edge_id!r}; earlier lanes may already have been updated: {exc}"
                ) from exc

    def apply_to_session(self, session: Any, speed_kmh: Any) -> None:
        """Shared-engine VSL callback: ``(session, speed_kmh) -> None``."""
        self.apply(self._session_connection(session), speed_kmh)

    def __call__(self, session: Any, speed_kmh: Any) -> None:
        """Allow the adapter instance to be passed directly as engine callback."""
        self.apply_to_session(session, speed_kmh)

