# Beeline Moto II — Ride Flow Analysis

Fresh reverse-engineering of how the Android app communicates with the device throughout the ride lifecycle. Based on decompiled APK source code.

## Architecture Overview

The app has a layered architecture for device communication during rides:

```
UI Layer (Fragments/ViewModels)
  │
  ├─ RideRecordingViewModel ─── manages recording state (Moving/Paused/etc)
  ├─ RidingViewModel ────────── main riding screen coordinator
  └─ NavigationViewModel ────── arrow/bearing display on phone
        │
        ▼
Ride Coordinator (zc/c.java)
  │  Bridges UI to ride engine. Holds route, tracker, navigator.
  │  Two entry points:
  │    .a(Route, isSecondary)  → routed ride
  │    .b(ActivityType, false) → free ride (tracking only)
  │
  ▼
Ride Device Orchestrator (e9/e.java)
  │  Created per-device per-ride. Owns all sub-handlers:
  │
  ├─ e9/b.java ─── Location Update Handler
  │   Subscribes to locationProvider.f() (GPS flow)
  │   On each location: calls s9.f.a(location) → creates [GpsUpdate, SetSpeed]
  │   Sends via device.m(list) (batch location commands)
  │
  ├─ e9/c.java ─── Navigation Snapshot Handler
  │   Subscribes to navigator.g() (route snapshot flow)
  │   On each snapshot: builds command batch via x9/h.a()
  │   Sends via device.m(list)
  │
  ├─ e9/h.java ─── Tracker Control Handler
  │   Sends StartRide (s9.x) with timestamp
  │   Sends SetRideStats (s9.p) on tracker updates
  │   Sends SetRideStatusDefault (s9.d) for reset
  │   Manages pause/resume via device button events
  │
  ├─ e9/d.java ─── Navigator Screen Transitions
  │   Listens for button presses on device
  │   Handles waypoint skip (left/right buttons)
  │
  ├─ e9/k.java ─── Navigation Mode Selector
  │   Determines overlay: Navigation, Previous, or Nothing
  │   Based on: distance to junction, on/off route, junction proximity
  │   States: OffRoute, ApproachingJunction, LeavingJunction, None
  │
  ├─ e9/g.java ─── Device Onboarding Handler
  │   Shows first-ride tutorial overlays
  │
  ├─ e9/f.java ─── Elevation/Climb Handler
  │   Sends SetClimbState (s9.i) data
  │
  ├─ e9/l.java ─── Route Update Handler
  │   Handles route changes during ride
  │
  ├─ e9/i.java ─── Road Rating Handler
  │   Manages thumbs up/down road quality rating
  │
  ├─ e9/a.java ─── Device Interaction Handler
  │   Handles end-ride requests from device button
  │
  └─ e9/m.java ─── Device Compatibility Manager
        Checks firmware version gates

RideModeController (ba/b.java)
  │  Handles screen transitions and overlay sequences.
  │  Accessed via device.g() → returns ba.a interface
  │
  └─ Methods:
     .a() → no-op (stub)
     .b() → show NEXT_WAYPOINT overlay (3s transition to DISTANCE)
     .c() → show NAVIGATION_ALIGNMENT screen
     .d() → show END_RIDE_CONFIRMATION screen
     .e(navMode) → show navigation screen (NAVIGATION or NAVIGATION_MAP)
     .f() → show PREVIOUS_WAYPOINT overlay
     .g() → no-op
     .h() → show DISTANCE overlay (firmware-gated, v4.2+)
     .i() → show WHERE_TO screen
```

## Device Communication Interface

**BLE Characteristics:**
- TX (Write to device): `C5D70002-C45D-4F12-8693-7EF838E96446`
- RX (Read from device): `C5D70003-C45D-4F12-8693-7EF838E96446`

**Sending methods on device (a0 interface):**
- `device.i(command)` — send single command
- `device.m(list)` — send batch of location/tracking commands
- `device.l(list)` — send batch of route/polyline commands

