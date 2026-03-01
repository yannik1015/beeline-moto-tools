## Index

- [Transport and Encoding](transport-and-encoding.md)
- [Device Capabilities and Flags](device-capabilities-and-flags.md)
- [Handshake and Lifecycle](handshake-and-lifecycle.md)
- [Settings and Units](settings-and-units.md)
- [Ride Flow](ride-flow.md)
- [Notifications and Alerts](notifications-and-alerts.md)
- [Binary Encodings](binary-encodings.md)
- [RX Protocol Mapping](rx-protocol-mapping.md)
- [Open Questions](open-questions.md)
- [Gap Investigation: Ride-Start Gate](gap-ride-start-gate.md)
- [Gap Investigation: Calibration and Time Sync](gap-calibration-time-sync.md)
- [Gap Investigation: Notification Dismissals](gap-notification-dismissals.md)
- [Gap Investigation: MAC Notification Handling](gap-mac-notification.md)

# Gaps To Investigate
- Ride-start gate only flips in onboarding, leaving the normal ride-start trigger unresolved. See `gap-ride-start-gate.md`.
- Calibration/time-sync opcodes exist but appear unused and unsupported by tooling. See `gap-calibration-time-sync.md`.
- Location/moving/climb notification screens lack dismissal handling notes. See `gap-notification-dismissals.md`.
- MAC address notification is parsed but not consumed by the app. See `gap-mac-notification.md`.

# Scope And Primary Files
- Device interface: `apk-analysis/decompiled/sources/co/beeline/device/a0.java`
- BLE transport: `apk-analysis/decompiled/sources/i8/f.java`
- GATT UUIDs: `apk-analysis/decompiled/sources/co/beeline/device/w.java`, `apk-analysis/decompiled/sources/co/beeline/device/c.java`
- Command opcodes: `apk-analysis/decompiled/sources/co/beeline/device/u.java`
- Ride orchestrator and handlers: `apk-analysis/decompiled/sources/e9/e.java`, `apk-analysis/decompiled/sources/e9/b.java`, `apk-analysis/decompiled/sources/e9/c.java`, `apk-analysis/decompiled/sources/e9/h.java`, `apk-analysis/decompiled/sources/e9/a.java`, `apk-analysis/decompiled/sources/e9/d.java`, `apk-analysis/decompiled/sources/e9/k.java`
- Screen control: `apk-analysis/decompiled/sources/ba/b.java`, `apk-analysis/decompiled/sources/u9/a.java`, `apk-analysis/decompiled/sources/u9/b.java`
- Command encoders: `apk-analysis/decompiled/sources/s9/x.java`, `apk-analysis/decompiled/sources/s9/d.java`, `apk-analysis/decompiled/sources/s9/e.java`, `apk-analysis/decompiled/sources/s9/f.java`, `apk-analysis/decompiled/sources/s9/p.java`
