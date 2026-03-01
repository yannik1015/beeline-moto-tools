# BLE Ride Communication Analysis (Decompiled APK)

This document is based on decompiled sources under `apk-analysis/decompiled/sources`.
It focuses on how the app initiates a ride and manages communication throughout.

## Scope And Primary Files
- Device interface: `apk-analysis/decompiled/sources/co/beeline/device/a0.java`
- BLE transport: `apk-analysis/decompiled/sources/i8/f.java`
- GATT UUIDs: `apk-analysis/decompiled/sources/co/beeline/device/w.java`, `apk-analysis/decompiled/sources/co/beeline/device/c.java`
- Command opcodes: `apk-analysis/decompiled/sources/co/beeline/device/u.java`
- Ride orchestrator and handlers: `apk-analysis/decompiled/sources/e9/e.java`, `apk-analysis/decompiled/sources/e9/b.java`, `apk-analysis/decompiled/sources/e9/c.java`, `apk-analysis/decompiled/sources/e9/h.java`, `apk-analysis/decompiled/sources/e9/a.java`, `apk-analysis/decompiled/sources/e9/d.java`, `apk-analysis/decompiled/sources/e9/k.java`
- Screen control: `apk-analysis/decompiled/sources/ba/b.java`, `apk-analysis/decompiled/sources/u9/a.java`, `apk-analysis/decompiled/sources/u9/b.java`
- Command encoders: `apk-analysis/decompiled/sources/s9/x.java`, `apk-analysis/decompiled/sources/s9/d.java`, `apk-analysis/decompiled/sources/s9/e.java`, `apk-analysis/decompiled/sources/s9/f.java`, `apk-analysis/decompiled/sources/s9/p.java`

## GATT Transport And Encoding
- Custom service `C5D70001-C45D-4F12-8693-7EF838E96446` (Transmission). `co.beeline.device.w`
- TX characteristic `C5D70002-C45D-4F12-8693-7EF838E96446`, RX `C5D70003-C45D-4F12-8693-7EF838E96446`. `co.beeline.device.c`
- Opcode byte is `co.beeline.device.u` ordinal (`toByte()`). `co.beeline.device.u`
- Encoding path: `i8.f.d0(p9.a)` -> `i8.f.T(byte[])` to write to TX. `i8.f`
- Send APIs: `a0.i(...)` single, `a0.m(...)` batch, `a0.l(...)` polyline batch. `co.beeline.device.a0`

## Update: BLE Write Scheduling / Retry (Beyond `i8.f`)
This section follows the actual BLE write path below `i8.f` and calls out scheduling, error handling, and any retry hints.

- **Write call chain (TX):** `i8.f.U(byte[], boolean)` → `n8.f.c(...)` → `o8.l.c(...)` → `hm.r0.B0(...)` → `hm.h.B0(...)` → `hm.s.p(...)` → `hm.k.c(...)` → `BluetoothGatt.writeCharacteristic(...)`. `i8/f.java`, `n8/f.java`, `o8/l.java`, `hm/r0.java`, `hm/h.java`, `hm/s.java`, `hm/k.java`
- **Write type:** `o8.l.c(...)` passes `v1.WithoutResponse` into `hm.r0.B0(...)`, so all TX writes are **Write Without Response**. `o8/l.java`
- **Scheduling/queueing:** `hm.h.B0(...)` does not call `BluetoothGatt` directly; it passes a lambda into `hm.s.p(...)`, which is a connection‑scoped task runner (created in `hm.s` with a `"/Tasks"` coroutine scope). Disconnect waits for outstanding tasks to complete before calling `BluetoothGatt.disconnect()` (logs “Waiting for connection tasks to complete”), implying BLE ops are serialized via this task scope. The exact `hm.s.p(...)` implementation was not decompiled in this dump, but it is the write gate used for TX and descriptor writes. `hm/h.java`, `hm/s.java`
- **Retry behavior:** No explicit retry/backoff is visible in the write path. Errors thrown by `hm.k.c(...)` propagate back through `hm.s.p(...)` and `hm.h.B0(...)` to `i8.f.U(...)`. `i8.f.U(...)` logs `"Device connection send failed"` and **swallows the exception by default** (`boolean` parameter defaults to `true` in `i8.f.V(...)`), only rethrowing when callers opt‑out. `i8/f.java`, `hm/h.java`, `hm/k.java`
- **Error mapping at the GATT boundary:** `hm.k.c(...)` maps API‑33 `writeCharacteristic(...)` status codes to `hm.b.EnumC0671b` (`NotConnected`, `MissingBluetoothConnectPermission`, `ProfileServiceNotBound`, `WriteNotAllowed`, `WriteRequestBusy`, `Unknown`). On pre‑33, it sets value/writeType and throws `Unknown` if `BluetoothGatt.writeCharacteristic(...)` returns false. `hm/k.java`, `hm/b.java`, `hm/d0.java`

## Update: Device Capability Matrix & Firmware Gates (`co.beeline.device.q`, `co.beeline.device.b0`)
This section captures the per‑model capability flags and the firmware gates used by the app to decide which features/commands are enabled.

### Firmware Version Helpers (Gate Semantics)
- `fa.b` is `FirmwareVersion(major, minor, build)`. `fa/b.java`
- **Important:** `fa.b.g(other)` and `fa.b.h(other)` compare **major/minor only** (build is ignored). This means `4.3.773` is treated as `>= 4.3.0` for all gates. `fa/b.java`
- Canonical version constants are in `fa.c`:
  - `k()` = `3.0.0`, `l()` = `3.1.0`, `m()` = `3.2.0`, `n()` = `3.3.0`
  - `o()` = `4.0.0`, `p()` = `4.1.0`, `q()` = `4.2.0`, `r()` = `4.3.0`  
  `fa/c.java`

### Device Model Enum & Core Fields (`co.beeline.device.q`)
`co.beeline.device.q` is the authoritative device model enum used for capabilities. Each model defines:
- `id`, `title`, optional `legacyDfuPrefix` and `dfuPrnOverride`
- Core capability flags: `supportsCustomOrientation`, `supportsAutoBacklight`, `supportsAutoBrightness`, `supportsAlerts`, `supportsMovingState`, `supportsEndRideButtonOnArrowNavigationScreen`, `supportsPipsInCompassMode`, `supportsPolylineInterface`, `supportsSpeedometerOnNavigationScreen`, `supportsOnboarding`, `hasLed`
- Activity support: `primaryActivityType`, `supportedActivityTypes`, `supportedLanguages`
- Hidden interaction behavior: `endRideButtonBehaviour`, `waypointSkippingHiddenInteractionButtonBehaviour`, `isWaypointSkippingHiddenInteractionAlwaysEnabled`
- Firmware‑gated features: `waypointScreenSupportedVersion`, `startRideFromDeviceSupportedVersion`, `startNavigationFromDeviceSupportedVersion`, `elevationGraphSupportedVersion`  
`co/beeline/device/q.java`