**Device properties:**
- `device.n()` — firmware version (fa.b)
- `device.g()` — RideModeController (ba.a)
- `device.p()` — screen change flow (observes current screen)
- `device.q()` — button press flow
- `device.s()` — current screen type (da.e)

## Navigation Mode Selection

The device's navigation mode is determined by `c0.a()`:

```java
// co.beeline.device.c0
if (routeType == ROUTE && device.supportsPolylineInterface)
    → Polyline
else if (routeType == ROUTE)
    → Arrow
else if (noRoute && device.supportsTrackingOnly)
    → TrackingOnly
else
    → null
```

For Moto II (q.MOTO2): supports polyline, so routed rides use Polyline mode.
Free rides use TrackingOnly mode.

## Ride Start Sequence

### What the UI layer does

1. User taps "Start" → `RideRecordingViewModel.startRide()`
2. Sets recording state to `Recording`
3. Calls `rideCoordinator.b(activityType, false)` (free ride) or `.a(route, false)` (routed ride)

### What the Ride Device Orchestrator (e9/e) does on creation

When `e9.e` is constructed (one per device per ride), it:

1. **Determines navigation mode** via `c0.a(device, navigator.routeType)` → stores as `f30836k` (Arrow, Polyline, or TrackingOnly)

2. **Creates sub-handlers** (all of these are created in constructor):
   - `e9.b` — location handler (device, scope, locationProvider)
   - `e9.c` — navigation snapshot handler (if navigator exists)
   - `e9.h` — tracker control handler (device, tracker, scope)
   - `e9.d` — navigator screen handler (if navigator exists)
   - `e9.f` — elevation handler (if navigator exists)
   - `e9.k` — navigation mode selector
   - `e9.g` — onboarding handler
   - `e9.i` — road rating handler
   - `e9.a` — device interaction handler (end ride)
   - `e9.l` — route update handler (if navigator exists)

3. **Launches method `m()`** — this starts the main ride flow on the device

### Method `e9.e.m()` — The Main Ride Start

```java
public final void m() {
    v navMode = this.f30836k;  // Arrow, Polyline, or TrackingOnly
    if (navMode == null) return;
    launch(new d(navMode, ...));  // coroutine d
}
```

**Coroutine `d` does:**

1. **Firmware version check + 500ms delay**:
   - Checks firmware version range `[fa.c.q(), fa.c.r())`
   - If firmware is in this range: waits 500ms before proceeding
   - This appears to be a workaround for specific firmware versions

2. **Subscribes to `deviceDisplayCoordinator.a()` flow** (d9/a.java — a boolean MutableStateFlow):
   - When this emits `true`:
     - Calls `this.l()` — launches the screen transition coroutine (see below)
     - Calls `this.n()` — starts all sub-handlers (see below)

3. **Within the display coordinator subscription**, for each emission:
   - Calls `device.g().e(navMode)` which is `ba.b.e()` — shows the navigation screen
   - **OR** calls `device.g().c()` — shows alignment screen (if `isFirstTime` flag)

### Method `e9.e.l()` — Screen Transition Coroutine (coroutine `c`)

This subscribes to the `deviceDisplayCoordinator.a()` flow and when it emits `true`:

```
if (isFirstTime):
    device.g().c()    → ShowScreenV2(NAVIGATION_ALIGNMENT)
else:
    device.g().e(navMode)  → ShowScreenV2(NAVIGATION) or ShowScreenV2(NAVIGATION_MAP)
```

**`ba.b.e(navMode)`** maps navigation mode to screen:
- Arrow → `device.i(ShowScreenV2(NAVIGATION))` = `[0x0D, 0x00]`
- Polyline → `device.i(ShowScreenV2(NAVIGATION_MAP))` = `[0x0D, 0x23]`
- TrackingOnly → no-op (does nothing)

### Method `e9.e.n()` — Start All Sub-Handlers

Called when deviceDisplayCoordinator emits `true`. This is the "go" signal.

