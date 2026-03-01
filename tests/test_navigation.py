"""Tests for the navigation snapshot pipeline."""

import asyncio
import math

from src.ble import protocol as proto
from src.navigation.geo import forward_bearing, haversine_distance
from src.navigation.session import NavigationSession
from src.navigation.sources import (
    FallbackPositionSource,
    LocationProviderPositionSource,
    ManualPositionSource,
    Position,
)
from src.types import RouteStatus


class TestHaversineDistance:
    def test_same_point(self):
        assert haversine_distance(51.5074, -0.1278, 51.5074, -0.1278) == 0.0

    def test_london_to_paris(self):
        # London (51.5074, -0.1278) to Paris (48.8566, 2.3522)
        # Expected: ~343 km
        d = haversine_distance(51.5074, -0.1278, 48.8566, 2.3522)
        assert 340_000 < d < 346_000

    def test_short_distance(self):
        # ~111 m (0.001 degree latitude at equator)
        d = haversine_distance(0.0, 0.0, 0.001, 0.0)
        assert 110 < d < 112

    def test_antipodal(self):
        # North pole to south pole: ~20,004 km
        d = haversine_distance(90, 0, -90, 0)
        assert 20_000_000 < d < 20_010_000


class TestForwardBearing:
    def test_due_north(self):
        b = forward_bearing(0.0, 0.0, 1.0, 0.0)
        assert abs(b - 0.0) < 0.1

    def test_due_east(self):
        b = forward_bearing(0.0, 0.0, 0.0, 1.0)
        assert abs(b - 90.0) < 0.1

    def test_due_south(self):
        b = forward_bearing(1.0, 0.0, 0.0, 0.0)
        assert abs(b - 180.0) < 0.1

    def test_due_west(self):
        b = forward_bearing(0.0, 0.0, 0.0, -1.0)
        assert abs(b - 270.0) < 0.1

    def test_same_point(self):
        # Undefined; implementation should return 0
        assert forward_bearing(0.0, 0.0, 0.0, 0.0) == 0.0

    def test_london_to_paris(self):
        # Roughly 150-160 degrees (south-southeast)
        b = forward_bearing(51.5074, -0.1278, 48.8566, 2.3522)
        assert 148 < b < 152


class TestManualPositionSource:
    def test_initially_none(self):
        src = ManualPositionSource()
        assert src.get_position() is None

    def test_set_and_get(self):
        src = ManualPositionSource()
        pos = Position(latitude=51.5, longitude=-0.1)
        src.set_position(pos)
        assert src.get_position() == pos

    def test_overwrite(self):
        src = ManualPositionSource()
        src.set_position(Position(latitude=1.0, longitude=2.0))
        src.set_position(Position(latitude=3.0, longitude=4.0))
        pos = src.get_position()
        assert pos is not None
        assert pos.latitude == 3.0

    def test_position_with_speed(self):
        pos = Position(latitude=0.0, longitude=0.0, speed=10.5)
        assert pos.speed == 10.5
        assert pos.heading is None


class TestLocationProviderPositionSource:
    def test_returns_none_when_no_location(self):
        src = LocationProviderPositionSource(lambda: None)
        assert src.get_position() is None

    def test_converts_location_without_speed_heading(self):
        src = LocationProviderPositionSource(lambda: (1.0, 2.0, 3.0))
        pos = src.get_position()
        assert pos is not None
        assert pos.latitude == 1.0
        assert pos.longitude == 2.0
        assert pos.speed is None
        assert pos.heading is None

    def test_includes_speed_heading_when_available(self):
        src = LocationProviderPositionSource(
            lambda: (1.0, 2.0, 3.0),
            lambda: (4.5, 270.0),
        )
        pos = src.get_position()
        assert pos is not None
        assert pos.speed == 4.5
        assert pos.heading == 270.0


class TestFallbackPositionSource:
    def test_returns_primary_when_no_manual(self):
        manual = ManualPositionSource()
        primary = LocationProviderPositionSource(lambda: (1.0, 2.0, 0.0))
        src = FallbackPositionSource(manual, primary)
        pos = src.get_position()
        assert pos is not None
        assert pos.latitude == 1.0

    def test_returns_manual_when_set(self):
        manual = ManualPositionSource()
        manual.set_position(Position(latitude=10.0, longitude=20.0))
        primary = LocationProviderPositionSource(lambda: (1.0, 2.0, 0.0))
        src = FallbackPositionSource(manual, primary)
        pos = src.get_position()
        assert pos is not None
        assert pos.latitude == 10.0
        assert pos.longitude == 20.0

    def test_returns_none_when_both_missing(self):
        manual = ManualPositionSource()
        primary = LocationProviderPositionSource(lambda: None)
        src = FallbackPositionSource(manual, primary)
        assert src.get_position() is None