### Model‑Specific Gates (from `q` static init)
These are the **firmware‑gated** feature thresholds per model (all gates use `fa.b.g`, i.e., major/minor only).
- **VELO** (`id=1`, legacy DFU prefix `BeeUp`): no firmware‑gated waypoint/start/elevation graph features (`null` thresholds). `co/beeline/device/q.java`
- **MOTO / MOTO_METAL / MOTO_TRIUMPH / MOTO_LOUIS** (`id=2/3/5/8`, legacy DFU prefixes `MotoUp`, `MotoMetalUp`, `TriumphMotoUp`, `null`):
  - `waypointScreenSupportedVersion = 4.2.0`
  - `startRideFromDeviceSupportedVersion = 4.3.0`
  - `startNavigationFromDeviceSupportedVersion = null`
  - `elevationGraphSupportedVersion = null`  
  `co/beeline/device/q.java`, `fa/c.java`
- **VELO2** (`id=6`, legacy DFU prefix `LiteUp`):
  - `waypointScreenSupportedVersion = 4.2.0`
  - `startRideFromDeviceSupportedVersion = 4.2.0`
  - `startNavigationFromDeviceSupportedVersion = 4.3.0`
  - `elevationGraphSupportedVersion = 4.2.0`  
  `co/beeline/device/q.java`, `fa/c.java`
- **MOTO2** (`id=9`, legacy DFU prefix `null`):
  - `waypointScreenSupportedVersion = 4.1.0`
  - `startRideFromDeviceSupportedVersion = 4.2.0`
  - `startNavigationFromDeviceSupportedVersion = 4.3.0`
  - `elevationGraphSupportedVersion = null`  
  `co/beeline/device/q.java`, `fa/c.java`
- **BOSCH** (`id=100`, legacy DFU prefix `null`):
  - `waypointScreenSupportedVersion = 4.1.0`
  - `startRideFromDeviceSupportedVersion = 4.2.0`
  - `startNavigationFromDeviceSupportedVersion = null`
  - `elevationGraphSupportedVersion = null`  
  `co/beeline/device/q.java`, `fa/c.java`

### Behavior Gates & Helpers (`co.beeline.device.q` + `co.beeline.device.b0`)
- **Hidden interactions handled by device:** for VELO/MOTO/MOTO_METAL/MOTO_TRIUMPH/MOTO_LOUIS this is always `false`. For VELO2/MOTO2/BOSCH it becomes `true` once firmware `>= 3.0.0` (`fa.c.k()`). `co/beeline/device/q.java`, `fa/c.java`
- **Waypoint skipping hidden interaction** is enabled when `isWaypointSkippingHiddenInteractionAlwaysEnabled` **or** the device does **not** support the waypoint screen at its firmware. `co/beeline/device/q.java`
- **End‑ride notification support**: VELO/MOTO/MOTO_METAL/MOTO_TRIUMPH/MOTO_LOUIS require firmware `>= 3.0.0`; VELO2/MOTO2/BOSCH always return `true`. `co/beeline/device/q.java`, `fa/c.java`
- **Start ride / start navigation from device**: uses per‑model firmware gates (`startRideFromDeviceSupportedVersion`, `startNavigationFromDeviceSupportedVersion`). Helpers `b0.h(...)` and `b0.g(...)` check this via model+firmware. `co/beeline/device/q.java`, `co/beeline/device/b0.java`
- **Waypoint screen support**: `q.supportsWaypointScreen(firmware)` uses the model’s `waypointScreenSupportedVersion`. `co/beeline/device/q.java`
- **Elevation graph support**: `q.supportsElevationGraph(firmware)` uses `elevationGraphSupportedVersion`. `co/beeline/device/q.java`
- **Supported languages**: `b0.e(...)` returns the model’s `supportedLanguages` **only if** firmware `>= 3.1.0`; otherwise empty. `co/beeline/device/b0.java`, `fa/c.java`
- **Activity support helper**: `b0.l(...)` chooses between a firmware gate (`>= 3.0.0`) or `q.supports(activityType)` based on a boolean flag. `co/beeline/device/b0.java`
- **Misc helpers**:
  - `b0.d(...)` is a VELO2 model check.
  - `b0.f(...)` is a VELO2 + firmware `>= 4.2.0` check.  
  `co/beeline/device/b0.java`, `fa/c.java`

## Update: Handshake & Connection Lifecycle (Firmware/Hardware/UID, App Status, Phone Battery, Geomagnetics)
This section covers the non‑ride BLE traffic the app sends to establish device metadata and maintain connection state.

### Firmware/Hardware/Device ID Requests (i8.f)
On connection, `i8.f` launches coroutines that **poll for device metadata** by sending GET commands until the corresponding state is populated or retries are exhausted:
- **Firmware version**: sends `GET_FIRMWARE_VERSION` (`p9.d`) up to **5 attempts** with a **250ms delay** between attempts. If `a0.n()` (firmware) is still null after retries, it logs and closes the connection. `apk-analysis/decompiled/sources/i8/f.java`, `apk-analysis/decompiled/sources/p9/d.java`
- **Hardware/version info**: sends `GET_HARDWARE_VERSION` (`p9.e`) up to **5 attempts** with the same delay, waiting for `a0.c()` (hardware/device info) to be set. On failure it logs and closes the connection. `apk-analysis/decompiled/sources/i8/f.java`, `apk-analysis/decompiled/sources/p9/e.java`
- **Device unique identifier**: sends `GET_DEVICE_UNIQUE_IDENTIFIER` (`p9.c`) up to **5 attempts** with the same delay, waiting for the device‑ID state to be populated. `apk-analysis/decompiled/sources/i8/f.java`, `apk-analysis/decompiled/sources/p9/c.java`
- **Charge status**: there is a one‑off coroutine that sends `GET_CHARGE_STATUS` (`p9.b`) via `a0.x(...)` (raw write), but I did not find additional retry logic around it. `apk-analysis/decompiled/sources/i8/f.java`, `apk-analysis/decompiled/sources/p9/b.java`

### Phone App Status (`SET_PHONE_APP_STATUS`)
The app continually updates the device with its foreground/riding state:
- Encoder: `q9.d` → `[0x28][status_u8]` where `status` is `co.beeline.device.settings.e` ordinal. `apk-analysis/decompiled/sources/q9/d.java`
- Firmware gate: **requires `>= 4.2.0`** (`fa.c.q()`). On `4.3.773`, this is enabled. `apk-analysis/decompiled/sources/q9/d.java`, `apk-analysis/decompiled/sources/fa/c.java`, `apk-analysis/decompiled/sources/fa/b.java`
- Scheduling (in `d9.b`): 
  - If `isInForegroundOrIsRiding == true`, it emits `FOREGROUND_OR_RIDING` **every 15 seconds** (period from `f28690m = 15s`).
  - Otherwise it emits a single `BACKGROUND` status.
  - Each emitted status is sent via `device.i(new q9.d(status))`.  
  `apk-analysis/decompiled/sources/d9/b.java`