```java
private final void n() {
    // If no navigator (free ride / tracking only):
    if (this.f30828c == null) {
        // Send SetSpeed(0.0) to initialize speed display
        launch { device.i(new s9.t(0.0f)) }  // SET_SPEED [0x0A, 0, 0, 0, 0]
    }

    // Start location updates to device
    this.f30838m.e();  // e9.b — subscribes to GPS and sends GpsUpdate+SetSpeed

    // Start navigation snapshot handler (if navigator exists)
    e9.c cVar = this.f30839n;
    if (cVar != null) cVar.k();

    // Start route update handler
    e9.l lVar = this.f30840o;
    if (lVar != null) lVar.i();

    // Start navigator screen transitions (button handling)
    e9.d dVar = this.f30845t;
    if (dVar != null) dVar.e();

    // Start elevation handler
    e9.f fVar = this.f30844s;
    if (fVar != null) fVar.h();

    // Start device interaction handler (end ride from device)
    this.f30841p.h();

    // Start tracker control handler
    this.f30843r.f();  // e9.h — sends StartRide + stats

    // Start road rating handler
    this.f30842q.i();

    // Start onboarding handler
    this.f30846u.i();
}
```

### Tracker Control Handler (e9/h.java) — `f()` method

This is called as part of `n()`. It does three things in sequence:

**Step 1: Send StartRide command (coroutine `b`)**
```java
// e9.h inner class b
device.i(new s9.x(
    (int) TimeUnit.SECONDS.convert(tracker.getStartTime(), TimeUnit.MILLISECONDS)
));
// → SET_RIDE_STATUS [0x16, time_4bytes_BE]
// time = Unix timestamp of ride start in seconds
```

**Step 2: Subscribe to tracker state changes (coroutine `f`)**
Listens to `tracker.i()` flow. On each tracker snapshot:
1. Calls `h.i(snapshot)` → sends `device.m(ea.a.a(snapshot, product, previousState))`
   - This sends: SetRideStats, SetMovingState, and notification overlays (RESUME_RIDE/STOP_RIDE)
2. Updates `previousState` for next comparison

**Step 3: Set up button handlers for pause/resume (method `g`)**
- If device supports moving state and hidden interactions aren't handled by device:
  - Listens for button presses → toggles tracker pause/resume
- Listens for `RequestStartRide` events → resumes tracker
- Listens for `EndRide` events → pauses tracker

### The `ba.b.k()` method — 3-Second Overlay Transition

This is the RideModeController's key method. Called by `ba.b.b()` (for NEXT_WAYPOINT) and `ba.b.f()` (for PREVIOUS_WAYPOINT):

```
k(overlayType):
  1. device.i(ShowNavigationScreenV2(overlayType))
     → SET_SCREEN [0x0D, 0x00, overlay_byte]
     (3-byte command: screen=NAVIGATION, overlay=overlayType)

  2. delay(3 seconds)

  3. Check if device is still on NAVIGATION screen:
     if device.s().isEqualTo(NAVIGATION):
         device.i(ShowNavigationScreenV2(DISTANCE))
         → SET_SCREEN [0x0D, 0x00, 0x00]
```

**Important:** This uses `ShowNavigationScreenV2` (u9.a) — the **3-byte** SET_SCREEN command `[0x0D, 0x00, overlay]`, NOT the overlay command (0x0E). This is the production app's approach.

The `ba.b.h()` method (firmware-gated, v4.2+) also sends `ShowNavigationScreenV2(DISTANCE)` = `[0x0D, 0x00, 0x00]`.

## Location Update Flow

### GPS → Device Pipeline (e9/b.java)

When `e9.b.e()` is called (from `n()`), it launches a coroutine that:

1. Subscribes to `locationProvider.f()` — the GPS location flow
2. On each location update, calls `d(location)` which:
3. Launches `new a(location)` coroutine that:
4. Calls `s9.f.a(location)` — the GpsUpdateFactory
5. Sends result via `device.m(commandList)`

