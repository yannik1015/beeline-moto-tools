# Device Capabilities & Notifications CLI Audit

## Scope
- Deep dive chunk 3 of the audit, which covers the per-model capability matrix in `apk-analysis/ride-ble-analysis/device-capabilities-and-flags.md` and the notification/alert pipeline in `apk-analysis/ride-ble-analysis/notifications-and-alerts.md`.
- Contrast that documented gating with the CLI commands that send alerts (`beep`, `led`, `notification`) or surface device metadata.

## Findings

### 1. Alert command gating is missing (High confidence)
- **CLI behavior:** `cmd_beep`/`cmd_led` always send `PLAY_BEEPS` and `SET_LED`, regardless of which model or firmware version is connected.
- **App expectation:** the docs explain that `SET_LED` is gated by `product.hasLed` plus firmware ≥ 3.3 (`fa.c.n()`), and every alert command path reaches `i8/f`/`p9/g` which enforces `supportsAlerts` and the firmware gate before emitting bytes. Without those gates, unsupported devices simply drop the packet and the user never gets feedback.
- **Proposed fix:** after fetching firmware/hardware info, derive the same capability flags the app uses (e.g., `supportsAlerts`, `hasLed`, the firmware thresholds defined in `co.beeline.device.q`/`b0`). Store the resulting capabilities on `CommandContext` or `BeelineConnection` and make `cmd_beep`/`cmd_led` check them before issuing the command, emitting a warning when the command is blocked. This mirrors the app’s emitter/hardware gating and stops users from blindly firing commands that can never work.
- **Confidence:** High.

### 2. Notification screen commands are not gated (Medium confidence)
- **CLI behavior:** `cmd_notification` unconditionally calls `set_notification_screen` with the requested enum, relying on the user or the emitter to decide whether the device supports it.
- **App expectation:** the docs say `SET_NOTIFICATION_SCREEN` is only available on firmware ≥ 2.6 (`fa.c.g()`), and the app will only build `t9.a` events when that gate passes. Sending the command before 2.6 either does nothing or risks confusing the device state transitions (there is also gating tied to `supportsAlerts` for some notifications).
- **Proposed fix:** read the firmware version as soon as the connection is established, interpret it with the same major/minor-only comparison (e.g., a helper that mirrors `fa.b.g`), and reject/warn on `notification` requests that arrive before 2.6. If the CLI adds a capability cache anyway, reuse it so the command line can show “notification screens unavailable on this firmware” and avoid silent no-ops.
- **Confidence:** Medium.

### 3. Compound notification flows are absent (Medium confidence)
- **CLI behavior:** users can only emit single commands (`PLAY_BEEPS`, `SET_LED`, `SET_NOTIFICATION_SCREEN`). There is no way to reproduce the documented sequences such as the turn/arrival beeps (`x9.f`), speed-camera alert (`x9.e`), or the Find My Beeline beacon (`d9.c`) that bundle beeps and LED effects together and respect firmware/hasLed gates.
- **App expectation:** the reverse-engineered flows explicitly build `a0.m` payloads containing both beep and LED commands, with predictable counts/durations and LED effects (e.g., `BLINK` for turns, `ALERT` for speed cameras when firmware ≥ 4.3, `RAINBOW` for Find My Beeline). The app also enforces per-model feature flags (`supportsAlerts`, `hasLed`) before running those flows.
- **Proposed fix:** add higher-level CLI/TUI actions (e.g., `alert_turn now|upcoming`, `alert_speed_camera`, `find_my_beeline`) that send the documented combinations in the same order and warn when the capability cache marks led/beep as unavailable. This would make the CLI a better repro tool for the documented alert pipeline and help spot gating regressions by comparing device reactions to both commands at once.
- **Confidence:** Medium.

### 4. The per-model capability matrix is never surfaced (Medium confidence)
- **CLI behavior:** the CLI only exposes raw firmware/hardware/version queries; it does not translate that metadata into the model-specific flags listed in the capability doc (`supportsMovingState`, `supportsEndRideButtonOnArrowNavigationScreen`, `supportsPolylineInterface`, `supportsOnboarding`, etc.). That means commands such as `moving_state`, `notification`, or hidden interaction helpers have no knowledge of whether the current model/firmware supports them.
- **App expectation:** the companion document shows how the app uses `co.beeline.device.q`/`b0` to decide whether the device owns hidden interactions, whether the waypoint screen is available, and when to surface end-ride buttons. Without that translation, the CLI may present unsupported options and cannot reproduce gating-dependent flows (e.g., gating manual pause to models with `supportsMovingState`).
- **Proposed fix:** encode a distilled version of the capability matrix in the CLI (mapping hardware/product IDs and firmware ranges to boolean flags). After the connection handshake, mark the current session with those flags so commands can enable/disable themselves, the UI can show which features are available, and future audits (e.g., hidden interactions, notifications) can rely on the same source of truth as the app.
- **Confidence:** Medium.

## Next steps
1. Capture the capability matrix from `co.beeline.device.q`/`b0`, implement the gate helpers locally, and use them to gate alert/notification commands.
2. Add compound notification flows that mirror `x9.f`, `x9.e`, and `d9.c`, ensuring they reuse the new capability cache.
3. Expand the audit folder with similar reports for other deep-dive chunks (hidden interactions, ride flow, etc.).
