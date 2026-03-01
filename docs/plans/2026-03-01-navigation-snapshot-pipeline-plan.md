# Navigation Snapshot Pipeline Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a `NavigationSession` library layer that continuously sends compass-style bearing/distance data to the Beeline device via a tick-based loop with pluggable position sources.

**Architecture:** A `NavigationSession` class polls a `PositionSource` every 1s, computes bearing and distance to a destination using haversine/forward-azimuth, and sends batched protocol commands. The session is framework-agnostic (takes a send function, not a connection object) and testable without BLE.

**Tech Stack:** Python 3, asyncio, `src.ble.protocol` encoders, pytest

**Design doc:** `docs/plans/2026-03-01-navigation-snapshot-pipeline-design.md`

---

### Task 1: Geo computation — haversine distance

**Files:**
- Create: `src/navigation/__init__.py`
- Create: `src/navigation/geo.py`
- Create: `tests/test_navigation.py`

**Step 1: Write the failing test**

In `tests/test_navigation.py`:

```python
"""Tests for the navigation snapshot pipeline."""

import math

from src.navigation.geo import forward_bearing, haversine_distance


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
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_navigation.py::TestHaversineDistance -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.navigation'`

**Step 3: Write minimal implementation**

Create `src/navigation/__init__.py`:

```python
"""Navigation snapshot pipeline."""
```

Create `src/navigation/geo.py`:

```python
"""Geodesic computations for navigation."""

import math

EARTH_RADIUS_M = 6_371_000


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return distance in meters between two lat/lng points."""
    lat1_r, lat2_r = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    return EARTH_RADIUS_M * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_navigation.py::TestHaversineDistance -v`
Expected: PASS (4 tests)

**Step 5: Commit**

```bash
git add src/navigation/__init__.py src/navigation/geo.py tests/test_navigation.py
git commit -m "Add haversine distance computation"
```

---

### Task 2: Geo computation — forward bearing

**Files:**
- Modify: `src/navigation/geo.py`
- Modify: `tests/test_navigation.py`

**Step 1: Write the failing test**

Append to `tests/test_navigation.py`:

```python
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
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_navigation.py::TestForwardBearing -v`
Expected: FAIL — `cannot import name 'forward_bearing'`

**Step 3: Write minimal implementation**

Add to `src/navigation/geo.py`:

```python
def forward_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return initial bearing in degrees (0-360) from point 1 to point 2."""
    lat1_r, lat2_r = math.radians(lat1), math.radians(lat2)
    dlon = math.radians(lon2 - lon1)
    x = math.sin(dlon) * math.cos(lat2_r)
    y = math.cos(lat1_r) * math.sin(lat2_r) - math.sin(lat1_r) * math.cos(lat2_r) * math.cos(dlon)
    return math.degrees(math.atan2(x, y)) % 360
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_navigation.py -v`
Expected: PASS (all 10 tests)

**Step 5: Commit**

```bash
git add src/navigation/geo.py tests/test_navigation.py
git commit -m "Add forward bearing computation"
```

---

### Task 3: Position types and ManualPositionSource

**Files:**
- Create: `src/navigation/sources.py`
- Modify: `tests/test_navigation.py`

**Step 1: Write the failing test**

Append to `tests/test_navigation.py`:

```python
from src.navigation.sources import ManualPositionSource, Position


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
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_navigation.py::TestManualPositionSource -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.navigation.sources'`

**Step 3: Write minimal implementation**

Create `src/navigation/sources.py`:

```python
"""Position data sources for navigation."""

from __future__ import annotations

from dataclasses import dataclass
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
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_navigation.py -v`
Expected: PASS (all 14 tests)

**Step 5: Commit**

```bash
git add src/navigation/sources.py tests/test_navigation.py
git commit -m "Add Position types and ManualPositionSource"
```

---

### Task 4: NavigationSession — tick produces correct commands

This is the core task. The session should poll position, compute bearing/distance, and call send with the right protocol bytes.

**Files:**
- Create: `src/navigation/session.py`
- Modify: `src/navigation/__init__.py`
- Modify: `tests/test_navigation.py`

**Reference:** Protocol encoders are in `src/ble/protocol.py`. The relevant functions:
- `proto.set_bearing(degrees)` → `[0x09, int16_BE]`
- `proto.set_distance(meters)` → `[0x08, int32_BE]`
- `proto.set_route_status(RouteStatus)` → `[0x1B, status]`
- `proto.set_speed(speed)` → `[0x0A, int32_BE]` (speed × 100 fixed-point)

**Step 1: Write the failing test**

Append to `tests/test_navigation.py`:

```python
import asyncio

from src.ble import protocol as proto
from src.navigation.session import NavigationSession
from src.types import RouteStatus


class TestNavigationSessionTick:
    """Test that a single tick produces the expected command batch."""

    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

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

        # Should send bearing, distance, route_status (3 commands)
        assert len(sent) == 3
        # Bearing should be ~0 degrees (due north)
        assert sent[0] == proto.set_bearing(0)
        # Distance should be ~111 km
        assert sent[1][0] == proto.Command.SET_DISTANCE
        # Route status ON_ROUTE
        assert sent[2] == proto.set_route_status(RouteStatus.ON_ROUTE)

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

        # Should send bearing, distance, route_status, speed (4 commands)
        assert len(sent) == 4
        assert sent[3] == proto.set_speed(15.0)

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
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_navigation.py::TestNavigationSessionTick -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.navigation.session'`

