# Devices Panel Design

## Overview

A toggleable left-side panel for managing BLE devices. Moves scanning, connecting, disconnecting, and forgetting out of the REPL into a focused, keyboard-driven device list.

## Device State Model

Two orthogonal concerns:

**Device list** — discovery and memory:
- `SCANNED`: found in a scan, not yet connected to. Dimmed in the list.
- `KNOWN`: previously connected, remembered. Normal text.

**Connection** — singleton runtime state:
- `self.conn: BeelineConnection | None` on the app, unchanged.
- The panel renders the connected device in green by comparing `device.address == conn.address`.

```python
class DeviceState(enum.Enum):
    SCANNED = "scanned"
    KNOWN = "known"

@dataclass
class DeviceEntry:
    address: str          # BLE MAC/UUID
    name: str             # e.g. "Moto II D459"
    state: DeviceState
    is_default: bool      # Auto-reconnect target
    is_beeline: bool      # False = other BLE device (shown in red with ~ prefix)
```

`DeviceManager` owns the list, handles state transitions, persists to `~/.beeline/devices.json`.

**Persistence:** Only `KNOWN` devices and the `is_default` flag persist. `SCANNED` is ephemeral.

**State transitions:**
- Scan → adds as `SCANNED` (or updates existing)
- Connect → promotes to `KNOWN`
- Disconnect → stays `KNOWN` (connection state is separate)
- Forget → removed from list (or reverts to `SCANNED` if in a recent scan)
- Set default → toggles `is_default` (mutual exclusion: only one default at a time)

## Panel Layout

Left side of the layout, fixed ~30 char width, bordered, titled "Devices".

```
┌──────────────┬──────────────────────────────────┬────────────────┐
│ Devices      │                                  │ Help (toggle)  │
│              │  RichLog (#log)                  │                │
│ ⠋ Scanning   │                                  │                │
│              │                                  │                │
│ [*] Moto II  │                                  │                │
│   AA:BB:CC   │                                  │                │
│              │                                  │                │
│ ~ Other Dev  │                                  │                │
│   DD:EE:FF   │                                  │                │
│              │                                  │                │
│ [s] scan     │                                  │                │
│ [S] scan all │                                  │                │
│ [c] connect  │                                  │                │
│ [f] forget   │                                  │                │
│ [d] default  │                                  │                │
├──────────────┼──────────────────────────────────┤                │
│ beeline>  _  │                                  │                │
└──────────────┴──────────────────────────────────┴────────────────┘
```

**Widget tree:**
- `DevicesPanel` (Vertical container, border, title)
  - `Static` — scanning indicator with spinner (hidden when idle)
  - `ListView` — device entries
  - `Static` — usage hints

**Each ListItem:**
- Line 1: `[*] Moto II D459` (name; `[*]` if default, `~` if non-Beeline)
- Line 2: `  AA:BB:CC:DD:EE:FF` (UUID, dimmed)

**CSS classes on ListItem:**
- `.device-scanned` — dim
- `.device-known` — normal
- `.device-connected` — green (derived from connection state, not device state)
- `.device-non-beeline` — red

## Focus & Keyboard

**Focus model:**
- `/` opens panel → focuses ListView
- `/` or `Escape` closes panel → focuses CommandInput

**Panel keys (when focused):**
- `up`/`down` — move selection (built-in ListView)
- `c` — connect or disconnect selected device (no-op if no selection or non-Beeline)
- `f` — forget selected device (no-op if no selection)
- `d` — toggle default on selected device (no-op if no selection or non-Beeline)
- `s` — scan for Beeline devices
- `S` — scan all BLE devices

`/` is a priority app-level binding (like `?` for help).

## Scan Integration

Scanning triggered from panel keys, not REPL. Progress messages still log to RichLog. Spinner shows in panel during scan. Results feed into `DeviceManager`.

## Auto-reconnect & Default Device

On startup, reads `devices.json` for the `is_default: True` device, scans, connects if found. Replaces the old `config.json` approach entirely.

`config.py` is deleted. No migration — `devices.json` populates naturally on first use.

## File Changes

**New:**
- `src/devices.py` — `DeviceState`, `DeviceEntry`, `DeviceManager`
- `src/devices_panel.py` — `DevicesPanel` widget

**Modified:**
- `src/cli.py` — add panel to layout, `/` binding, remove `scan`/`connect`/`disconnect`/`forget` from dispatch and help, move `battery` to Device Info, add `[/] toggle devices` keyhint
- `src/completions.py` — remove deleted commands
- `src/connection.py` — expose connected device address property

**Deleted:**
- `src/config.py` — replaced by `DeviceManager`

**Tests:**
- Remove/update `test_config.py` → `test_devices.py`
- Update tests referencing removed commands