### Phone Battery Level (`SET_PHONE_BATTERY_LEVEL`)
- Encoder: `w9.j` → `[0x0C][battery_pct_u8]`. `apk-analysis/decompiled/sources/w9/j.java`
- Firmware gate: **`>= 1.0.0`** (`fa.c.a()`), effectively always enabled. `apk-analysis/decompiled/sources/w9/j.java`, `apk-analysis/decompiled/sources/fa/c.java`
- Scheduling: `d9.b` samples the phone battery flow and sends updates **every 1 minute** (`f28689l = 1 min`). `apk-analysis/decompiled/sources/d9/b.java`

### Geomagnetics (`SET_GEO_MAGNETICS`)
- Encoder: `w9.h` → `[0x06]` + 3x `u16` values. It scales two fields by `*1000` and rounds, then appends a third unscaled/rounded field. `apk-analysis/decompiled/sources/w9/h.java`
- Firmware gate: **`>= 1.0.0`** (`fa.c.a()`), effectively always enabled. `apk-analysis/decompiled/sources/w9/h.java`, `apk-analysis/decompiled/sources/fa/c.java`
- Scheduling: `d9.b` maps location updates (`ab.l.j()` → `r8.t`) through the geomagnetics provider (`cb.c.a(r8.t)`) to `cb.b`, then sends `SetGeomagnetics` **every 5 minutes** (`f28691n = 5 min`). `apk-analysis/decompiled/sources/d9/b.java`

### Calibration & Time Sync (Not Found in Use)
- The opcodes `FORCE_CALIBRATION`, `GET_CALIBRATION_OFFSET`, `SET_CALIBRATION_OFFSET`, and `GET_GYRO_CALIBRATION_STATUS` exist in `co.beeline.device.u`, but I did **not** find any call sites that send them in this decompiled set. `apk-analysis/decompiled/sources/co/beeline/device/u.java`
- I did **not** find a “set time / time sync” command path. Time **format** is a device setting (`SET_SETTING` with `TIME_FORMAT`), but there is no explicit time sync message in the BLE send path here. `apk-analysis/decompiled/sources/w9/m.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

## Update: Battery / Power State Side Effects
This section focuses on how device power status and phone battery state influence app behavior (UI, firmware update gating, and BLE traffic).

### Device Power Status (RX POWER_STATUS → app state)
- **POWER_STATUS parsing**: RX type `POWER_STATUS` (`notification[0] = 5`) is parsed into `co.beeline.device.l.f` with fields `(percentage, millivolts, status)` and routed into `a0.h()` by `i8.f.R(...)`. `apk-analysis/decompiled/sources/co/beeline/device/n.java`, `apk-analysis/decompiled/sources/co/beeline/device/l.java`, `apk-analysis/decompiled/sources/i8/f.java`
- **Charging state enum**: `status` is `co.beeline.device.d` (`DISCHARGING`, `CHARGING`, `NO_BATTERY`, `CHARGED`). `apk-analysis/decompiled/sources/co/beeline/device/d.java`
- **Low‑battery threshold**: `co.beeline.device.l.f.c()` returns `true` when `percentage < 25`. This is the app’s low‑battery definition. `apk-analysis/decompiled/sources/co/beeline/device/l.java`

### Device List / Home Header Status (Low Battery vs Firmware Update)
- `ia.b` builds device status for the home header/device list. It maps `a0.h()` into a boolean “low battery” flag using `l.f.c()` (percentage < 25), then combines it with firmware‑update availability. `apk-analysis/decompiled/sources/ia/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/l.java`
- **Priority order** in `ia.b.c(...)`: if firmware update is available, the device state is `FirmwareUpdateAvailable`; otherwise it is `LowBattery` when `percentage < 25`, else `Connected`. `apk-analysis/decompiled/sources/ia/b.java`

### Firmware Update Gating (Low Battery → Skip Firmware Update)
- Firmware update flow uses `co.beeline.device.b0.a(a0)` to derive “battery OK”:
  - If firmware major version is `0`, it returns `true` (no gating).
  - Otherwise it maps `a0.h()` so that **battery OK = not low OR charging** (low battery *and* not charging → `false`). `apk-analysis/decompiled/sources/co/beeline/device/b0.java`, `apk-analysis/decompiled/sources/co/beeline/device/l.java`, `apk-analysis/decompiled/sources/co/beeline/device/d.java`
- The firmware update coordinator (`j8.d`) treats `battery OK == false` as a **`FirmwareUpdateFailedReason.LOW_BATTERY`**, which feeds the pairing UI’s “Skip firmware update due to low battery” alert. `apk-analysis/decompiled/sources/j8/d.java`, `apk-analysis/decompiled/sources/co/beeline/ui/device/PairingScreenKt.java`, `apk-analysis/decompiled/sources/co/beeline/ui/device/BeelinePairingAlertsKt.java`
- If no power status arrives promptly, the gating uses `t8.d.g(..., 5s, false)` which **falls back to `false`** after 5 seconds (i.e., treat as not OK), meaning low‑battery behavior can trigger if the app doesn’t receive power status quickly. `apk-analysis/decompiled/sources/j8/d.java`, `apk-analysis/decompiled/sources/t8/d.java`

### Phone Battery → Device (TX SET_PHONE_BATTERY_LEVEL)
- The app samples the **phone** battery level from the Android battery intent and pushes it to the device as `SET_PHONE_BATTERY_LEVEL` every minute. This is a one‑way power‑state side effect (phone → device). `apk-analysis/decompiled/sources/co/beeline/power/BatteryStatus.java`, `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/w9/j.java`

## Update: Settings Propagation (SET_SETTING + Related Commands)
This section documents how the app pushes settings to the device, which settings use `SET_SETTING`, and whether there is any RX echo/ack path.

### SET_SETTING Wire Format & Routing
- `SET_SETTING` is opcode `7` (`co.beeline.device.u.SET_SETTING`). `apk-analysis/decompiled/sources/co/beeline/device/u.java`
- The encoder `w9.o` builds a **3‑byte** payload: `[SET_SETTING opcode][setting byte][value byte]`, where the setting byte is the ordinal of `co.beeline.device.settings.g`. `apk-analysis/decompiled/sources/w9/o.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`
- Outbound writes for settings use `a0.i(p9.a)` → `i8.f.d0(p9.a)` which:
  - Sends raw bytes for `p9.h` (no firmware gate).
  - For `p9.g`, checks firmware + product gates (`p9.g.b(...)`) and **skips** the write if the gate fails. `apk-analysis/decompiled/sources/i8/f.java`, `apk-analysis/decompiled/sources/p9/g.java`

### Settings Pipelines (What Actually Gets Sent)
All of the below are **TX only**; the app does not wait for a settings echo on RX.

- **Distance + speed units**: the distance‑unit preference flow is mapped to `co.beeline.device.settings.b` and sent as **two** `SET_SETTING` commands:  
  - `DISTANCE_UNIT` via `w9.f`  
  - `SPEED_UNIT` via `w9.l`  
  `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/d0.java`, `apk-analysis/decompiled/sources/w9/f.java`, `apk-analysis/decompiled/sources/w9/l.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`
  - `w9.f` also **downgrades** imperial sub‑variants if firmware is too old (e.g., feet/yards require `fa.c.f()` and meters require `fa.c.g()`), falling back to `IMPERIAL_DECIMAL`. `apk-analysis/decompiled/sources/w9/f.java`, `apk-analysis/decompiled/sources/fa/c.java`

- **Time format**: time format preference → `SET_SETTING TIME_FORMAT` via `w9.m`. `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/w9/m.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

