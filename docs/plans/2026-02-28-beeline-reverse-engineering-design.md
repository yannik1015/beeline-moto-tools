# Beeline Moto II Reverse Engineering — Design

## Context

The Beeline Moto II is a BLE motorcycle navigation device with a 412x412 color IPS display. It has no onboard GPS — the phone computes everything and sends processed navigation state over BLE. The protocol is proprietary and undocumented. The original app is malfunctioning, so we're building a replacement.

**Device specs:**
- Nordic nRF5 SoC (BLE only)
- Known public service: Current Time Service (UUID `00001805-...`)
- Navigation protocol: proprietary custom 128-bit UUIDs, unknown encoding
- Display modes: route map with polyline, compass/bearing, speed, journey stats

## Scope

Reverse engineer the BLE protocol and build a tool to communicate with the device. GPS/navigation data source is explicitly out of scope — that comes after we can talk to the device.

## Phase 1: Protocol Discovery

### Track A — APK Decompilation

1. Download the Beeline Android APK from APKMirror/APKPure
2. Decompile with `jadx` (Homebrew: `brew install jadx`)
3. Search for:
   - Custom 128-bit UUID string constants
   - `BluetoothGattCharacteristic` write/read/notify calls
   - Serialization: Protobuf schemas, CBOR encoding, or raw byte array construction
   - Command/message type enums
4. Document:
   - All BLE service and characteristic UUIDs
   - Packet format for each message type
   - Any handshake or authentication sequence
   - Notification/indication data formats (device → phone)

### Track B — nRF Connect GATT Discovery

1. Install nRF Connect on iPhone
2. Put Beeline in pairing mode, scan and connect
3. Browse all services and characteristics
4. Record: UUIDs, properties (R/W/N), descriptors
5. Cross-reference with APK findings

### Track C — HCI Traffic Capture (if Galaxy S7 available)

1. Enable Bluetooth HCI snoop log in Android developer settings
2. Pair Beeline, start a navigation session
3. Extract `btsnoop_hci.log`, analyze in Wireshark
4. Correlate known actions (start nav, turn, arrive) with BLE write payloads

## Phase 2: BLE Connection Tool

**Stack:** Python 3.11+ with `bleak` (async BLE library), running on macOS.

### Components

- **scanner.py** — Discover Beeline by advertisement name/data
- **connection.py** — BLE connection lifecycle, service discovery, characteristic subscriptions
- **protocol.py** — Encode/decode messages based on Phase 1 findings
- **cli.py** — Interactive REPL for sending commands, inspecting responses

### Project Layout

```
beeline-scratch/
├── docs/plans/
├── apk-analysis/
├── src/
│   ├── scanner.py
│   ├── connection.py
│   ├── protocol.py
│   └── cli.py
└── requirements.txt
```

### Design Principles

- No frameworks, no over-abstraction
- Protocol layer is pure data transformation (testable without a device)
- CLI is for interactive exploration, not production use

## Research Sources

- [RideBeeline GitHub](https://github.com/RideBeeline) — firmware build tooling, CTS implementation
- [android-bluetooth-current-time-service](https://github.com/RideBeeline/android-bluetooth-current-time-service)
- [beeline-firmware-build](https://github.com/RideBeeline/beeline-firmware-build) — confirms Nordic nRF5 platform
- [Kurviger forum](https://forum.kurviger.com/t/connect-to-beeline-moto/4473) — confirms protocol is closed
- [Beeline Technical Specs](https://support.beeline.co/en/articles/9389532-technical-specifications)

## Future Work (Out of Scope)

- GPS data source integration (OSRM routing, live GPS relay, GPX playback)
- iOS app for on-bike use
- Full route mode with polyline rendering