### GpsUpdateFactory (s9/f.java)

```java
public static List a(Location location) {
    List commands = new ArrayList();
    if (location.hasValidBearing && location.hasAccuracy) {
        commands.add(new s9.e(  // GpsUpdate
            bearing,
            min(25.0, accuracy),  // accuracy capped at 25
            speed
        ));
    }
    commands.add(new s9.s(speed));  // SetSpeed always sent
    return commands;
}
```

**Key detail:** GPS accuracy is **capped at 25.0** before sending to device.

### GpsUpdate Command (s9/e.java)

```
SET_GPS_BEARING [0x12]:
  Byte 0: 0x12
  Bytes 1-2: bearing as uint16 BE (normalized to 0-65535 mapping to 0-360°)
  Bytes 3-4: accuracy as uint16 BE (0-65535, but capped at 25 by factory)
  Bytes 5-8: speed as IEEE 754 float32 (4 bytes)
Total: 9 bytes
```

Bearing normalization: `(bearing + 360) % 360` then scaled to 0-65535 range.

**Corrected in APK 4.2.9196 (`wo5.c()`), and matching live behaviour on a Moto 1 (fw 4.3.773):**
- Bytes 1-2: **integer degrees** as int16 BE — `(short) round((bearing + 360) % 360)`, no 0-65535 scaling.
- Bytes 3-4: accuracy as uint16 — `(short) round(clamp(accuracy, 0, 65535))` (the 25.0 cap is a caller-side detail).
- Bytes 5-8: speed as **int32 BE fixed-point, `round(speed_mps × 100)`** — not IEEE 754 float32.
- Minimum firmware gate is `zj6.b`. Sending the fixed-point encoding drives the arrow screen correctly (docs/assumptions.md L25/L28): on the Moto 1 its arrival is also what dismisses the arrow-navigation loading circle — the other navigation frames (speed, ride status, route status, bearing, waypoint distance, route progress) never dismiss it on their own.

## Navigation Snapshot Updates

### Snapshot Handler (e9/c.java)

When `e9.c.k()` is called, it subscribes to `navigator.g()` — the route snapshot flow.

On each snapshot, calls `h(snapshot)` which does three things:

1. **`m(snapshot)`** — Send speed camera / alert notifications
   - Builds command list via `x9.e.a(product, firmwareVersion)`
   - Sends alert beep patterns and LED states

2. **`l(snapshot)`** — Arrow navigation update (if Arrow mode)
   - Calls `arrowNavigationInterface.h(snapshot)` → gets arrow data (jb.d)
   - Determines navigation overlay via `e9.k.f()` → Navigation/Previous/Nothing
   - Builds command list via `x9.a.a(arrowData)`:
     ```
     [SetBearing, SetAnticipationBearing, SetDistanceToWaypoint, SetJunctionIndicator]
     ```
   - Sends via `device.m(list)`

3. **`n(snapshot)`** — Polyline navigation update (if Polyline mode)
   - Calls `polylineNavigationInterface.d(snapshot)` → gets polyline data
   - Determines navigation overlay
   - Handles turn notifications
   - Builds polyline command list
   - Sends via `device.m(list)` for location data and `device.l(list)` for polyline data

### Arrow Navigation Command Batch (x9/a.java)

For each arrow navigation update, sends:
```
1. SetBearing (s9.h)           → [0x09, bearing_BE_2bytes]
2. SetAnticipationBearing (s9.g) → [0x19, bearing_BE_2bytes]
3. SetDistanceToWaypoint (s9.k)  → [0x08, distance_BE_4bytes]
4. SetJunctionIndicator (s9.n)   → [0x1C, indicator_2bytes, exit_byte, ...]
```

### Route Snapshot Command Batch (x9/h.java)