- **UI orientation**: if the device doesn’t support custom orientation, it forces `TOP`; otherwise it uses the device settings flow. Sent as `SET_SETTING UI_ORIENTATION` via `w9.n`. `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/w9/n.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

- **Language**: only sent if the current language is in the model’s `supportedLanguages` list (which is firmware‑gated in `b0.e(...)`). Sent as `SET_SETTING LANGUAGE` via `w9.i`. `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/b0.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/w9/i.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

- **Auto brightness**: if the model supports auto brightness, the app sends `SET_SETTING AUTO_BRIGHTNESS_ENABLED` via `w9.a`. `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/w9/a.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

- **Auto backlight (not SET_SETTING)**: if the model supports auto backlight, the app sends **`SET_BACKLIGHT`** (not `SET_SETTING`) via `w9.b`, gated by foreground/riding state + device settings flow. `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/w9/b.java`

- **Screen configuration**: if the model supports `supportsSpeedometerOnNavigationScreen`, the app sends `SET_SETTING SCREEN_CONFIGURATION` (enables/disables nav speedometer) via `w9.k`. `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/w9/k.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

- **Easter egg**: seasonal toggle (`Dec 6–31` or `Jan 1–6`) sends `SET_SETTING EASTER_EGG` (CHRISTMAS_SANTA vs DISABLED) via `w9.g`. `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/w9/g.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

- **Custom values A/B/C**: three flows (`d9.d`) emit static `0` and are sent via `w9.e` as `SET_SETTING CUSTOM_VALUE_A/B/C` (firmware gate `>= 4.0.0` via `fa.c.o()`). `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/d9/d.java`, `apk-analysis/decompiled/sources/w9/e.java`, `apk-analysis/decompiled/sources/fa/c.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

