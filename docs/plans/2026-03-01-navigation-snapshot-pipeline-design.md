# Navigation Snapshot Pipeline Design

## Goal

Build a `NavigationSession` library layer that continuously sends compass-style navigation data (bearing and distance to a destination) to the Beeline device during a ride. This is the device-facing protocol orchestration — data sources plug in later.

## Scope

**In scope:**
- `NavigationSession` class with tick-based command batching
- Pluggable `PositionSource` abstraction (manual/simulated first)
- Geo computation: haversine distance and forward bearing
- Arrow/compass mode only (bearing + distance to single destination)
- Route metadata: route status, speed (when available)

**Out of scope:**
- Polyline map mode, routing engines, turn-by-turn instructions
- Live GPS integration (CoreLocation, gpsd)
- GPX replay
- TUI integration / keybindings
- Ride start/end sequence changes

## Architecture

### NavigationSession

Core class in `src/navigation/session.py`. Owns the tick loop and command batching.

**Constructor args:**
- `destination: Position` — target lat/lng
- `position_source: PositionSource` — provides current location
- `send: Callable[[bytes], Awaitable[None]]` — sends a command to the device

Takes a send function rather than a `BeelineConnection` so the session is framework-agnostic and testable with a mock.

**Tick loop (1s interval):**
1. Poll `position_source.get_position()`
2. If position available: compute bearing + distance via haversine, build command batch, send
3. If no position: skip tick (don't send stale data)

**Command batch per tick:**

| Command | When |
|---|---|
| `SET_BEARING` (bearing to destination) | Always |
| `SET_DISTANCE` (distance to destination) | Always |
| `SET_ROUTE_STATUS` (ON_ROUTE) | Always |
| `SET_SPEED` | If position source provides speed |

Commands are sent sequentially via the `send` function. No new framing needed — the existing protocol layer handles encoding.

### Lifecycle

Three states: `IDLE → ACTIVE → IDLE`.

**`start()`:**
1. Send `SET_ROUTE_STATUS(ON_ROUTE)`
2. Start the async tick timer (1s, via `asyncio`)

**`stop()`:**
1. Cancel the tick timer
2. Send `SET_ROUTE_STATUS(OFF_ROUTE)`

No pause/resume — add later if ride pause integration needs it.

### PositionSource

```python
@dataclass
class Position:
    latitude: float
    longitude: float
    speed: float | None = None      # m/s
    heading: float | None = None    # degrees

class PositionSource(Protocol):
    def get_position(self) -> Position | None: ...
```

Initial implementation: `ManualPositionSource` — set position programmatically via `set_position()`. Mirrors `ManualGeomagneticsProvider` from the broadcasts code. Later sources: `CoreLocationSource`, `GpxReplaySource`.

### Geo computation

Pure functions in `src/navigation/geo.py`:
- `haversine_distance(lat1, lon1, lat2, lon2) -> float` — distance in meters
- `forward_bearing(lat1, lon1, lat2, lon2) -> float` — bearing in degrees (0-360)

Standard formulas, no external dependencies.

### Error handling

Best-effort sends — catch exceptions, log, continue. Matches the broadcast pattern. If the connection drops, the session keeps ticking but sends are no-ops. No reconnection logic owned by the session.

### Testing

- `NavigationSession` is testable without BLE or TUI: inject `ManualPositionSource`, capture bytes via mock send function, assert correct commands
- Geo math tested separately as pure functions with known coordinate pairs
- Lifecycle tested: start sends ON_ROUTE, stop sends OFF_ROUTE, ticks produce expected batches

## File layout

```
src/navigation/
    __init__.py          # Exports: NavigationSession, Position, PositionSource
    session.py           # NavigationSession class
    geo.py               # haversine_distance(), forward_bearing()
    sources.py           # ManualPositionSource
tests/
    test_navigation.py   # Session lifecycle, command output, geo math
```

## Future extensions

These are explicitly deferred:
- **Polyline mode**: Requires protobuf encoding, chunking, mode selection
- **Routing engine**: OSRM/GraphHopper integration for turn-by-turn with junctions
- **Live GPS**: CoreLocation on macOS, gpsd on Linux
- **GPX replay**: Feed recorded routes through the pipeline for testing
- **Ride stats**: Distance travelled, moving time, avg speed (SET_RIDE_STATS)
- **ETA/time remaining**: Requires speed history or routing engine estimates
- **Overlays**: Waypoint arrival notifications, rerouting screens