class TestNavigationSessionTick:
    """Test that a single tick produces the expected command batch."""

    def _run(self, coro):
        return asyncio.run(coro)

    def test_tick_sends_bearing_distance_route_status(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        # Standing at origin, destination is 1 degree north
        source.set_position(Position(latitude=0.0, longitude=0.0))
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
        )

        self._run(session._tick())

        # Should send end_ride_button, bearing, distance, distance_to_dest, route_status,
        # eta, time_remaining, progress, waypoint_info, ride_stats
        assert len(sent) == 10
        # Bearing should be ~0 degrees (due north)
        assert sent[1] == proto.set_bearing(0)
        # Distance should be ~111 km
        assert sent[2][0] == proto.Command.SET_DISTANCE
        # Route status ON_ROUTE
        assert sent[4] == proto.set_route_status(RouteStatus.ON_ROUTE)

    def test_tick_includes_speed_when_available(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        source.set_position(Position(latitude=0.0, longitude=0.0, speed=15.0))
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
        )

        self._run(session._tick())

        # Should send end_ride_button, bearing, distance, distance_to_dest, route_status,
        # eta, time_remaining, progress, waypoint_info, speed, ride_stats
        assert len(sent) == 11
        assert sent[9] == proto.set_speed(15.0)

    def test_tick_includes_gps_bearing_when_heading_available(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        source.set_position(Position(latitude=0.0, longitude=0.0, speed=5.0, heading=90.0))
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
        )

        self._run(session._tick())

        assert any(pkt[0] == proto.Command.SET_GPS_BEARING for pkt in sent)

    def test_tick_skips_when_no_position(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
        )

        self._run(session._tick())

        assert len(sent) == 0


class TestNavigationSessionLifecycle:
    def test_start_sends_on_route_and_activates(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        source.set_position(Position(latitude=0.0, longitude=0.0))
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
        )

        assert not session.active

        async def run():
            await session.start()
            assert session.active
            # First command sent on start is route status ON_ROUTE
            assert sent[0] == proto.set_route_status(RouteStatus.ON_ROUTE)
            # Clean up
            await session.stop()

        asyncio.run(run())

    def test_stop_sends_off_route_and_deactivates(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        source.set_position(Position(latitude=0.0, longitude=0.0))
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
        )

        async def run():
            await session.start()
            sent.clear()

            await session.stop()
            assert not session.active
            # Last command on stop is route status OFF_ROUTE
            assert proto.set_route_status(RouteStatus.ON_ROUTE) not in sent
            # Should send an off-route variant
            last = sent[-1]
            assert last[0] == proto.Command.SET_ROUTE_STATUS
            assert last[1] != RouteStatus.ON_ROUTE

        asyncio.run(run())

    def test_start_when_already_active_is_noop(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        source.set_position(Position(latitude=0.0, longitude=0.0))
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
        )

        async def run():
            await session.start()
            count_after_first_start = len(sent)

            await session.start()
            # No additional commands sent
            assert len(sent) == count_after_first_start

            await session.stop()

        asyncio.run(run())

    def test_stop_when_idle_is_noop(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
        )

        asyncio.run(session.stop())
        assert len(sent) == 0


class TestNavigationSessionLoop:
    def test_tick_fires_during_active_session(self):
        sent: list[bytes] = []

        async def mock_send(data: bytes) -> None:
            sent.append(data)

        source = ManualPositionSource()
        source.set_position(Position(latitude=0.0, longitude=0.0))
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=mock_send,
            tick_interval=0.05,  # 50ms for fast test
        )

        async def run():
            await session.start()
            # start() sends 1 command (ON_ROUTE)
            initial = len(sent)
            # Wait enough for ~2 ticks
            await asyncio.sleep(0.15)
            await session.stop()
            # Should have sent additional tick commands beyond the initial start
            return len(sent) > initial

        result = asyncio.run(run())
        assert result


class TestNavigationSessionErrorHandling:
    def test_send_failure_does_not_crash_tick(self):
        call_count = 0

        async def failing_send(data: bytes) -> None:
            nonlocal call_count
            call_count += 1
            if call_count <= 3:
                raise ConnectionError("BLE disconnected")

        source = ManualPositionSource()
        source.set_position(Position(latitude=0.0, longitude=0.0))
        dest = Position(latitude=1.0, longitude=0.0)

        session = NavigationSession(
            destination=dest,
            position_source=source,
            send=failing_send,
        )

        # Should not raise
        asyncio.run(session._tick())
        # Verify send was attempted
        assert call_count > 0