- **GPS gyro fusion**: on settings sync, the app sends `SET_SETTING GPS_GYRO_FUSION_ENABLED` with value `0` via `w9.c` (firmware gate `>= 2.3.0` via `fa.c.d()`). `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/w9/c.java`, `apk-analysis/decompiled/sources/fa/c.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

- **Arrow style**: uses `SET_SETTING ARROW_STYLE` via `w9.d`, driven by a settings flow in `e9.i`. `apk-analysis/decompiled/sources/e9/i.java`, `apk-analysis/decompiled/sources/w9/d.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`

### RX Echo / Acknowledgment (Not Observed)
- The RX notification types (`co.beeline.device.o`) and parser (`co.beeline.device.n`) do **not** include any “setting changed” or “setting ack” message types; only firmware/hardware/UID, user‑triggered events, power status, orientation changes, etc. are parsed. There is no RX handler for `SET_SETTING` echoes in the decompiled notification parser. `apk-analysis/decompiled/sources/co/beeline/device/o.java`, `apk-analysis/decompiled/sources/co/beeline/device/n.java`, `apk-analysis/decompiled/sources/co/beeline/device/h0.java`

## Update: Units & Locale Handling
This section covers how unit preferences are stored, mapped to device settings, and formatted/localized for UI or map labels.

### Preference Storage & Defaults
- **Distance unit preference** uses `ga.a` with entries `METRIC`, `IMPERIAL_MILES`, `IMPERIAL_FEET`, `IMPERIAL_YARDS`, `IMPERIAL_METERS`, stored in shared prefs key `distance_units` with default `METRIC`. Serialization uses string values `"METRIC"`, `"IMPERIAL"` (miles), `"IMPERIAL_FEET"`, `"IMPERIAL_YARDS"`, `"IMPERIAL_METERS"`. `apk-analysis/decompiled/sources/ga/a.java`, `apk-analysis/decompiled/sources/wd/a.java`
- **Time format preference** is stored as `pref_time_format` with default `TWENTY_FOUR_HOUR` (`co.beeline.device.settings.i`). `apk-analysis/decompiled/sources/wd/a.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/i.java`
- **Device language preference** is stored as `device_language_preference` with a locale‑based default: it reads the first `Configuration` locale (`ef.d.c(context)`), maps it via `co.beeline.device.h.a(Locale)` (match language code + optional region), and falls back to `EN` if no match. `apk-analysis/decompiled/sources/vd/a.java`, `apk-analysis/decompiled/sources/ef/d.java`, `apk-analysis/decompiled/sources/co/beeline/device/h.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/d.java`

### Device Settings Mapping (Units)
- The app converts `ga.a` → device unit `co.beeline.device.settings.b` via `co.beeline.device.d0.a(...)` before sending `SET_SETTING`. `apk-analysis/decompiled/sources/co/beeline/device/d0.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/b.java`
- `SetDistanceUnit` (`w9.f`) applies firmware gates: `IMPERIAL_FEET`/`IMPERIAL_YARDS` require `fa.c.f()` (2.5.0) and `IMPERIAL_METERS` requires `fa.c.g()` (2.6.0), otherwise it downgrades to `IMPERIAL_DECIMAL`. `apk-analysis/decompiled/sources/w9/f.java`, `apk-analysis/decompiled/sources/fa/c.java`
- `SetSpeedUnit` (`w9.l`) derives speed unit from distance: `METRIC` → `KILOMETERS_PER_HOUR`, all imperial variants → `MILES_PER_HOUR`. `apk-analysis/decompiled/sources/w9/l.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/h.java`

### UI Formatting & Locale
- The distance formatter (`na.d`) formats numbers using `NumberFormat.getNumberInstance(locale)`; it uses **0 decimals** for short distances and **1 decimal** for long distances. If no locale is provided, it defaults to `Locale.getDefault()`. `apk-analysis/decompiled/sources/na/d.java`
- Unit thresholds and conversions: metric switches at **1000m**, imperial switches at **160.934m** (0.1 miles). Below the threshold it uses feet/yards/meters per the selected imperial variant; above it uses kilometers (metric) or miles (imperial). Conversions come from `gb.b` (meters ↔ km/mi/ft/yd). `apk-analysis/decompiled/sources/na/d.java`, `apk-analysis/decompiled/sources/gb/b.java`
- Mapbox label localization uses the first `Configuration` locale when available; otherwise it falls back to `Locale.getDefault()` and then `Locale.ENGLISH`. That locale is passed to `xn.b.b(style, locale, ...)` once the map style is loaded. `apk-analysis/decompiled/sources/co/beeline/ui/map/mapbox/BeelineMapboxMapKt$Init$2$1.java`
- UI time strings in `oa.a` use `DateFormat.getTimeInstance(3)` (system locale/time format). This is separate from the device time‑format preference stored in `pref_time_format`. `apk-analysis/decompiled/sources/oa/a.java`, `apk-analysis/decompiled/sources/wd/a.java`

## Ride Initiation
- Per-ride orchestrator: `e9.e` (constructed per device per ride). It creates all handlers in its ctor. `e9/e.java`
- Navigation mode selection: `co.beeline.device.c0.a(...)` decides Arrow / Polyline / TrackingOnly. `co/beeline/device/c0.java`
- Ride start entry: `e9.e.m()` launches coroutine `e9.e.d` if nav mode is non-null. `e9/e.java`
- **Display gate:** `e9.e.d` collects `deviceDisplayCoordinator.a()` (StateFlow<Boolean>) and only starts handlers when `true`. `e9/e.java`, `d9/a.java`
- **Screen setup:** `e9.e.l()` calls `device.g().e(navMode)` -> `ba.b.e()` -> `u9.b(ShowScreenV2)`. `ba/b.java`, `u9/b.java`
- **First-time alignment:** `ba.b.c()` shows `NAVIGATION_ALIGNMENT`. `ba/b.java`
- Firmware delay: `e9.e.d` waits 500ms for a specific firmware range. `e9/e.java`

## Ride Start Command
- `e9.h.f()` sends StartRide then wires tracker streams + button handlers. `e9/h.java`
- StartRide is `s9.x`: `SET_RIDE_STATUS` with epoch seconds. `s9/x.java`
- EndRide is `s9.d`: `SET_RIDE_STATUS` with `0xFFFFFFFF`. `s9/d.java`

## Ongoing Ride Management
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

## Notes / Gaps
- The exact code path that flips `deviceDisplayCoordinator.b(true)` during normal ride start was not found in this pass. The gate is consumed in `e9.e` but written elsewhere.
- Some batch builders referenced in `e9.c` and `e9.h` (e.g., `x9.*`, `ea.a`) were not expanded here.

## Update: deviceDisplayCoordinator.b(true) Writer Search
- The only explicit writer found in decompiled sources is in `NavigationOnboardingViewModel`:
  - `NavigationOnboardingViewModel.start()` maps `currentScreenFlow` to a boolean and passes it to `d9.a.b(z10)` via `setShouldShowOrientationAlignmentScreen`. `apk-analysis/decompiled/sources/co/beeline/ui/onboarding/navigation/NavigationOnboardingViewModel.java`
  - This means `deviceDisplayCoordinator` is toggled in the onboarding flow, not a clear ride-start path.
- I did **not** find any other direct calls to `deviceDisplayCoordinator.b(true)` in `apk-analysis/decompiled/sources`. The only other references are injection/constructor wiring (e.g., `i8/h.java`, `dd/c.java`, `e9/e.java`).
- Implication: the ride-start gate (`e9.e.d` collecting `deviceDisplayCoordinator.a()`) appears to be satisfied either by onboarding (alignment screen) or by some path not present in this decompiled set (or obfuscated into a non-obvious call site).

## Update: Byte-Level Encodings For Navigation Snapshot Batches (x9.*)
The navigation snapshot handler `e9.c.h(...)` uses `x9.*` builders to produce command batches. Below are the exact payloads from the `s9.*` classes they instantiate.

### Arrow Navigation Batch (`x9.a`)
`x9.a.a(jb.d)` returns `[SetBearing, SetAnticipationBearing, SetDistanceToWaypoint, SetJunctionIndicator]`. `apk-analysis/decompiled/sources/x9/a.java`
- **SetBearing** `s9.h`:
  - Bytes: `[0x09][bearing_u16_BE]`
  - `bearing` is `su.b.e(double)` (round) then cast to `short`. `s9/h.java`, `su/d.java`, `t8/b.java`
- **SetAnticipationBearing** `s9.g`:
  - Bytes: `[0x19][bearing_u16_BE]` or `[0x19][0xFF 0xFF]` if null
  - Null uses `(short)-1`. `s9/g.java`
- **SetDistanceToWaypoint** `s9.k`:
  - Bytes: `[0x08][distance_i32_BE]`
  - `distance` rounded via `su.b.e(double)`. `s9/k.java`
- **SetJunctionIndicator** `s9.n`:
  - Bytes: `[0x1C][indicator_u16_BE][exit_u8][roadref_ascii?]`
  - `indicator` from `x9.b` (short, see `x9/b.java`), `exit` is optional 1 byte, `roadref` optional ASCII string (<=10 chars; validated by regex). `s9/n.java`, `x9/b.java`

### Route Snapshot Batch (`x9.h`)
`x9.h.a(ib.h, product, firmware)` returns `[SetRouteStatus, SetEndRideButton, SetDistanceToDestination, SetEta, SetTimeRemaining, SetSpeedLimit, SetRouteProgress, SetWaypointInfo]`. `apk-analysis/decompiled/sources/x9/h.java`

## Update: Notification/Alert Pipeline (Beeps, LED, Notification Screens)
This section focuses on device-facing alerts (beeps/LED) and notification screens, including dismissal feedback from the device.

### TX: Notification Screens (`SET_NOTIFICATION_SCREEN`)
- Encoder: `t9.a` → `[SET_NOTIFICATION_SCREEN opcode][screen byte][time*10]`. The screen byte is the ordinal of `da.b` (e.g., `LOW_BATTERY`, `CHARGING`, `RESUME_RIDE`, `CLIMB_COMPLETE`, etc). `apk-analysis/decompiled/sources/t9/a.java`, `apk-analysis/decompiled/sources/da/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/u.java`
- Firmware gate: `t9.a.e(...)` requires `>= 2.6.0` (`fa.c.g()`), with no product capability gate. On `4.3.773`, this is enabled. `apk-analysis/decompiled/sources/t9/a.java`, `apk-analysis/decompiled/sources/fa/c.java`, `apk-analysis/decompiled/sources/p9/g.java`

### TX: Beeps (`PLAY_BEEPS`)
- Encoder: `q9.b` → `[PLAY_BEEPS opcode][count_u8][onDuration_u8][offDuration_u8]`. `apk-analysis/decompiled/sources/q9/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/u.java`

### TX: LED (`SET_LED`)
- Encoder: `q9.c` → `[SET_LED opcode][effect][red][green][blue][playbackCount][transition]`. `apk-analysis/decompiled/sources/q9/c.java`, `apk-analysis/decompiled/sources/co/beeline/device/u.java`
- Gates: requires `product.hasLed == true` and firmware `>= 3.3.0` (`fa.c.n()`). On `4.3.773`, this is enabled for LED-capable models. `apk-analysis/decompiled/sources/q9/c.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/fa/c.java`
- LED effects enum includes `OFF/ON/ON5S/BLINK/FLASH/PULSE/RAINBOW/ALERT`. `apk-analysis/decompiled/sources/co/beeline/device/i.java`

### Navigation Alerts (Turns + Speed Cameras)
- **Turn notifications** (`TURN_UPCOMING`, `TURN_NOW`): `x9.f` builds a batch of beeps + LED when enabled by device settings.  
  - Beeps: `count=1` (upcoming) or `count=2` (now), `on=10`, `off=10`.  
  - LED: `BLINK` with `playbackCount=1` (upcoming) or `2` (now), RGB = `-1` (device default).  
  - Emission path: `e9.c.j(ac.b)` → `x9.f.a(product, type)` → `a0.m(list)`.  
  `apk-analysis/decompiled/sources/x9/f.java`, `apk-analysis/decompiled/sources/e9/c.java`, `apk-analysis/decompiled/sources/ac/b.java`
- **Speed camera alerts**: `x9.e` builds a batch of beeps + LED, triggered by `e9.c.i()` (via `onSpeedCameraNotification`).  
  - Beeps: `count=5`, `on=10`, `off=5`.  
  - LED: `ALERT` if firmware `>= 4.3.0` (`fa.c.r()`), else `BLINK` (RGB defaults).  
  - Gated by `MOTO2` + `showSpeedCameras` + device settings flag (`deviceSettings.i()`); see `e9.c.g()` / `e9.c.n()`.  
  `apk-analysis/decompiled/sources/x9/e.java`, `apk-analysis/decompiled/sources/e9/c.java`, `apk-analysis/decompiled/sources/fa/c.java`, `apk-analysis/decompiled/sources/co/beeline/device/b0.java`

### Find My Beeline (Settings)
- The “Find My Beeline” coordinator (`d9.c`) repeatedly sends **both** beeps + LED every ~3 seconds while active:  
  - Beeps: `count=2`, `on=10`, `off=10` (`q9.b`).  
  - LED: `RAINBOW` with RGB `-1/-1/-1`, `playbackCount=1`, `transition=0` (`q9.c`).  
  - Emission path: `a0.m(list)` where the list is `[q9.b, q9.c]`, driven by a 3‑second timer flow.  
  `apk-analysis/decompiled/sources/d9/c.java`, `apk-analysis/decompiled/sources/q9/b.java`, `apk-analysis/decompiled/sources/q9/c.java`

### RX: Notification Screen Change + Dismissal Reasons
- Device notifications include `NOTIFICATION_SCREEN_CHANGE` (`z.NOTIFICATION_SCREEN_CHANGE`), parsed by `h0.e(...)` into `l.g.e` with:  
  - `screen` = `da.b` (notification screen type).  
  - `reason` = `da.b.a` enum: `DISPLAYED`, `DISMISSED_BY_USER`, `DISMISSED_DUE_TO_TIMEOUT`, `DISMISSED_AS_NO_LONGER_RELEVANT`.  
  `apk-analysis/decompiled/sources/co/beeline/device/z.java`, `apk-analysis/decompiled/sources/co/beeline/device/h0.java`, `apk-analysis/decompiled/sources/da/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/l.java`
- `i8.f.R(...)` routes `l.g.e` into the `a0.e()` flow (`f38481p`) with no additional filtering. `apk-analysis/decompiled/sources/i8/f.java`, `apk-analysis/decompiled/sources/co/beeline/device/a0.java`
- **Dismissal handling observed** (end/stop/road‑rating notifications): `e9.g` sends `t9.a` for `aa.a` screens (EndRide, StopRide, RatePositive, RateNegative) and then collects `a0.e()` events.  
  - It **ignores** events where `screen == target` and `reason == DISPLAYED`.  
  - Any other reason for that screen is treated as a dismissal and triggers `aa.c` flags via `g(aa.a).setValue(true)`.  
  `apk-analysis/decompiled/sources/e9/g.java`, `apk-analysis/decompiled/sources/t9/a.java`, `apk-analysis/decompiled/sources/da/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/a0.java`

### Other Notification Screen Emitters (No dismissal handling found)
- Location permissions/services warnings: `co.beeline.device.f0` sends `LOCATION_PERMISSION_REQUIRED` and `LOCATION_SERVICES_REQUIRED` via `t9.a`. `apk-analysis/decompiled/sources/co/beeline/device/f0.java`, `apk-analysis/decompiled/sources/t9/a.java`
- Moving state transitions: `ea.a` sends `RESUME_RIDE` or `STOP_RIDE` notification screens when the moving state crosses manual pause boundaries. `apk-analysis/decompiled/sources/ea/a.java`, `apk-analysis/decompiled/sources/t9/a.java`
- Climb complete: `e9.f` sends `CLIMB_COMPLETE` notifications. `apk-analysis/decompiled/sources/e9/f.java`, `apk-analysis/decompiled/sources/t9/a.java`

## Areas For Further Expansion
- Trace **who triggers** turn notifications (`e9.c.j(ac.b)`) and speed camera alerts (`e9.c.i()`), and the conditions that call those methods. `apk-analysis/decompiled/sources/e9/c.java`
- Map **which notification screens** are surfaced during onboarding/OOBE (`OOBE_GREETING`, onboarding road rating, etc.) and how they are dismissed. `apk-analysis/decompiled/sources/da/b.java`, `apk-analysis/decompiled/sources/e9/g.java`
- Document **alert gating** for `supportsAlerts` and `hasLed` across device models, including firmware gates in `q` where relevant. `apk-analysis/decompiled/sources/co/beeline/device/q.java`
- Confirm whether any onboarding or migration logic sets **distance units based on locale** beyond the `distance_units` default in `wd.a` (no other call sites found yet). `apk-analysis/decompiled/sources/wd/a.java`
- Identify **where the time‑format preference is applied** in UI surfaces (if any), versus the system‑locale `DateFormat` path in `oa.a`. `apk-analysis/decompiled/sources/wd/a.java`, `apk-analysis/decompiled/sources/oa/a.java`

- **SetRouteStatus** `s9.r`:
  - Bytes: `[0x1B][status_u8]`
  - Status derived from `ib.i` (on/off route) and `ib.f` (reroute state). Some statuses are remapped based on firmware or device capabilities. `s9/r.java`, `x9/d.java`
- **SetEndRideButton** `s9.l`:
  - Bytes: `[0x20][show_u8]` where `show` is boolean. `s9/l.java`
- **SetDistanceToDestination** `s9.j`:
  - Bytes: `[0x1E][distance_i32_BE]` and **if** firmware >= `fa.c.q()` and elevation present, append `[elevation_i32_BE]`.
  - Values are rounded via `su.b.e(double)`. `s9/j.java`
- **SetEta** `s9.m` or `s9.a`:
  - Normal: `[0x21][hour_u8][minute_u8]`
  - Clear: `s9.a` emits `[0x21][0x00][0xFF]`. `s9/m.java`, `s9/a.java`
- **SetTimeRemaining** `s9.u` or `s9.c`:
  - Normal: `[0x22][hours_u8][minutes_u8]`
  - Clear: `s9.c` emits `[0x22][0x00][0xFF]`. `s9/u.java`, `s9/c.java`
- **SetSpeedLimit** `s9.t`:
  - Bytes: `[0x25][speed_i32_BE]`
  - `speed_i32` is `o9.a.a(speed)` → `round(speed * 100)`. `s9/t.java`, `o9/a.java`
- **SetRouteProgress** `s9.q`:
  - If firmware >= `fa.c.q()` (v4.3+):
    - `[0x1A][route_u16_BE][elev_u16_BE]` where each is `round(progress * 4095)`.
  - Else if firmware >= `fa.c.c()` (v4.2):
    - `[0x1A][percent_u8]` where `percent = floor(progress * 100)`.
  - Else (legacy): uses waypoint-style packing `[0x13][current_u8][total_u8]` with `current = floor(9 * progress)`, `total = 10`.
  - See `s9/q.java` for exact branch logic.
- **SetWaypointInfo** `s9.w`:
  - If device supports waypoint screen for firmware:
    - `[0x13][current_u8][total_u8]`
  - Otherwise clamps both values to max 10 and sends `[0x13][min(current,10)][min(current,10)+min(total-current,10)]`.
  - `s9/w.java`

### Polyline Snapshot Batch (`x9.g`)
`x9.g.a(wb.e)` returns `[SetDistanceToWaypoint, SetJunctionIndicator]`. `apk-analysis/decompiled/sources/x9/g.java`
- Uses the same `s9.k` and `s9.n` formats described above.

### Alert/LED Batches (`x9.e`, `x9.f`)
These are used by `e9.c.m(...)` and `e9.c.j(...)` for speed camera alerts and turn notifications.
- **PlayBeeps** `q9.b`:
  - Bytes: `[0x23][count_u8][on_u8][off_u8]`. `q9/b.java`
- **SetLed** `q9.c`:
  - Bytes: `[0x26][effect_u8][red_u8][green_u8][blue_u8][playback_u8][transition_u8]`. `q9/c.java`
- Both are conditionally included based on device capabilities in `x9.e` and `x9.f`. `x9/e.java`, `x9/f.java`
- **Speed camera alert pattern** (`x9.e`, triggered by `e9.c.i()`):
  - Beeps (if `product.getSupportsAlerts()`): `PlayBeeps(count=5, on=10, off=5)` → `[0x23][0x05][0x0A][0x05]`. `x9/e.java`, `q9/b.java`, `e9/c.java`
  - LED (if `product.getHasLed()`): effect depends on firmware gate `fa.c.r()`.
    - `fw >= fa.c.r()` → `SetLed(effect=ALERT, red=0xFF, green=0x00, blue=0x00, playback=1, transition=0)` → `[0x26][ALERT][0xFF][0x00][0x00][0x01][0x00]`. `x9/e.java`, `q9/c.java`, `fa/c.java`
    - else → `SetLed(effect=BLINK, red=0xFF, green=0x00, blue=0x00, playback=4, transition=0)` → `[0x26][BLINK][0xFF][0x00][0x00][0x04][0x00]`. `x9/e.java`, `q9/c.java`, `fa/c.java`
- **Turn notification patterns** (`x9.f`, triggered by `e9.c.j(ac.b)` when `deviceSettings.i()` is true):
  - `TURN_UPCOMING`:
    - Beeps: `PlayBeeps(count=1, on=10, off=10)` → `[0x23][0x01][0x0A][0x0A]`. `x9/f.java`, `q9/b.java`, `ac/b.java`, `e9/c.java`
    - LED: `SetLed(effect=BLINK, red=0xFF, green=0xFF, blue=0xFF, playback=1, transition=0)` → `[0x26][BLINK][0xFF][0xFF][0xFF][0x01][0x00]`. `x9/f.java`, `q9/c.java`
  - `TURN_NOW`:
    - Beeps: `PlayBeeps(count=2, on=10, off=10)` → `[0x23][0x02][0x0A][0x0A]`. `x9/f.java`, `q9/b.java`, `ac/b.java`
    - LED: `SetLed(effect=BLINK, red=0xFF, green=0xFF, blue=0xFF, playback=2, transition=0)` → `[0x26][BLINK][0xFF][0xFF][0xFF][0x02][0x00]`. `x9/f.java`, `q9/c.java`

### Notification Screens & Dismissal
The device’s notification screen pipeline uses `SET_NOTIFICATION_SCREEN` (`t9.a`) and is acknowledged only via RX `NOTIFICATION_SCREEN_CHANGE` events (no explicit TX “dismiss” command seen).
- **TX encoder**: `t9.a` emits `[0x1D][screen_u8][duration_u8]` where `duration_u8 = time * 10`. `t9/a.java`
- **RX acknowledgment type**: `l.g.e` is `NotificationScreenChange(screen, reason)` with `reason` in `{DISPLAYED, DISMISSED_BY_USER, DISMISSED_DUE_TO_TIMEOUT, DISMISSED_AS_NO_LONGER_RELEVANT}`. `co/beeline/device/l.java`, `da/b.java`
- **Onboarding notification screens** (`aa.a` → `da.b.ONBOARDING_*`):
  - Selection gate: device must support onboarding and firmware `>= fa.c.n()`. If a screen hasn’t been seen yet, it is chosen in the order EndRide → StopRide → RatePositive → RateNegative (and only after rideCount > 1 for the rating screens). `aa/a.java`
  - When triggered (`e9.g.h()`): the app sends `SET_NOTIFICATION_SCREEN` with `time=0` and then starts listening to RX `NotificationScreenChange` for that screen. `e9/g.java`, `t9/a.java`
  - **Dismissal logic**: the listener ignores the `DISPLAYED` event for the expected screen and marks the onboarding flag as “seen” on the first **non‑DISPLAYED** event (dismissed, timeout, no longer relevant, or screen change). This acts as the implicit acknowledgment path. `e9/g.java`, `co/beeline/device/l.java`, `da/b.java`, `aa/c.java`
- **Road rating feedback**:
  - When a `LocationRating` user event arrives, the app invokes the rate‑road callback and pushes a short notification screen: `HAPPY_FACE` for positive, `SAD_FACE` for negative, with `time=1`. `e9/i.java`, `t9/a.java`, `da/b.java`
- **Climb complete**:
  - If the device is on the MAP_NAVIGATION/ELEVATION_OVERVIEW screen, the app sends `CLIMB_COMPLETE` with `time=3`. `e9/f.java`, `t9/a.java`, `da/b.java`

### Settings Propagation (SET_SETTING and Related)
The app uses a mix of `SET_SETTING` (opcode `0x07`) and a few dedicated opcodes to push device preferences. There is **no RX echo/ack** for settings; the RX enum `co.beeline.device.o` does not include any setting-change type, and the RX parser only handles firmware/hardware/UID/power/user events. `co/beeline/device/o.java`, `co/beeline/device/n.java`, `co/beeline/device/h0.java`

- **SET_SETTING encoder**: `w9.o` → `[0x07][setting_u8][value_u8]` where `setting_u8` is `co.beeline.device.settings.g` ordinal. `w9/o.java`, `co/beeline/device/settings/g.java`
- **Distance + speed units** (propagated together from the unit preference flow):
  - On each unit change, the app sends **both** `SetDistanceUnit` and `SetSpeedUnit`. `d9/b.java`
  - `SetDistanceUnit` (`w9.f`) targets `settings.g.DISTANCE_UNIT` and **falls back** to `IMPERIAL_DECIMAL` unless firmware gates for feet/yards/meters are met (`fa.c.f()` / `fa.c.g()`). `w9/f.java`, `co/beeline/device/settings/b.java`, `fa/c.java`
  - `SetSpeedUnit` (`w9.l`) targets `settings.g.SPEED_UNIT` and maps any imperial distance unit to MPH (metric → KPH). `w9/l.java`, `co/beeline/device/settings/h.java`
- **Time format**: `SetTimeFormat` (`w9.m`) → `settings.g.TIME_FORMAT` from the time-format preference flow. `d9/b.java`, `w9/m.java`, `co/beeline/device/settings/i.java`
- **UI orientation**: `SetUiOrientation` (`w9.n`) → `settings.g.UI_ORIENTATION`. If the device does **not** support custom orientation, the app forces `TOP`. `d9/b.java`, `w9/n.java`, `co/beeline/device/q.java`
- **Language**: `SetLanguage` (`w9.i`) → `settings.g.LANGUAGE`, but only if the device firmware supports languages (`fa.c.l()`) **and** the chosen language is in `product.getSupportedLanguages()`; otherwise nothing is sent. `d9/b.java`, `w9/i.java`, `co/beeline/device/b0.java`, `co/beeline/device/settings/d.java`
- **Auto brightness**: `EnableAutoBrightness` (`w9.a`) → `settings.g.AUTO_BRIGHTNESS_ENABLED`, only on devices with `getSupportsAutoBrightness()`. `d9/b.java`, `w9/a.java`, `co/beeline/device/q.java`
- **Auto backlight** (not `SET_SETTING`): `EnableBacklight` (`w9.b`) uses opcode `SET_BACKLIGHT` `[0x0B][0/1]`, gated by `getSupportsAutoBacklight()`. `d9/b.java`, `w9/b.java`, `co/beeline/device/q.java`
- **Arrow style** (road‑rating UX): when road‑rating is enabled, the app maps a boolean to `PLUS_MINUS` vs `ARROWS` and sends `SetArrowStyle` (`w9.d`) → `settings.g.ARROW_STYLE`. `e9/i.java`, `w9/d.java`, `co/beeline/device/settings/a.java`
- **Easter egg**: `SetEasterEgg` (`w9.g`) → `settings.g.EASTER_EGG`, only during a date window (Dec 6–31 or Jan 1–6), otherwise `DISABLED`. `d9/b.java`, `w9/g.java`, `co/beeline/device/settings/c.java`
- **Screen configuration**: `SetScreenConfiguration` (`w9.k`) → `settings.g.SCREEN_CONFIGURATION` (DEFAULT vs DISABLE_NAVIGATION_SCREEN_SPEEDOMETER) when the device supports the nav-screen speedometer. `d9/b.java`, `w9/k.java`, `co/beeline/device/settings/f.java`, `co/beeline/device/q.java`
- **Custom values A/B/C**: `SetCustomSetting` (`w9.e`) sends `settings.g.CUSTOM_VALUE_{A,B,C}` with values from `d9.d` (default `0`). `d9/b.java`, `w9/e.java`, `d9/d.java`
- **GPS/gyro fusion**: `w9.c` sends `settings.g.GPS_GYRO_FUSION_ENABLED = 0` once when settings propagation starts. `d9/b.java`, `w9/c.java`

## Update: Byte-Level Encodings For Tracker Batches (ea.a)
`ea.a.a(trackerSnapshot, product, previousState)` returns a list with `SetRideStats` plus moving state and notification overlays. `apk-analysis/decompiled/sources/ea/a.java`

- **SetRideStats** `s9.p`:
  - Bytes: `[0x14][distance_i32_BE][elevation_i32_BE][avgSpeed_i32_BE][movingTime_u32_BE?]`
  - `distance` and `elevation` are rounded via `su.b.e(double)`.
  - `avgSpeed` uses `o9.a.a(speed)` → `round(speed * 100)`.
  - `movingTime` is only included when `z10` is true in `ea.a.c(...)` (typically on state transition); it is encoded as unsigned 32‑bit seconds. `s9/p.java`, `ea/a.java`
- **SetMovingState** `s9.o`:
  - Bytes: `[0x24][state_u8]` where `state` ordinal is `MOVING=0`, `AUTO_PAUSED=1`, `MANUALLY_PAUSED=2`. `s9/o.java`, `co/beeline/device/j.java`
- **Notification overlays** `t9.a`:
  - `RESUME_RIDE` or `STOP_RIDE` depending on transitions into/out of manual pause.
  - Bytes: `[0x1D][screen_u8][duration_u8]` with `duration = time * 10`. `t9/a.java`

## Encoding Primitives (shared)
- All multi‑byte numbers are big‑endian via `t8.b.b(Number, len)`. `t8/b.java`
- `su.b.e(double)` is `round(double)` with NaN guard and clamp to int range. `su/d.java`
- `o9.a.a(speed)` encodes speed in 0.01 units by `round(speed * 100)`. `o9/a.java`


## RX Protocol Mapping (Device → Phone)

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
| 11 | REQUEST_START_RIDE | `h0.f(...)` → `l.g.g` | `[4][11][type_u8][id_u16_BE?]` | `type`: `TRACKING`=1, `LOCATION`=2, `ROUTE`=3. Optional id if length >= 5. |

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


## RX Consumers (Where Notifications Are Used)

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
  - `co.beeline.device.f0` (start‑ride coordinator) triggers ride start based on request type and optional id, with location‑settings gating.

**BACKLIGHT_CHANGE** → parsed as `l.g.a` but **not consumed**
- `i8.f.R` has no handler for `l.g.a`, so this event is ignored.
