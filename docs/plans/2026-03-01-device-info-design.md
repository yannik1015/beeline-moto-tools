# Device Info Feature Design

## Goal

Fetch device information on connect, persist it per-device, and expose it via an `[i]` key in the devices panel that opens a modal.

## Data Model

New `DeviceInfo` dataclass in `src/devices.py`:

```python
@dataclass
class DeviceInfo:
    # Custom protocol commands
    firmware_version: str | None = None      # "1.2.345"
    hardware_version: str | None = None      # "product=123 rev=4 variant=5"
    device_id: str | None = None             # "AABBCCDD"
    mac_address: str | None = None           # "AA:BB:CC:DD:EE:FF"
    # Standard GATT Device Information Service (0x180A)
    model_number: str | None = None
    serial_number: str | None = None
    firmware_revision: str | None = None
    hardware_revision: str | None = None
    manufacturer_name: str | None = None
    # Metadata
    last_updated: str | None = None          # ISO timestamp with time
```

Added as `device_info: DeviceInfo | None = None` on `DeviceEntry`. Serialized/deserialized with the existing JSON persistence in `DeviceManager._save()` and `_load()`.

## Info Fetching

New `fetch_device_info()` method on `BeelineConnection`:

1. Sends 4 custom commands (firmware, hardware, device_id, mac) via `send_and_wait()`, parses their RX responses into structured string fields.
2. Reads 5 standard GATT characteristics from Device Information Service (0x180A): model number (0x2A24), serial number (0x2A25), firmware revision (0x2A26), hardware revision (0x2A27), manufacturer name (0x2A29). Each is a UTF-8 string read via `BleakClient.read_gatt_char()`.
3. Returns a `DeviceInfo` instance. Fields that fail to read are left as `None`.

Requires new parsing functions that extract structured values from raw RX bytes (currently `decode_rx` only returns display strings).

## When to Fetch

After successful connection in:
- `on_devices_panel_connect_requested` — after `conn.connect()` succeeds
- `auto_reconnect` — after successful reconnection

The result is stored on the corresponding `DeviceEntry.device_info` and persisted via `DeviceManager._save()`.

## Storage

`DeviceInfo` fields are serialized as a nested dict under `"device_info"` in `devices.json`:

```json
{
  "devices": [
    {
      "address": "AA:BB:CC:DD:EE:FF",
      "name": "Moto II D459",
      "state": "known",
      "is_default": true,
      "is_beeline": true,
      "device_info": {
        "firmware_version": "1.2.345",
        "hardware_version": "product=123 rev=4 variant=5",
        "device_id": "AABBCCDD",
        "mac_address": "AA:BB:CC:DD:EE:FF",
        "model_number": "Moto II",
        "serial_number": "12345678",
        "firmware_revision": "1.2",
        "hardware_revision": "4",
        "manufacturer_name": "Beeline",
        "last_updated": "2026-03-01T14:30:00"
      }
    }
  ]
}
```

## Modal

Textual `ModalScreen` subclass (`DeviceInfoModal`) in a new `src/tui/device_info_modal.py`:

```
┌─ Device Info ─────────────────┐
│                               │
│  Moto II D459                 │
│  AA:BB:CC:DD:EE:FF            │
│                               │
│  Firmware       1.2.345       │
│  Hardware       p=123 r=4 v=5 │
│  Device ID      AABBCCDD      │
│  MAC Address    AA:BB:CC:DD   │
│                               │
│  Model          Moto II       │
│  Serial         12345678      │
│  FW Revision    1.2           │
│  HW Revision    4             │
│  Manufacturer   Beeline       │
│                               │
│  ⚠ Device disconnected —     │
│    data may be stale          │
│                               │
│  Last updated: 14:30 01 Mar   │
│         [Escape] close        │
└───────────────────────────────┘
```

- Escape dismisses the modal
- Fields that couldn't be read show "—"
- Staleness warning only shown when device is not currently connected
- If a device has no `device_info` at all (never connected), show a message like "No device info available — connect first"

## Panel Integration

- Add `Binding("i", "device_info", "Info", show=False)` to `DevicesPanel.BINDINGS`
- Add `InfoRequested(address: str)` message class
- Update `PANEL_HINTS` to include `[i] info`
- App handles `on_devices_panel_info_requested` by pushing the `DeviceInfoModal`
- The `[i]` key works for any device that has cached info (known or connected); for devices with no info, show the "connect first" message in the modal

## Not In Scope

- Battery level (ephemeral, changes constantly)
- Charge status (same reason)
- Auto-refresh of info while connected
- Editing or clearing cached info
