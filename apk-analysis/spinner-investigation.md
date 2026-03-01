# Navigation Spinner Investigation

The device shows a persistent spinner after `start_ride`. This documents what the Android app does differently.

## Current TUI `start_ride` sequence

```
SET_PHONE_APP_STATUS(FOREGROUND_OR_RIDING)  → [0x28, 0x00]
SET_RIDE_STATUS(0)                          → [0x16, 0x00, 0x00, 0x00, 0x00]
SET_SCREEN(loop, screen)                    → [0x0D, 0x04, 0x05]  (arrow nav, V3)
```

The device enters the navigation screen and shows a spinner. Nothing clears it.

## What the Android app does after entering navigation

From `ba/b.java` (RideModeController), after setting the screen the app immediately begins sending live navigation data. The spinner clears once the device receives its first navigation update.

### Commands the app sends during active navigation

| Command | Code | Format | Notes |
|---------|------|--------|-------|
| SET_GPS_BEARING | 0x12 | `[0x12, bearing(2), accuracy(2), speed(4)]` | **8 bytes payload, not 2** — our `set_gps_bearing` only sends 2 bytes (bearing) |
| SET_BEARING | 0x09 | `[0x09, bearing(2)]` | Compass bearing |
| SET_DISTANCE | 0x08 | `[0x08, distance(4)]` | Distance to next waypoint |
| SET_ROUTE_STATUS | 0x1B | `[0x1B, status(1)]` | ON_ROUTE=0, OFF_ROUTE_REROUTING=2, etc. |
| SET_NAVIGATION_OVERLAY | 0x0E | `[0x0E, overlay(1), duration_10ms(1)]` | V3 overlay format |

### The 3-second overlay sequence (`ba/b.java` method `k()`)

After entering navigation mode, the app runs a coroutine that:
1. Sends `ShowNavigationScreenV2(overlayType)` — e.g. NEXT_WAYPOINT
2. Waits 3 seconds
3. If still on NAVIGATION screen, sends `ShowNavigationScreenV2(DISTANCE)` = `[0x0D, 0x00, 0x00]`

This suggests the device expects to transition from a "loading" overlay to the DISTANCE overlay.

### DeviceTestToolViewModel ride start (`C13942.invokeSuspend`)

The app's internal test tool does:
1. `device.g().e(Arrow)` → sends `ShowScreenV2(NAVIGATION)` = `[0x0D, 0x00]` (V2, not V3!)
2. `device.i(new StartRide(1))` → sends `SET_RIDE_STATUS` with time=1, not 0

## `set_gps_bearing` is incomplete

APK source (`s9/e.java` GpsUpdate):
```
[SET_GPS_BEARING, bearing_hi, bearing_lo, accuracy_hi, accuracy_lo, speed_b1, speed_b2, speed_b3, speed_b4]
```

Our `set_gps_bearing` only sends:
```
[SET_GPS_BEARING, bearing_hi, bearing_lo]
```

Missing `accuracy` (uint16 BE) and `speed` (int32 BE, fixed-point × 100).

## Things tried

1. **Send initial nav data after screen command** — route_status ON_ROUTE, gps_bearing 0, bearing 0, distance 0. Did not clear spinner on its own.

2. **Fixed `set_gps_bearing`** to 8-byte format (bearing + accuracy + speed). Committed but did not fix spinner alone.

3. **Tried ShowNavigationScreenV2 `[0x0D, 0x00, 0x00]`** (3-byte with NAVIGATION + DISTANCE overlay). Device did NOT enter ride screen at all — step backwards.

4. **Tried V2 2-byte `[0x0D, 0x00]`** matching test tool's `ShowScreenV2(NAVIGATION)`. Device enters ride screen. Combined with reordering (screen before ride_status) and ride_status(1). Spinner improved but not fully resolved.

5. **Added navigation overlay** `[0x0E, 0x00, 0x00]` (DISTANCE). Sent after screen command. Did not fix spinner on its own.

6. **Reordered**: screen command before ride_status (matching APK test tool order). Also switched to ride_status(1) instead of 0.

## Current `start_ride` sequence