For each route snapshot, sends:
```
1. SetRouteStatus (s9.r)        → [0x1B, status_byte]
2. SetEndRideButton (s9.l)      → [0x20, show_byte]
3. SetDistanceToDestination (s9.j) → [0x1E, distance_4bytes, ...]
4. SetEta (s9.m or s9.a)        → [0x21, hour, minute]
5. SetTimeRemaining (s9.u or s9.c) → [0x22, hours, minutes]
6. SetSpeed (s9.s)              → [0x0A, speed_4bytes]
7. SetRouteProgress (s9.q)      → [0x1A, progress_bytes...]
8. SetWaypointInfo (s9.w)       → [0x13, current, total]
```

## Tracker Status Updates (ea/a.java)

When tracker state changes (moving/paused), sends:
```
1. SetRideStats (s9.p)    → [0x14, distance_4b, elevation_4b, avgspeed_4b, movingtime_4b]
2. SetMovingState (s9.o)   → [0x24, state_byte]
   - 0 = MOVING
   - 1 = AUTO_PAUSED
   - 2 = MANUALLY_PAUSED
3. Notification overlay (if transitioning to/from manual pause):
   - RESUME_RIDE or STOP_RIDE overlay
```

## Device Display Coordinator (d9/a.java)

This is a simple `MutableStateFlow<Boolean>` that acts as a gate:
- Initially `false`
- When set to `true`, triggers all the ride initialization in `e9.e`

The ride coordinator (zc/c.java) sets this to `true` when the device is ready. The exact trigger for this appears to be when a connected device is observed in the ride coordinator's device flow.

## Complete BLE Command Reference

### Command Opcodes (co.beeline.device.u enum)

| Opcode | Hex  | Name | Payload |
|--------|------|------|---------|
| 5 | 0x05 | REBOOT | none |
| 8 | 0x08 | SET_DISTANCE | `[distance: int32_BE]` — distance to waypoint in meters |
| 9 | 0x09 | SET_BEARING | `[bearing: int16_BE]` — compass/nav bearing 0-65535 |
| 10 | 0x0A | SET_SPEED | `[speed: float32_BE]` — current speed |
| 11 | 0x0B | SET_BACKLIGHT | `[level: byte]` |
| 12 | 0x0C | SET_PHONE_BATTERY_LEVEL | `[level: byte]` |
| 13 | 0x0D | SET_SCREEN | 2-byte or 3-byte (see below) |
| 14 | 0x0E | SET_NAVIGATION_OVERLAY | `[screen: byte, duration_10s: byte]` |
| 18 | 0x12 | SET_GPS_BEARING | `[bearing: uint16_BE, accuracy: uint16_BE, speed: float32_BE]` (9 bytes total) |
| 19 | 0x13 | SET_WAYPOINT_INFO | `[current: byte, total: byte]` |
| 20 | 0x14 | SET_CURRENT_RIDE_STATS | `[dist: int32, elev: int32, avgspd: int32, movtime?: uint32]` |
| 21 | 0x15 | SET_TOTAL_STATS | `[distance: int32, elevation: int32]` |
| 22 | 0x16 | SET_RIDE_STATUS | `[time: uint32_BE]` — seconds since epoch (start) or 0xFFFFFFFF (end) |
| 25 | 0x19 | SET_ANTICIPATION_BEARING | `[bearing: int16_BE]` or `[0xFF, 0xFF]` if null |
| 26 | 0x1A | SET_ROUTE_PROGRESS | v4.3+: `[route_12bit: int16, elev_12bit: int16]`, v4.2: `[percent: byte]`, older: `[0-9, 0x0A]` |
| 27 | 0x1B | SET_ROUTE_STATUS | `[status: byte]` (see enum below) |
| 28 | 0x1C | SET_JUNCTION_INDICATOR | `[indicator: int16, exit: byte, roadref?: bytes]` |
| 29 | 0x1D | SET_NOTIFICATION_SCREEN | `[screen: byte, duration: byte]` |
| 30 | 0x1E | SET_DISTANCE_TO_DESTINATION | `[dist: int32]` + v4.3+: `[elev: int32]` |
| 31 | 0x1F | SET_POLYLINE | polyline-specific format |
| 32 | 0x20 | SET_END_RIDE_BUTTON | `[show: byte]` (0 or 1), v4.3+ |
| 33 | 0x21 | SET_ETA | `[hour: byte, minute: byte]` or `[0, 0xFF]` to clear |
| 34 | 0x22 | SET_TIME_REMAINING | `[hours: byte, minutes: byte]` or `[0, 0xFF]` to clear |
| 35 | 0x23 | PLAY_BEEPS | beep pattern bytes |
| 36 | 0x24 | SET_MOVING_STATE | `[state: byte]` (0=MOVING, 1=AUTO_PAUSED, 2=MANUALLY_PAUSED) |
| 37 | 0x25 | SET_SPEED_LIMIT | `[speed: float32_BE]`, v5.13+ |
| 38 | 0x26 | SET_LED | LED state bytes |
| 40 | 0x28 | SET_PHONE_APP_STATUS | `[status: byte]` (0=FOREGROUND_OR_RIDING, 1=BACKGROUND) |
| 41 | 0x29 | SET_ELEVATION_DATA | elevation bytes |
| 42 | 0x2A | SET_CLIMB_STATE | 7 or 15 bytes (see s9.i), v4.3+ |
| 43 | 0x2B | SET_DESTINATIONS | destination-specific format |

