# Update: Notification/Alert Pipeline (Beeps, LED, Notification Screens)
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
  - LED: `ALERT` if firmware `>= 4.3.0` (`fa.c.r()`), else `BLINK` with the fallback command hard-coding `red=-1`, `green=0`, `blue=0` and `playbackCount=4`, so every legacy fall-back is a red blink rather than a device-default color.  
  - Gated by `MOTO2` + `showSpeedCameras` + device settings flag (`deviceSettings.i()`); see `e9.c.g()` / `e9.c.n()`.  
  `apk-analysis/decompiled/sources/x9/e.java`, `apk-analysis/decompiled/sources/e9/c.java`, `apk-analysis/decompiled/sources/fa/c.java`, `apk-analysis/decompiled/sources/co/beeline/device/b0.java`

### Find My Beeline (Settings)
- The “Find My Beeline” coordinator (`d9.c`) repeatedly sends **both** beeps + LED every ~3 seconds while active:  
  - Beeps: `count=2`, `on=10`, `off=10` (`q9.b`).  
  - LED: `RAINBOW` with RGB `-1/-1/-1`, `playbackCount=1`, `transition=0` (`q9.c`).  
  - Emission path: `a0.m(list)` where the list is `[q9.b, q9.c]`, driven by a 3‑second timer flow.  
  `apk-analysis/decompiled/sources/d9/c.java`, `apk-analysis/decompiled/sources/q9/b.java`, `apk-analysis/decompiled/sources/q9/c.java`

### Command gating before the emitter
- Every list emitted by `x9.f`, `x9.e`, `d9.c`, etc. eventually reaches `a0.m`, but `i8/f` converts each entry via `d0` before writing to the connection. For `p9.g`-based commands this helper calls `gVar.b(...)` and returns `null` when the product/firmware gate fails, so the bytes are silently dropped and never leave the device connection. `gVar.b` requires `f(product)` and the firmware version returned by `e(product)`/`d(product)` to pass, which lets `SetLed` enforce `product.getHasLed()` plus the LED gate in the emitters. The product object exposes `getSupportsAlerts()` and `getHasLed()` getters that callers already check, but the `i8/f` emitter is the last line of defense signing off on the final capability/firmware requirements before a beep or LED is sent.  
  `apk-analysis/decompiled/sources/i8/f.java:1614-1630`, `apk-analysis/decompiled/sources/p9/g.java:8-32`, `apk-analysis/decompiled/sources/q9/c.java:32-59`, `apk-analysis/decompiled/sources/co/beeline/device/q.java:260-315`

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
