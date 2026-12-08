# Update: Device Capability Matrix & Firmware Gates (`co.beeline.device.q`, `co.beeline.device.b0`)
This section captures the per‑model capability flags and the firmware gates used by the app to decide which features/commands are enabled.

> Cross‑verified against Beeline Android APK **v4.2.9196** (model enum `w11`): every per‑model gate and flag below matches, including MOTO2's `waypointScreenSupportedVersion = 4.1.0` and `elevationGraphSupportedVersion = null`. The Python mirror of this matrix is `src/ble/models.py` (used for command capability warnings on classic Moto/Velo devices).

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


# Update: Hidden Interactions & Feature Flags (Riding Buttons)
This section focuses on **hidden interactions** (long‑press button behaviors) and the model/firmware feature flags that decide whether the app or the device owns those behaviors.

### Button Press Event Model (Input for Hidden Interactions)
- Button presses arrive as `co.beeline.device.l.g.b` with:
  - `length` = `SHORT` or `LONG`
  - `screen` = `da.e` (screen type)
  - `direction` = `co.beeline.device.b` (`UP`, `RIGHT`, `DOWN`, `LEFT`)  
  `apk-analysis/decompiled/sources/co/beeline/device/l.java`, `apk-analysis/decompiled/sources/da/e.java`, `apk-analysis/decompiled/sources/co/beeline/device/b.java`

### Which Screens Support Hidden Interactions
Hidden interactions are **screen‑gated**, and the gate depends on the screen model in use:
- **Screen enum (`da.c`)**: `getSupportsRidingHiddenInteractions()` returns `true` for  
  `NAVIGATION`, `SPEEDOMETER`, `CURRENT_STATS`, `CLOCK`, `BATTERY_INFO`, `RIDE_STATS_DISTANCE`, `RIDE_STATS_TIME`, `NAVIGATION_MAP`, `RIDE_JOURNEY_INFO`, `RIDE_MANUAL_PAUSE`.  
  `apk-analysis/decompiled/sources/da/c.java`
- **Screen loop model (`da.d`)**: `getSupportsRidingHiddenInteractions()` returns `true` when the **loop** is  
  `MAP_NAVIGATION`, `ARROW_NAVIGATION`, or `TRACKING`.  
  `apk-analysis/decompiled/sources/da/d.java`

### Hidden Interactions: Device‑Handled vs App‑Handled
- `q.isHiddenInteractionsHandledByDevice(firmware)` is the **feature gate** that decides whether the app should act on hidden interactions.  
  - **VELO/MOTO/MOTO_METAL/MOTO_TRIUMPH/MOTO_LOUIS**: `false` (app handles).  
  - **VELO2/MOTO2/BOSCH**: `true` when firmware `>= 3.0.0`.  
  Given target firmware **4.3.773** (treated as `>= 4.3.0`), VELO2/MOTO2/BOSCH are **device‑handled** for hidden interactions.  
  `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/fa/c.java`, `apk-analysis/decompiled/sources/fa/b.java`

### Hidden Interaction: End‑Ride (Long‑Press Up)
- In the ride interaction handler (`e9.a`), a **long UP** press on a screen that supports hidden interactions triggers the **end‑ride confirmation** flow **only when** hidden interactions are **not** device‑handled.  
  - Action: calls `RideModeController.d()` → `ShowScreenV2(END_RIDE_CONFIRMATION)`.  
  `apk-analysis/decompiled/sources/e9/a.java`, `apk-analysis/decompiled/sources/ba/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/l.java`

### Hidden Interaction: Arrow-Navigation Short Up
- The ride handler also shortcuts the confirmation flow when a live tracker snapshot exists (`ib.h.k()`), the model advertises `supportsEndRideButtonOnArrowNavigationScreen`, the active screen is `ARROW_NAVIGATION`, and a **short UP** press arrives. That sequence calls `RideModeController.d()` → `ShowScreenV2(END_RIDE_CONFIRMATION)` immediately, letting drivers with the supported hardware finish rides directly from navigation even when hidden interactions are device-managed.  
  `apk-analysis/decompiled/sources/e9/a.java:388-406`

### Feature Flag: End‑Ride Button Mapping (Confirm vs Cancel)
- If the device **does not support end‑ride notifications** and the current screen is `END_RIDE_CONFIRMATION`, the app maps short button presses using the **model‑specific** `endRideButtonBehaviour`:
  - `UP_DOWN`: short **DOWN** confirms end ride; short **UP** exits/cancels (shows distance overlay via `RideModeController.h()`).  
  - `LEFT_RIGHT`: short **RIGHT** confirms end ride; short **LEFT** exits/cancels.  
  `apk-analysis/decompiled/sources/e9/a.java`, `apk-analysis/decompiled/sources/ba/b.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/co/beeline/device/a.java`, `apk-analysis/decompiled/sources/co/beeline/device/b.java`

### Hidden Interaction: Manual Pause/Resume (Long‑Press Down)
- The tracker handler (`e9.h`) installs a hidden‑interaction listener **only if**:
  - `supportsMovingState == true`, and
  - hidden interactions are **not** device‑handled.  
  When active, a **long DOWN** press on a screen that supports hidden interactions toggles the tracker between pause/resume (`tracker.k()` → `tracker.o()` else `tracker.m()`).  
  `apk-analysis/decompiled/sources/e9/h.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/co/beeline/device/l.java`, `apk-analysis/decompiled/sources/da/c.java`

### Hidden Interaction: Waypoint Skipping (Short Presses)
- The waypoint handler (`e9.l`) listens to button presses on navigation screens and performs **hidden waypoint skipping** when:
  - `q.isWaypointSkippingHiddenInteractionEnabled(firmware)` is true, and
  - the device is on a navigation screen, with extra guards to suppress the behavior during certain map‑navigation waypoint prompts.  
  `apk-analysis/decompiled/sources/e9/l.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/co/beeline/device/l.java`
- The **button mapping** is controlled by `q.getWaypointSkippingHiddenInteractionButtonBehaviour()`:
  - `UP_DOWN`: short **UP** → next waypoint, short **DOWN** → previous.  
  - `LEFT_RIGHT`: short **RIGHT** → next waypoint, short **LEFT** → previous.  
  `apk-analysis/decompiled/sources/e9/l.java`, `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/co/beeline/device/a.java`, `apk-analysis/decompiled/sources/co/beeline/device/b.java`
- Gate behavior: `isWaypointSkippingHiddenInteractionEnabled(firmware)` returns `true` if `isWaypointSkippingHiddenInteractionAlwaysEnabled` **or** the device **does not** support the waypoint screen at that firmware. This means models with **always‑enabled = false** only use hidden‑interaction skipping when the waypoint screen is **unsupported**.  
  `apk-analysis/decompiled/sources/co/beeline/device/q.java`