### SET_SCREEN Variants

**2-byte (ShowScreenV2, u9.b):** `[0x0D, screen_byte]`
- Used by: `device.g().e(navMode)` to enter navigation
- Screen enum (da.c): NAVIGATION=0, SPEEDOMETER=1, NAVIGATION_MAP=35, WHERE_TO=7, etc.

**3-byte, loop+screen (ShowScreenLoopV3, v9.b):** `[0x0D, loop_byte, screen_byte]`
- Loop enum (da.d.b): ARROW_NAVIGATION=4, MAP_NAVIGATION=5, TRACKING=3, etc.
- Screen enum (da.d.c): ARROW_NAVIGATION=0x05, MAP_NAVIGATION=0x06, etc.

**3-byte, screen+overlay (ShowNavigationScreenV2, u9.a):** `[0x0D, 0x00, overlay_byte]`
- Used by: `ba.b.k()` for overlay transitions (NEXT_WAYPOINT → DISTANCE)
- Overlay enum (da.a): DISTANCE=0, NONE=1, NEXT_WAYPOINT=2, PREVIOUS_WAYPOINT=3, REROUTING=4
- **Requires firmware v4.10+**

### Route Status Enum (x9.d)

| Value | Name |
|-------|------|
| 0 | ON_ROUTE |
| 1 | OFF_ROUTE_REROUTE_ENABLED |
| 2 | OFF_ROUTE_REROUTING |
| 3 | OFF_ROUTE_REROUTE_DISABLED |
| 4 | OFF_ROUTE_REROUTE_CANCELLED |
| 5 | OFF_ROUTE_REROUTE_FAILED_GENERIC |
| 6 | OFF_ROUTE_REROUTE_FAILED_NO_CONNECTION |
| 7 | OFF_ROUTE_REROUTE_FAILED_NO_ROUTES |

### Navigation Overlay Enum (da.a)

| Value | Name |
|-------|------|
| 0 | DISTANCE |
| 1 | NONE |
| 2 | NEXT_WAYPOINT |
| 3 | PREVIOUS_WAYPOINT |
| 4 | REROUTING |

### Notification Screen Enum (da.b)

| Value | Name |
|-------|------|
| 0 | NONE |
| 1 | LOW_BATTERY |
| 2 | CHARGING |
| 3 | SAD_FACE |
| 4 | HAPPY_FACE |
| 5 | RESUME_RIDE |
| 6 | STOP_RIDE |
| 7 | PAUSE_RIDE |
| 8 | CONNECTION_LOST |
| 9 | RECONNECTED |
| 10 | ONBOARDING_END_RIDE |
| 11 | ONBOARDING_STOP_RIDE |
| 17 | CLIMB_COMPLETE |

