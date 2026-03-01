# Gap Investigation: Calibration and Time Sync

Summary: Calibration and time-sync opcodes are present in the command enum and GATT tables, but there are no encoder helpers or CLI/tooling paths that actually send them.

Findings
- The BLE `Command` enum lists `FORCE_CALIBRATION`, `GET_CALIBRATION_OFFSET`, `SET_CALIBRATION_OFFSET`, and `GET_GYRO_CALIBRATION_STATUS`, but no payload builders exist for these in the protocol module. See `src/ble/protocol.py:20-44`.
- CLI command modules expose firmware, battery, backlight, LED, settings, and destination flows, but no calibration or time-sync actions. See `src/commands/device.py` and `src/commands/misc.py`.
- The GATT profile table lists the calibration/time-sync command IDs, yet the APK analysis notes no sender in the app and no dedicated time-sync path. See `apk-analysis/gatt-profile.md:91` and `apk-analysis/ride-ble-analysis/handshake-and-lifecycle.md:32`.

Implications
- Even if the device firmware supports these opcodes, there is no observable caller in either the Android app or the Python tooling, so these flows are effectively undocumented and untested.

Next Steps
- Decide whether to implement tooling for calibration/time sync (and verify expected payload formats) or document these commands as unused/legacy.
- If the device requires clock sync, identify the intended opcode or a settings-based workaround and add a dedicated command path.
