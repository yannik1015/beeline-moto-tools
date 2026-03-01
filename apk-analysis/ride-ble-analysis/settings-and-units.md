# Update: Settings Propagation (SET_SETTING + Related Commands)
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


# Update: Units & Locale Handling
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
- Mapbox label localization uses the first `Configuration` locale when available; otherwise it falls back to `Locale.getDefault()` and then `Locale.ENGLISH`. That locale is passed to `xn.b.b(style, locale, ...)` once the map style is loaded. Verified in `apk-analysis/decompiled/sources/co/beeline/ui/map/mapbox/BeelineMapboxMapKt$Init$2$1.java` (`invokeSuspend` + `invokeSuspend$lambda$1`).
- UI time strings in `oa.a` use `DateFormat.getTimeInstance(3)` (system locale/time format). This is separate from the device time‑format preference stored in `pref_time_format`. `apk-analysis/decompiled/sources/oa/a.java`, `apk-analysis/decompiled/sources/wd/a.java`
