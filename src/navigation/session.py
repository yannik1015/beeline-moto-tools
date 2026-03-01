"""Navigation session — tick-based command batching."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable

from ..ble import protocol as proto
from ..types import RouteStatus
from .geo import forward_bearing, haversine_distance
from .sources import Position, PositionSource

logger = logging.getLogger(__name__)


class NavigationSession:
    """Continuously sends compass navigation data to the device."""

    def __init__(
        self,
        destination: Position,
        position_source: PositionSource,
        send: Callable[[bytes], Awaitable[None]],
        tick_interval: float = 1.0,
    ) -> None:
        self._destination = destination
        self._position_source = position_source
        self._send = send
        self._tick_interval = tick_interval
        self._task: asyncio.Task[None] | None = None
        self._ride_start_ts: float | None = None
        self._last_tick_ts: float | None = None
        self._last_position: Position | None = None
        self._total_distance_m = 0.0
        self._initial_distance_to_dest: float | None = None

    @property
    def active(self) -> bool:
        return self._task is not None and not self._task.done()

    async def _tick(self) -> None:
        now = time.monotonic()
        pos = self._position_source.get_position()
        if pos is None:
            return

        bearing = forward_bearing(
            pos.latitude, pos.longitude,
            self._destination.latitude, self._destination.longitude,
        )
        distance_to_dest = haversine_distance(
            pos.latitude, pos.longitude,
            self._destination.latitude, self._destination.longitude,
        )

        if self._initial_distance_to_dest is None and distance_to_dest > 0:
            self._initial_distance_to_dest = distance_to_dest

        if self._last_position is not None:
            delta = haversine_distance(
                self._last_position.latitude, self._last_position.longitude,
                pos.latitude, pos.longitude,
            )
            if delta > 0:
                self._total_distance_m += delta
        self._last_position = pos

        elapsed_s = 0
        if self._ride_start_ts is not None:
            elapsed_s = max(0, int(now - self._ride_start_ts))
        avg_speed = 0.0
        if elapsed_s > 0:
            avg_speed = self._total_distance_m / elapsed_s

        try:
            await self._send(proto.set_end_ride_button(False))
            await self._send(proto.set_bearing(bearing))
            await self._send(proto.set_distance(distance_to_dest))
            await self._send(proto.set_distance_to_destination(distance_to_dest))
            await self._send(proto.set_route_status(RouteStatus.ON_ROUTE))
            await self._send(proto.clear_eta())
            await self._send(proto.set_time_remaining(0, 0))
            if self._initial_distance_to_dest:
                progress = 1.0 - (distance_to_dest / self._initial_distance_to_dest)
                progress = max(0.0, min(1.0, progress))
                await self._send(proto.set_route_progress(progress))
            await self._send(proto.set_waypoint_info(1, 1))
            if pos.heading is not None:
                gps_speed = pos.speed if pos.speed is not None else 0.0
                await self._send(proto.set_gps_bearing(pos.heading, 10, gps_speed))
            if pos.speed is not None:
                await self._send(proto.set_speed(pos.speed))
            await self._send(
                proto.set_current_ride_stats(
                    int(round(self._total_distance_m)),
                    0,
                    int(round(avg_speed * 100)),
                    elapsed_s,
                )
            )
        except Exception:
            logger.debug("Navigation send failed", exc_info=True)

    async def start(self) -> None:
        """Start the navigation session tick loop."""
        if self.active:
            return
        self._ride_start_ts = time.monotonic()
        self._last_tick_ts = self._ride_start_ts
        self._last_position = None
        self._total_distance_m = 0.0
        self._initial_distance_to_dest = None
        await self._send(proto.set_route_status(RouteStatus.ON_ROUTE))
        self._task = asyncio.ensure_future(self._run_loop())

    async def stop(self) -> None:
        """Stop the navigation session and send cleanup commands."""
        if not self.active:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None
        try:
            await self._send(proto.set_route_status(RouteStatus.OFF_ROUTE_REROUTE_DISABLED))
        except Exception:
            logger.debug("Navigation stop send failed", exc_info=True)

    async def _run_loop(self) -> None:
        """Internal tick loop — runs until cancelled."""
        while True:
            await asyncio.sleep(self._tick_interval)
            await self._tick()
