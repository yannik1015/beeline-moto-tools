# Notes / Gaps
- The exact code path that flips `deviceDisplayCoordinator.b(true)` during normal ride start was not found in this pass. The gate is consumed in `e9.e` but written elsewhere.
- Some batch builders referenced in `e9.c` and `e9.h` (e.g., `x9.*`, `ea.a`) were not expanded here.


# Update: deviceDisplayCoordinator.b(true) Writer Search
- The only explicit writer found in decompiled sources is in `NavigationOnboardingViewModel`:
  - `NavigationOnboardingViewModel.start()` maps `currentScreenFlow` to a boolean and passes it to `d9.a.b(z10)` via `setShouldShowOrientationAlignmentScreen`. `apk-analysis/decompiled/sources/co/beeline/ui/onboarding/navigation/NavigationOnboardingViewModel.java`
  - This means `deviceDisplayCoordinator` is toggled in the onboarding flow, not a clear ride-start path.
- I did **not** find any other direct calls to `deviceDisplayCoordinator.b(true)` in `apk-analysis/decompiled/sources`. The only other references are injection/constructor wiring (e.g., `i8/h.java`, `dd/c.java`, `e9/e.java`).
- Implication: the ride-start gate (`e9.e.d` collecting `deviceDisplayCoordinator.a()`) appears to be satisfied either by onboarding (alignment screen) or by some path not present in this decompiled set (or obfuscated into a non-obvious call site).


# Areas For Further Expansion
- Trace **who triggers** turn notifications (`e9.c.j(ac.b)`) and speed camera alerts (`e9.c.i()`), and the conditions that call those methods. `apk-analysis/decompiled/sources/e9/c.java`
- Map **which notification screens** are surfaced during onboarding/OOBE (`OOBE_GREETING`, onboarding road rating, etc.) and how they are dismissed. `apk-analysis/decompiled/sources/da/b.java`, `apk-analysis/decompiled/sources/e9/g.java`
- Document **alert gating** for `supportsAlerts` and `hasLed` across device models, including firmware gates in `q` where relevant. `apk-analysis/decompiled/sources/co/beeline/device/q.java`
- Confirm whether any onboarding or migration logic sets **distance units based on locale** beyond the `distance_units` default in `wd.a` (no other call sites found yet). `apk-analysis/decompiled/sources/wd/a.java`
- Identify **where the time‑format preference is applied** in UI surfaces (if any), versus the system‑locale `DateFormat` path in `oa.a`. `apk-analysis/decompiled/sources/wd/a.java`, `apk-analysis/decompiled/sources/oa/a.java`
- Validate **device‑side handling** for hidden interactions on VELO2/MOTO2/BOSCH (e.g., whether the firmware emits `EndRide` / `PauseRide` notifications instead of relying on app‑side button handling). `apk-analysis/decompiled/sources/co/beeline/device/q.java`, `apk-analysis/decompiled/sources/co/beeline/device/l.java`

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
The app uses a mix of `SET_SETTING` (opcode `0x07`) and a few dedicated opcodes to push device preferences. There is **no RX echo/ack** for settings; the RX enum `co.beeline.device.o` does not include any setting-change type, and the RX parser handles the firmware/hardware/UID/power events plus the `ORIENTATION_STATE_CHANGE` and `MAC_ADDRESS` opcodes (see `co/beeline/device/n.java:23-119`). The `USER_TRIGGERED_EVENT` branch also feeds the UI notification handset in `h0`. `co/beeline/device/o.java`, `co/beeline/device/n.java`, `co/beeline/device/h0.java`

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
