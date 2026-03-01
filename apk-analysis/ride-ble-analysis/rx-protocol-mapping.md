# RX Protocol Mapping (Device → Phone)

The RX characteristic (`C5D70003-C45D-4F12-8693-7EF838E96446`) delivers raw notifications. The app parses them in `i8.f` by passing each `byte[]` to `co.beeline.device.n.b(...)`, which dispatches on `notification[0]` (the `o` enum). Unknown or unhandled types are dropped. `notification[0]` is always the message category; all payload fields are big‑endian for multi‑byte values. (`co/beeline/device/n.java`, `i8/f.java`, `t8/b.java`)

### Top‑Level RX Types (`notification[0]` = `co.beeline.device.o` ordinal)

| Byte | Type | Parser | Payload Format | Notes |
|---|---|---|---|---|
| 0 | RESERVED | — | — | Not handled. |
| 1 | FIRMWARE_VERSION | `n.f(...)` → `l.a` | `[1][major_u8][minor_u8][build_u16_BE]` | Build is `t8.b.a(bytes,3) & 0xFFFF`. |
| 2 | HARDWARE_VERSION | `n.g(...)` → `l.b` | `[2][hw_u16_BE][rev_u8][variant_u8?]` | If length==5 use byte4, else 0. |
| 3 | DEVICE_UNIQUE_IDENTIFIER | `n.d(...)` → `l.c` | `[3][id_b1][id_b2][id_b3][id_b4]` | If all 0xFF, treated as null. Otherwise hex string (no separators). |
| 4 | USER_TRIGGERED_EVENT | `h0.a(...)` → `l.g.*` | `[4][event_type][payload...]` | See detailed table below. |
| 5 | POWER_STATUS | `n.c(...)` → `l.f` | `[5][battery_pct_u8][status_u8][millivolts_u16_BE]` | `status` is `co.beeline.device.d` ordinal. |
| 6 | MAGNETIC_DATA_SAMPLE | — | — | Not handled in `n.b(...)`. |
| 7 | SENSOR_DATA_SAMPLE | — | — | Not handled in `n.b(...)`. |
| 8 | MAGNETIC_CALIBRATION | — | — | Not handled in `n.b(...)`. |
| 9 | GYROSCOPE_CALIBRATION | — | — | Not handled in `n.b(...)`. |
| 10 | MAC_ADDRESS | `n.h(...)` → `l.d` | `[10][b1][b2][b3][b4][b5][b6]` | First byte is OR’d with `0xC0` before reporting. |
| 11 | ORIENTATION_STATE_CHANGE | `n.i(...)` → `l.e` | `[11][state_u8]` | `state` is `co.beeline.device.p` ordinal. |
| 12 | FRAMES_PER_SECOND | — | — | Not handled in `n.b(...)`. |
| 13 | GYROSCOPE_READING | — | — | Not handled in `n.b(...)`. |
| 14 | UNKNOWN | — | — | Default fallback. |

### USER_TRIGGERED_EVENT (`notification[1]` = `co.beeline.device.z` ordinal)

All user events share a common header: `[4][event_type][payload...]`.

| Byte | Event | Parser | Payload Format | Notes |
|---|---|---|---|---|
| 1 | BACKLIGHT_CHANGE | `h0.b(...)` → `l.g.a` | `[4][1][on_u8]` | `on_u8 != 0` → true. |
| 3 | SCREEN_CHANGE | `h0.g(...)` → `l.g.i` | **Firmware‑gated** | See below. |
| 5 | BUTTON_PRESS_SHORT | `h0.c(...)` → `l.g.b` | See below | Uses screen + direction. |
| 6 | BUTTON_PRESS_LONG | `h0.c(...)` → `l.g.b` | See below | Uses screen + direction. |
| 2 | LOCATION_RATING | `h0.d(...)` → `l.g.d` | `[4][2][rating_u8]` | 0 = false, 1 = true. |
| 8 | PAUSE_RIDE | `l.g.f` | `[4][8]` | No payload. |
| 7 | RESUME_RIDE | `l.g.h` | `[4][7]` | No payload. |
| 4 | END_RIDE | `l.g.c` | `[4][4]` | No payload. |
| 9 | NOTIFICATION_SCREEN_CHANGE | `h0.e(...)` → `l.g.e` | `[4][9][screen_u8][reason_u8]` | `screen` is `da.b`, `reason` is `da.b.a`. |
| 10 | WAYPOINT_SKIP | `h0.h(...)` → `l.g.j` | `[4][10][type_u8]` | `type` is `z.b` (`NEXT`=1, `PREVIOUS`=2). |
| 11 | REQUEST_START_RIDE | `h0.f(...)` → `l.g.g` | `[4][11][type_u8][id_u16_BE?]` | `type`: `TRACKING`=1, `LOCATION`=2, `ROUTE`=3. Optional id (length >= 5) is only used for LOCATION/ROUTE requests and indexes the cached destination/route list that `co.beeline.device.f0` looks up before dispatching the ride. |

