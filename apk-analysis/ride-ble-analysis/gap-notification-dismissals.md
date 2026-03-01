# Gap Investigation: Notification Dismissals

Summary: The app appears to handle notification dismissals only for onboarding/road-rating flows, leaving location/moving/climb notification screens without a documented dismissal path.

Findings
- The RX notification change event (`NOTIFICATION_SCREEN_CHANGE`) carries a `screen` enum plus a `reason` (including `DISPLAYED` and non-display reasons), and it is routed into the event stream. See `apk-analysis/ride-ble-analysis/notifications-and-alerts.md:39-48`.
- Onboarding/road-rating flows consume this stream and treat any non-`DISPLAYED` reason as a dismissal to clear “seen” flags. See `apk-analysis/ride-ble-analysis/notifications-and-alerts.md:39-48`.
- Location permission warnings, moving-state transitions (`RESUME_RIDE` / `STOP_RIDE`), and climb-complete screens are only documented as outgoing `SET_NOTIFICATION_SCREEN` without a paired dismissal/ack. See `apk-analysis/ride-ble-analysis/notifications-and-alerts.md:50-53`.

Implications
- For non-onboarding screens, the app may not observe or act on dismissal events, so it is unclear how those states reset or prevent repeated prompts.

Next Steps
- Trace `NOTIFICATION_SCREEN_CHANGE` consumers to see whether these screens are mapped to a dismissal handler elsewhere in the codebase.
- If not, document them as device-driven or add explicit handling to clear those states when a non-`DISPLAYED` reason arrives.