### Screen Enum (da.c) — Used with 2-byte SET_SCREEN

| Value | Name |
|-------|------|
| 0 | NAVIGATION |
| 1 | SPEEDOMETER |
| 5 | RIDE_SUMMARY |
| 6 | END_RIDE_CONFIRMATION |
| 7 | WHERE_TO |
| 19 | CURRENT_STATS |
| 29 | NAVIGATION_ALIGNMENT |
| 35 | NAVIGATION_MAP |
| 36 | RETURN_TO_LAST_SCREEN |

### Junction Indicator Types (x9.b) — Selected values

| Value | Name |
|-------|------|
| 0 | NO_JUNCTION |
| 256 | ROUNDABOUT_CLOCKWISE |
| 257 | ROUNDABOUT_ANTI_CLOCKWISE |
| 512 | FORK_LEFT |
| 513 | FORK_RIGHT |
| 4107 | TURN_LEFT |
| 4108 | TURN_RIGHT |
| 4109 | TURN_SHARP_LEFT |
| 4110 | TURN_SHARP_RIGHT |
| 4111 | TURN_SLIGHT_LEFT |
| 4112 | TURN_SLIGHT_RIGHT |
| 4113 | STRAIGHT |
| 4096 | ARRIVE_STRAIGHT |

## Device Notifications (Device → Phone)

Parsed by `co.beeline.device.n.java`. Notification types:

| Type byte | Name | Payload |
|-----------|------|---------|
| 0x01 | FIRMWARE_VERSION | version bytes |
| 0x02 | HARDWARE_VERSION | version bytes |
| 0x03 | DEVICE_UNIQUE_IDENTIFIER | ID bytes |
| 0x04 | USER_TRIGGERED_EVENT | event-specific (see below) |
| 0x05 | POWER_STATUS | battery %, millivolts, charging state |
| 0x06 | ORIENTATION_STATE_CHANGE | state byte |
| 0x07 | MAC_ADDRESS | 6 bytes |

### User-Triggered Events (type 0x04)

- ButtonPress(length, screen, direction)
- EndRide
- LocationRating(isPositive)
- NotificationScreenChange(screen, reason)
- PauseRide / ResumeRide
- RequestStartRide(type, id)
- ScreenChange(screen)
- WaypointSkipNotification(type)

## What Our CLI Currently Does vs What the App Does

### Our `start_ride` sequence:
```
1. SET_PHONE_APP_STATUS(FOREGROUND)  [0x28, 0x00]
2. SET_SCREEN(NAVIGATION)            [0x0D, 0x00]  (2-byte)
3. SET_RIDE_STATUS(1)                [0x16, 0x00, 0x00, 0x00, 0x01]
4. SET_NAVIGATION_OVERLAY(DISTANCE)  [0x0E, 0x00, 0x00]
5. SET_ROUTE_STATUS(ON_ROUTE)        [0x1B, 0x00]
6. SET_GPS_BEARING(0, 0, 0)          [0x12, 0x00, ...]
7. SET_BEARING(0)                    [0x09, 0x00, 0x00]
8. SET_DISTANCE(0)                   [0x08, 0x00, 0x00, 0x00, 0x00]
```

### What the production app actually does:

**Phase 1 — Device display coordinator gate (before anything else):**
- The ride coordinator waits for a connected device to be observed
- Sets `deviceDisplayCoordinator` to `true`

**Phase 2 — Screen setup (triggered by display coordinator):**
- `device.g().e(navMode)` → `device.i(ShowScreenV2(NAVIGATION))` = `[0x0D, 0x00]`
- This is the **only** screen command. No overlay command at this stage.

**Phase 3 — All sub-handlers start in parallel:**

a) **Tracker handler (e9.h.f()):**
   - Sends `StartRide(timestamp)` → `[0x16, unix_time_4bytes]`
   - Subscribes to tracker state for ongoing stats updates

