# Gap Investigation: MAC Notification Handling

Summary: The MAC address notification is parsed but not consumed by the Android app, and in tooling it is only logged, leaving its intent (pairing validation, telemetry, or UI) unclear.

Findings
- The MAC notification is parsed into a `MacAddressNotification`, but the RX handler does not branch on it and the mapping notes it as “parsed but not consumed.” See `apk-analysis/ride-ble-analysis/rx-protocol-mapping.md:121-124`, `apk-analysis/decompiled/sources/co/beeline/device/l.java:114-138`, and `apk-analysis/decompiled/sources/i8/f.java:1437-1496`.
- The Python connection logs all RX notifications; `decode_rx` can render a `MAC_ADDRESS` packet, but no additional state update or consumer exists beyond logging. See `src/ble/connection.py:76-83` and `src/ble/protocol.py:885-889`.
- Android UI flows that show the device MAC pull from persisted settings, not the RX notification stream. See `apk-analysis/decompiled/sources/co/beeline/ui/settings/device/DeviceSettingsViewModel.java:102-118` and `apk-analysis/decompiled/sources/co/beeline/ui/settings/SettingsViewModel.java:1463-1470`.

Implications
- If the MAC notification is intended for validation or security checks, the app currently drops it. If it is legacy/debug-only, it should be explicitly documented as such.

Next Steps
- Decide whether to surface the MAC notification through the app’s event stream and persist it.
- If needed, wire it into pairing validation, telemetry, or UI flows.