```
SET_PHONE_APP_STATUS(FOREGROUND_OR_RIDING)  → [0x28, 0x00]
SET_SCREEN(NAVIGATION)                      → [0x0D, 0x00]  (V2 2-byte)
SET_RIDE_STATUS(1)                          → [0x16, 0x00, 0x00, 0x00, 0x01]
SET_NAVIGATION_OVERLAY(DISTANCE)            → [0x0E, 0x00, 0x00]
SET_ROUTE_STATUS(ON_ROUTE)                  → [0x1B, 0x00]
SET_GPS_BEARING(0, 0, 0)                    → [0x12, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]
SET_BEARING(0)                              → [0x09, 0x00, 0x00]
SET_DISTANCE(0)                             → [0x08, 0x00, 0x00, 0x00, 0x00]
```

## Fix attempt: indeterminate progress + overlay transition

Two missing commands identified by tracing the production APK's ride coordinator (`zc/c.java` → `e9/` package) and ride mode controller (`ba/b.java`):

1. **SET_ROUTE_PROGRESS(0xFF)** — The production app initializes an "indeterminate" progress state (`s9/b.java`) before entering navigation. Firmware-gated: >= v4.3 uses `[0x1A, 0xFF, 0xFF, 0xFF, 0xFF]`, older uses `[0x1A, 0xFF]`. Device is on v4.3.773, so using 5-byte form.

2. **3-second overlay transition** — `ba/b.java` method `k()` sends NEXT_WAYPOINT overlay → waits 3s → DISTANCE overlay. The APK uses `ShowNavigationScreenV2` (3-byte SET_SCREEN `[0x0D, 0x00, overlay]`), but on our device **the 3-byte SET_SCREEN breaks navigation** (see item 3 above). Using `SET_NAVIGATION_OVERLAY` (`0x0E`) instead.

### Current `start_ride` sequence

```
SET_PHONE_APP_STATUS(FOREGROUND_OR_RIDING)  → [0x28, 0x00]
SET_ROUTE_PROGRESS(indeterminate)           → [0x1A, 0xFF, 0xFF, 0xFF, 0xFF]
SET_SCREEN(NAVIGATION)                      → [0x0D, 0x00]  (V2 2-byte)
SET_RIDE_STATUS(1)                          → [0x16, 0x00, 0x00, 0x00, 0x01]
SET_NAVIGATION_OVERLAY(NEXT_WAYPOINT)       → [0x0E, 0x02, 0x00]
  <3 second wait>
SET_NAVIGATION_OVERLAY(DISTANCE)            → [0x0E, 0x00, 0x00]
SET_ROUTE_STATUS(ON_ROUTE)                  → [0x1B, 0x00]
SET_GPS_BEARING(0, 0, 0)                    → [0x12, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]
SET_BEARING(0)                              → [0x09, 0x00, 0x00]
SET_DISTANCE(0)                             → [0x08, 0x00, 0x00, 0x00, 0x00]
```

## Key APK source files

- `ba/b.java` — RideModeController, orchestrates screen + overlay transitions
- `s9/e.java` — GpsUpdate command (SET_GPS_BEARING with accuracy+speed)
- `s9/x.java` — StartRide command (SET_RIDE_STATUS with initial time)
- `s9/k.java` — SetDistanceToWaypoint (SET_DISTANCE)
- `s9/r.java` — SetRouteStatus (SET_ROUTE_STATUS)
- `u9/a.java` — ShowNavigationScreenV2 (3-byte SET_SCREEN with overlay)
- `u9/b.java` — ShowScreenV2 (2-byte SET_SCREEN)
- `v9/a.java` — ShowNavigationOverlayV3 (SET_NAVIGATION_OVERLAY)
- `da/a.java` — Navigation overlay enum: DISTANCE=0, NONE=1, NEXT_WAYPOINT=2, PREVIOUS_WAYPOINT=3, REROUTING=4
- `da/c.java` — V2 Screen enum: NAVIGATION=0, SPEEDOMETER=1, ...
- `co/beeline/ui/tools/DeviceTestToolViewModel.java` — Test tool ride start flow
