# Ride Initiation
- Per-ride orchestrator: `e9.e` (constructed per device per ride). It creates all handlers in its ctor. `e9/e.java`
- Navigation mode selection: `co.beeline.device.c0.a(...)` decides Arrow / Polyline / TrackingOnly. `co/beeline/device/c0.java`
- Ride start entry: `e9.e.m()` launches coroutine `e9.e.d` if nav mode is non-null. `e9/e.java`
- **Display gate:** `e9.e.d` collects `deviceDisplayCoordinator.a()` (StateFlow<Boolean>) and only starts handlers when `true`. `e9/e.java`, `d9/a.java`
- **Screen setup:** `e9.e.l()` calls `device.g().e(navMode)` -> `ba.b.e()` -> `u9.b(ShowScreenV2)`. `ba/b.java`, `u9/b.java`
- **First-time alignment:** `ba.b.c()` shows `NAVIGATION_ALIGNMENT`. `ba/b.java`
- Firmware delay: `e9.e.d` waits 500ms for a specific firmware range. `e9/e.java`


# Ride Start Command
- `e9.h.f()` sends StartRide then wires tracker streams + button handlers. `e9/h.java`
- StartRide is `s9.x`: `SET_RIDE_STATUS` with epoch seconds. `s9/x.java`
- EndRide is `s9.d`: `SET_RIDE_STATUS` with `0xFFFFFFFF`. `s9/d.java`


# Ongoing Ride Management
### Location Streaming
- `e9.b.e()` subscribes to `locationProvider.f()` and forwards each update. `e9/b.java`
- `s9.f.a(...)` builds `GpsUpdate` (`s9.e`) + `SetSpeed` (`s9.s`) and sends via `a0.m(...)`. `s9/f.java`, `s9/e.java`

### Navigation Snapshots
- `e9.c.k()` subscribes to navigator snapshots. `e9/c.java`
- Each snapshot triggers:
  - `m(...)`: route status, ETA, time remaining, end-ride button, progress, etc.
  - `l(...)`: arrow navigation updates.
  - `n(...)`: polyline updates and polyline batches via `a0.l(...)`.
- Navigation mode stored in `e9.c.f30791n` from `c0.a(...)`. `e9/c.java`

### Tracker Stats And Moving State
- `e9.h` listens to tracker snapshots and uses `ea.a.a(...)` to build batches that include `SetRideStats (s9.p)` and `SetMovingState`. `e9/h.java`, `s9/p.java`
- Commands are sent via `a0.m(...)` batches. `e9/h.java`

### Screen/Overlay Transitions
- `ba.b.k(...)` uses `u9.a` (3-byte `SET_SCREEN` with overlay) to show NEXT/PREV waypoint overlays for 3 seconds, then resets to DISTANCE if still on nav screen. `ba/b.java`, `u9/a.java`

### Button-Driven Interactions
- Device notifications are parsed by `co.beeline.device.n` and `co.beeline.device.h0`.
- End ride handler `e9.a` listens to button presses (`a0.q()`), shows end-ride confirmation (`ba.a.d()`), and calls `endRide` callback on specific button sequences. `e9/a.java`
- Waypoint skip handler `e9.d` listens to button presses and calls navigator skip methods based on screen and direction. `e9/d.java`