b) **Location handler (e9.b.e()):**
   - Subscribes to GPS flow
   - On first (and every) location: sends `[GpsUpdate, SetSpeed]`
   - GpsUpdate = `[0x12, bearing_2b, accuracy_2b, speed_4b]`
   - SetSpeed = `[0x0A, speed_4b]`

c) **Navigation snapshot handler (e9.c.k()) — if navigator exists:**
   - Subscribes to route snapshot flow
   - On each update sends batch: `[RouteStatus, EndRideButton, DistToDest, ETA, TimeRemaining, Speed, RouteProgress, WaypointInfo]`
   - Plus arrow data: `[Bearing, AnticipationBearing, Distance, JunctionIndicator]`

### Key differences:
1. **No SET_PHONE_APP_STATUS** — the production app doesn't send this as part of ride start. It may be sent elsewhere.
2. **SET_RIDE_STATUS uses real timestamp** — not `1`, but actual Unix epoch seconds.
3. **No explicit SET_ROUTE_STATUS** at start — route status comes from the navigation snapshot flow, not as an initialization command.
4. **No SET_NAVIGATION_OVERLAY** at start — the overlay transitions happen via `ba.b.k()` which uses 3-byte SET_SCREEN, not SET_NAVIGATION_OVERLAY.
5. **GPS data flows continuously** — the app doesn't send a one-off bearing/distance/speed. It subscribes to location updates and sends them continuously.
6. **No SET_ROUTE_PROGRESS at start** — progress comes from navigation snapshots.
7. **Commands are batched** — location data is sent as a list via `device.m()`, not individual commands.

## Key APK Source Files

| File | Role |
|------|------|
| `ba/b.java` | RideModeController — screen/overlay transitions, 3s overlay sequence |
| `e9/e.java` | Main ride orchestrator — creates all sub-handlers, manages lifecycle |
| `e9/b.java` | Location update handler — GPS → GpsUpdate + SetSpeed to device |
| `e9/c.java` | Navigation snapshot handler — route state → command batch to device |
| `e9/h.java` | Tracker control — StartRide, RideStats, pause/resume |
| `e9/d.java` | Navigator screen transitions — button press handling |
| `e9/k.java` | Navigation mode selector — determines overlay type |
| `zc/c.java` | Ride coordinator — bridges UI to ride engine |
| `s9/*.java` | Individual BLE command classes (24 commands) |
| `u9/a.java` | ShowNavigationScreenV2 (3-byte SET_SCREEN with overlay) |
| `u9/b.java` | ShowScreenV2 (2-byte SET_SCREEN) |
| `v9/a.java` | ShowNavigationOverlayV3 (SET_NAVIGATION_OVERLAY 0x0E) |
| `v9/b.java` | ShowScreenLoopV3 (3-byte SET_SCREEN with loop+screen) |
| `da/a.java` | Navigation overlay enum (DISTANCE, NEXT_WAYPOINT, etc.) |
| `da/b.java` | Notification screen enum (RESUME_RIDE, STOP_RIDE, etc.) |
| `da/c.java` | Screen enum (NAVIGATION, SPEEDOMETER, etc.) |
| `x9/a.java` | Arrow navigation command batch builder |
| `x9/h.java` | Route snapshot command batch builder |
| `ea/a.java` | Tracker status command batch builder |
| `s9/f.java` | GpsUpdateFactory — builds GPS commands from location |
| `co/beeline/device/a0.java` | Device interface (i/m/l methods) |
| `co/beeline/device/c0.java` | Navigation mode selector (Arrow/Polyline/TrackingOnly) |
| `co/beeline/device/e.java` | Device compatibility interface |
| `co/beeline/device/f0.java` | Main BLE device implementation |
| `co/beeline/device/n.java` | Notification parser (device → phone) |
| `co/beeline/device/q.java` | Device model enum with capabilities |
| `d9/a.java` | DeviceDisplayCoordinator — gate for ride initialization |
