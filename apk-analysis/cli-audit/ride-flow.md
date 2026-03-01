# CLI vs Ride Flow: Start/End Sequences

Summary of how the TUI/command-line sequences deviate from the ride-flow lifecycle described in `apk-analysis/ride-ble-analysis/ride-flow.md`.

## Discrepancies & Fixes

1. **Display readiness gating is missing**
   - Doc: `e9.e.d` waits on `deviceDisplayCoordinator.a()` before kicking off handlers, so the ride sequence only starts once the device display is fully ready (see "Ride Initiation" > "Display gate" and the gating coroutine in `apk-analysis/decompiled/sources/e9/e.java`).
   - CLI: `_run_start_ride_sequence` in `src/tui/app.py:403-416` immediately flips the phone status, sets a navigation screen, sleeps for 0.5 s, and then sends `SET_RIDE_STATUS`/`SET_MOVING_STATE` without verifying that the watch has finished rendering or acknowledged the screen change.
   - Proposed fix: rework the CLI sequence to wait for a display-ready notification (analogous to `deviceDisplayCoordinator.a()` or the device's ACK to the `set_screen` command) before sending ride-status/moving-state packets. This could be implemented by listening for a specific RX event or by querying a connection helper so that the start sequence mirrors the gating behavior described in the docs.
   - Confidence: High

2. **First-time navigation alignment overlay is not shown**
   - Doc: After screen setup, `ba.b.c()` (called via `e9.e.l()` → `device.g().e(navMode)` → `ba.b.e()`) explicitly surfaces `NAVIGATION_ALIGNMENT` for new rides (`Ride Initiation` > `Screen setup` and `First-time alignment`).
   - CLI: The only UI change in `_run_start_ride_sequence` is `proto.set_screen(Screen.NAVIGATION)` or `Screen.NAVIGATION_MAP`. There is no branch that shows `Screen.NAVIGATION_ALIGNMENT`, so the first-time alignment step never occurs when driving the sequence via the CLI/TUI.
   - Proposed fix: introduce an optional flag or preference that sends `Screen.NAVIGATION_ALIGNMENT` before the normal navigation screen on the first start after boot (or when the user requests it) and waits for confirmation before continuing, matching the documented alignment flow.
   - Confidence: Medium

3. **End-ride flow ignores firmware/capability gates**
   - Doc: `e9.a` ("Button-Driven Interactions") evaluates `hiddenInteractionsHandledByDevice`, `supportsEndRideButtonOnArrowNavigationScreen`, `supportsEndRideNotification`, and the navigator snapshot before deciding whether to show the confirmation overlay, dismiss it, or call `endRide` immediately (see `apk-analysis/decompiled/sources/e9/a.java:384-433`).
   - CLI: `_run_end_ride_sequence` (`src/tui/app.py:424-453`) blindly sets `END_RIDE_CONFIRMATION`, waits for `UserEvent.END_RIDE`, and then ends the ride regardless of firmware capabilities or navigation state. There is no conditional handling in case the device expects the overlay to be deferred/hidden or supports a different confirmation button set.
   - Proposed fix: query the device capabilities (e.g., flags used in the doc) or expose a CLI toggle so we can decide whether to show `END_RIDE_CONFIRMATION`, wait for a button, or simply send `end_ride_status()` immediately, depending on what the firmware advertises. That would bring the CLI end sequence closer to the nuanced behavior described in the ride-flow analysis.
   - Confidence: Medium

## Notes
- The CLI already sets the app status, screen, and ride/moving packets in one place, so the missing pieces above are the coordination/gating steps the Android orchestrator performs per the ride-flow doc.
