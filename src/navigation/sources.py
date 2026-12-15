"""Position data sources for navigation."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable
from typing import Protocol


@dataclass(frozen=True)
class Position:
    latitude: float
    longitude: float
    speed: float | None = None    # m/s
    heading: float | None = None  # degrees


class PositionSource(Protocol):
    def get_position(self) -> Position | None: ...


class ManualPositionSource:
    """In-memory position source for testing and manual input."""

    def __init__(self) -> None:
        self._position: Position | None = None

    def set_position(self, position: Position) -> None:
        self._position = position

    def get_position(self) -> Position | None:
        return self._position


class LocationProviderPositionSource:
    """Adapts a geomagnetics provider's location into a PositionSource."""

    def __init__(
        self,
        get_location: Callable[[], tuple[float, float, float] | None],
        get_speed_heading: Callable[[], tuple[float | None, float | None]] | None = None,
    ) -> None:
        self._get_location = get_location
        self._get_speed_heading = get_speed_heading

    def get_position(self) -> Position | None:
        loc = self._get_location()
        if loc is None:
            return None
        lat, lon, _alt = loc
        speed, heading = (None, None)
        if self._get_speed_heading:
            speed, heading = self._get_speed_heading()
        return Position(latitude=lat, longitude=lon, speed=speed, heading=heading)


class FallbackPositionSource:
    """Prefers manual position, falls back to primary."""

    def __init__(self, manual: ManualPositionSource, primary: PositionSource) -> None:
        self._manual = manual
        self._primary = primary

    def get_position(self) -> Position | None:
        manual = self._manual.get_position()
        if manual is not None:
            return manual
        return self._primary.get_position()
