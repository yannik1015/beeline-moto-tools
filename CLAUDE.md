## Project Overview

CLI tool for communicating with a Beeline Moto II navigation device over BLE. The protocol was reverse-engineered from the Android app.

## Running

```bash
python beeline.py    # Launch TUI (requires BLE-capable machine)
pytest               # Run tests
```

Dependencies: `bleak` (BLE), `textual` (TUI). See `requirements.txt`. Use the `.venv` virtualenv.

## Source Layout

- `beeline.py` — Entry point, calls `src.tui.app.run()`
- `src/ble/` — BLE layer
  - `protocol.py` — Packet encoder/decoder, GATT UUIDs, command enum, wire format (big-endian)
  - `connection.py` — `BeelineConnection` class: connect, send commands, handle notifications
  - `scanner.py` — BLE device discovery via bleak
- `src/tui/` — Textual TUI
  - `app.py` — Main `BeelineApp`, key bindings, command dispatch
  - `devices_panel.py` — Sidebar listing scanned/known devices
  - `device_info_modal.py` — Device info popup
  - `completions.py`, `suggester.py`, `history.py` — Input completion and command history
- `src/commands/` — Command registry and handlers, organised by category
  - `__init__.py` — `Command`/`CommandContext` dataclasses, `REGISTRY`, `COMMAND_MAP`
  - `device.py`, `navigation.py`, `ride.py`, `misc.py`, `system.py` — Category modules
- `src/devices.py` — `DeviceInfo` dataclass, `DeviceManager` (persists known devices to JSON)
- `tests/` — Mirrors `src/` structure: `test_protocol.py`, `test_connection.py`, `test_devices.py`, etc.

## Reverse Engineering

- `apk-analysis/` — Workspace for the Beeline Android APK
  - `ride-ble-analysis/` — **Primary protocol reference.** Comprehensive analysis of the BLE protocol extracted from the decompiled APK. Start here when implementing new protocol features.
    - `index.md` — Table of contents and key decompiled source file mappings
    - `transport-and-encoding.md` — BLE transport layer, packet framing, byte encoding
    - `handshake-and-lifecycle.md` — Connection handshake, device lifecycle states
    - `device-capabilities-and-flags.md` — Feature flags, device capability negotiation
    - `settings-and-units.md` — Device settings, unit configuration
    - `ride-flow.md` — Ride start/stop/pause, navigation update flow
    - `notifications-and-alerts.md` — Alert types, notification handling
    - `binary-encodings.md` — Wire format details for specific message types
    - `rx-protocol-mapping.md` — Device→phone response opcodes and parsing
    - `open-questions.md` — Unresolved protocol questions
  - `gatt-profile.md` — GATT services, characteristics, and wire protocol overview
  - `ride-flow-analysis.md` — Earlier single-file ride flow analysis (superseded by `ride-ble-analysis/`)
  - `spinner-investigation.md` — Investigation notes on navigation spinner behaviour
  - `apk/` — Raw APK file (gitignored)
  - `decompiled/` — jadx output: `sources/` (Java) and `resources/` (XML, assets). Classes are obfuscated (single-letter package/class names).
  - `README.md` — How to set up jadx and decompile the APK

## Plans

- `docs/plans/` — Design docs and implementation plans (named `YYYY-MM-DD-<topic>.md`)

## Git Workflow

Do not use Graphite. Commit directly to `main` using standard git commands.
