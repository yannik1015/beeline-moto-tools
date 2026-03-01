# Update: Handshake & Connection Lifecycle (Firmware/Hardware/UID, App Status, Phone Battery, Geomagnetics)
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
- Scheduling: `d9.b` maps location updates (`ab.l.j()` → `r8.t`) through the geomagnetics provider (`cb.c.a(r8.t)`) to `cb.b`, then emits `SetGeomagnetics` via `t8.d.i(..., f28691n)` where `f28691n = 5 min`. `apk-analysis/decompiled/sources/d9/b.java`, `apk-analysis/decompiled/sources/t8/d.java`
  The `t8.d.i` operator is a throttle-first reduction, so a message only fires when a new location sample is available and is capped to at most one transmission per 5-minute window; there is no independent timer that sends geomagnetic samples while the location provider is silent.

### Calibration & Time Sync (Not Found in Use)
- The opcodes `FORCE_CALIBRATION`, `GET_CALIBRATION_OFFSET`, `SET_CALIBRATION_OFFSET`, and `GET_GYRO_CALIBRATION_STATUS` exist in `co.beeline.device.u`, but I did **not** find any call sites that send them in this decompiled set. `apk-analysis/decompiled/sources/co/beeline/device/u.java`
- I did **not** find a “set time / time sync” command path. Time **format** is a device setting (`SET_SETTING` with `TIME_FORMAT`), but there is no explicit time sync message in the BLE send path here. `apk-analysis/decompiled/sources/w9/m.java`, `apk-analysis/decompiled/sources/co/beeline/device/settings/g.java`


# Update: Battery / Power State Side Effects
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