### SCREEN_CHANGE Payload Variants

`SCREEN_CHANGE` payload differs by firmware. The logic is in `h0.g(...)`:

- **Firmware < 3.0.0** (`fw.h(fa.c.k())`):
  - Format: `[4][3][screen_u8]`
  - `screen_u8` → `da.c.Companion.b(...)` (single‑byte screen enum).

- **Firmware >= 3.2.0** (`fw.g(fa.c.m())`):
  - Format: `[4][3][loop_u8][screen_u8]`
  - Parsed via `da.d.f28857c.a(loop_u8, screen_u8)` (loop + screen pair).

- **Firmware in [3.0.0, 3.2.0)**: no parser (returns null).

### BUTTON_PRESS Payload Variants

Button presses carry the screen and direction. There are two layouts based on length:

- **Length != 5** (single‑byte screen):
  - `[4][5/6][screen_u8][direction_u8]`
  - `screen_u8` → `da.c.Companion.b(...)`
  - `direction_u8` → `co.beeline.device.b` (`UP`=1, `RIGHT`=2, `DOWN`=4, `LEFT`=8)

- **Length == 5** (loop + screen):
  - `[4][5/6][loop_u8][screen_u8][direction_u8]`
  - `(loop, screen)` → `da.d.f28857c.a(...)`
  - `direction_u8` → `co.beeline.device.b`

### Orientation State Change

`ORIENTATION_STATE_CHANGE` is independent of the user event channel:

- Format: `[11][state_u8]`
- `state_u8` → `co.beeline.device.p` (`OFF`, `RIDE_START`, `LOCKING`, `RIDING`, `WARN_GPS`, `WARN_BT`, `MAGNETIC_CALIBRATING`).

### Notes / Open Questions

- The app explicitly **ignores** RX types `MAGNETIC_DATA_SAMPLE`, `SENSOR_DATA_SAMPLE`, `MAGNETIC_CALIBRATION`, `GYROSCOPE_CALIBRATION`, `FRAMES_PER_SECOND`, and `GYROSCOPE_READING` (they exist in `o` but aren’t handled in `n.b`).
- There is no explicit ACK/ERR framing in RX; everything is typed by `notification[0]` + optional `notification[1]` for user events.
- For `SCREEN_CHANGE`, firmware 3.0.0–3.1.x has no parsing logic in `h0.g(...)` (returns null).



# RX Consumers (Where Notifications Are Used)

All RX notifications are parsed in `i8.f` and routed through `R(l)` into flows on the `a0` interface. Consumers subscribe to those flows rather than parsing bytes directly. Below is the map from RX event → `a0` flow → consumer(s).

### Top‑Level RX Types

**FIRMWARE_VERSION** → stored in `a0.n()`
- **Producer:** `i8.f.R` → `Q(l.a)` sets presenter + stores firmware.
- **Consumers:**
  - Firmware gating across ride handlers (`e9.e`, `e9.c`, `e9.h`, etc. via `device.n()` and `b0.b(device)`)
  - Settings UI firmware display (`BeelineDeviceSettingsViewModel.deviceDetails`)