**Step 3: Write minimal implementation**

Create `src/navigation/session.py`:

```python
"""Navigation session — tick-based command batching."""

from __future__ import annotations

import asyncio
import logging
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

    @property
    def active(self) -> bool:
        return self._task is not None and not self._task.done()

    async def _tick(self) -> None:
        pos = self._position_source.get_position()
        if pos is None:
            return

        bearing = forward_bearing(
            pos.latitude, pos.longitude,
            self._destination.latitude, self._destination.longitude,
        )
        distance = haversine_distance(
            pos.latitude, pos.longitude,
            self._destination.latitude, self._destination.longitude,
        )

        try:
            await self._send(proto.set_bearing(bearing))
            await self._send(proto.set_distance(distance))
            await self._send(proto.set_route_status(RouteStatus.ON_ROUTE))
            if pos.speed is not None:
                await self._send(proto.set_speed(pos.speed))
        except Exception:
            logger.debug("Navigation send failed", exc_info=True)
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_navigation.py -v`
Expected: PASS (all 17 tests)

**Step 5: Commit**

```bash
git add src/navigation/session.py tests/test_navigation.py
git commit -m "Add NavigationSession tick with command batching"
```

---

### Task 5: NavigationSession — start/stop lifecycle

**Files:**
- Modify: `src/navigation/session.py`
- Modify: `tests/test_navigation.py`

**Step 1: Write the failing test**

Append to `tests/test_navigation.py`:

```python
class TestNavigationSessionLifecycle:
    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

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

        self._run(session.start())
        assert session.active
        # First command sent on start is route status ON_ROUTE
        assert sent[0] == proto.set_route_status(RouteStatus.ON_ROUTE)

        # Clean up
        self._run(session.stop())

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

        self._run(session.start())
        sent.clear()

        self._run(session.stop())
        assert not session.active
        # Last command on stop is route status OFF_ROUTE
        assert proto.set_route_status(RouteStatus.ON_ROUTE) not in sent
        # Should send an off-route variant
        last = sent[-1]
        assert last[0] == proto.Command.SET_ROUTE_STATUS
        assert last[1] != RouteStatus.ON_ROUTE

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

        self._run(session.start())
        count_after_first_start = len(sent)

        self._run(session.start())
        # No additional commands sent
        assert len(sent) == count_after_first_start

        self._run(session.stop())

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

        self._run(session.stop())
        assert len(sent) == 0
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_navigation.py::TestNavigationSessionLifecycle -v`
Expected: FAIL — `AttributeError: 'NavigationSession' object has no attribute 'start'`

**Step 3: Write minimal implementation**

Add `start()` and `stop()` methods to `NavigationSession` in `src/navigation/session.py`:

```python
    async def start(self) -> None:
        """Start the navigation session tick loop."""
        if self.active:
            return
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
```

Update `src/navigation/__init__.py` with exports:

```python
"""Navigation snapshot pipeline."""

from .session import NavigationSession
from .sources import ManualPositionSource, Position, PositionSource

__all__ = [
    "NavigationSession",
    "ManualPositionSource",
    "Position",
    "PositionSource",
]
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_navigation.py -v`
Expected: PASS (all 21 tests)

**Step 5: Commit**

```bash
git add src/navigation/session.py src/navigation/__init__.py tests/test_navigation.py
git commit -m "Add NavigationSession start/stop lifecycle"
```

---

### Task 6: NavigationSession — tick loop fires periodically

Verify the tick loop actually runs ticks at the configured interval.

**Files:**
- Modify: `tests/test_navigation.py`

**Step 1: Write the test**

Append to `tests/test_navigation.py`:

```python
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

        result = asyncio.get_event_loop().run_until_complete(run())
        assert result
```

**Step 2: Run test to verify it passes**

Run: `python -m pytest tests/test_navigation.py::TestNavigationSessionLoop -v`
Expected: PASS

**Step 3: Commit**

```bash
git add tests/test_navigation.py
git commit -m "Add test for navigation tick loop firing"
```

---

### Task 7: Error resilience — send failures don't crash the session

**Files:**
- Modify: `tests/test_navigation.py`

**Step 1: Write the test**

Append to `tests/test_navigation.py`:

```python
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
        asyncio.get_event_loop().run_until_complete(session._tick())
        # Verify send was attempted
        assert call_count > 0
```

**Step 2: Run test to verify it passes**

The error handling is already in the `_tick()` implementation (try/except around sends).

Run: `python -m pytest tests/test_navigation.py::TestNavigationSessionErrorHandling -v`
Expected: PASS

**Step 3: Commit**

```bash
git add tests/test_navigation.py
git commit -m "Add test for navigation send error resilience"
```

---

### Task 8: Run full test suite and verify

**Step 1: Run all tests**

```bash
python -m pytest -v
```

Expected: All tests pass, including existing protocol/connection/device tests and all new navigation tests.

**Step 2: Verify no import issues**

```bash
python -c "from src.navigation import NavigationSession, ManualPositionSource, Position"
```

Expected: No errors.