**HARDWARE_VERSION** → stored in `a0.c()`
- **Producer:** `i8.f.R` → `f38470e`.
- **Consumers:**
  - Settings → Device details (`DeviceSettingsViewModel`)
  - Firmware preference selection (`FirmwarePreferenceViewModel`)

**DEVICE_UNIQUE_IDENTIFIER** → flow `a0.r()`
- **Producer:** `i8.f.R` → `f38471f`.
- **Consumers:**
  - `i8.h` persists identifier in device repository (`nc.b`) for later UI.
  - Used in `DeviceSettingsViewModel` item list as “Identifier”.

**POWER_STATUS** → flow `a0.h()` (battery status)
- **Producer:** `i8.f.R` → `f38472g`.
- **Consumers:**
  - Settings device details battery display (`BeelineDeviceSettingsViewModel.deviceDetails`).
  - Connection warning / low‑battery state (`ia.b`, maps to warning UI).

**ORIENTATION_STATE_CHANGE** → flow `a0.k()`
- **Producer:** `i8.f.R` → `f38475j`.
- **Consumers:**
  - `g9.c` maps to `g9.a` events (orientation state reporting/telemetry stream).

**MAC_ADDRESS** → parsed as `l.d` but **not consumed**
- `i8.f.R` has no handler for `l.d`, so MAC RX notifications are effectively ignored.

**Other `o` types** (`MAGNETIC_*`, `SENSOR_*`, `FPS`, `GYRO_READING`) are parsed as types but not handled in `i8.f.R` → ignored.

### USER_TRIGGERED_EVENT (RX type 4)

**SCREEN_CHANGE** → flow `a0.p()` (state flow of `da.e` screen)
- **Producer:** `i8.f.R` → `f38473h`.
- **Consumers:**
  - `e9.k` (navigation overlay / junction state machine uses screen context).

**BUTTON_PRESS_SHORT / BUTTON_PRESS_LONG** → flow `a0.q()` (stream of `l.g.b`)
- **Producers:** `i8.f.R` → `f38474i`.
- **Consumers:**
  - `e9.a` end‑ride confirmation / end‑ride button logic.
  - `e9.d` navigation button handling (skip / advance based on screen).
  - `e9.l` hidden waypoint‑skip interactions (firmware‑gated).
  - `e9.h` pause/resume toggle when hidden interactions not handled by device.
  - `e9.i` road‑rating handler (when rating isn’t always enabled).

**LOCATION_RATING** → flow `a0.w()` (stream of `l.g.d`)
- **Consumers:**
  - `e9.i` road‑rating handler (positive/negative rating + overlay).

**PAUSE_RIDE** → flow `a0.f()`
- **Consumers:**
  - `e9.h` tracker control → pause tracker on device event.

**RESUME_RIDE** → flow `a0.d()`
- **Consumers:**
  - `e9.h` tracker control → resume tracker on device event.

**END_RIDE** → flow `a0.v()`
- **Consumers:**
  - `e9.a` → invokes end‑ride callback.

**NOTIFICATION_SCREEN_CHANGE** → flow `a0.e()` (stream of `l.g.e`)
- **Consumers:**
  - `e9.g` onboarding handler marks onboarding screens as seen.

**WAYPOINT_SKIP** → flow `a0.o()` (stream of `z.b`)
- **Consumers:**
  - `e9.l` calls navigator `m()` / `a()` for next/previous waypoint.

**REQUEST_START_RIDE** → flow `a0.b()` (stream of `l.g.C0280g`)
- **Consumers:**
  - `co.beeline.device.f0` (start‑ride coordinator) triggers ride start based on request type and optional id, with location-settings gating.
  - `f0.v` passes the event into `C`, which only uses the optional `id` when `type` is `LOCATION` or `ROUTE` (calling `E`/`F` to index the cached destination/route lists) before triggering the ride. The ID must therefore refer to a previously synced destination or route; TRACKING requests do not use it.

**BACKLIGHT_CHANGE** → parsed as `l.g.a` but **not consumed**
- `i8.f.R` has no handler for `l.g.a`, so this event is ignored.
