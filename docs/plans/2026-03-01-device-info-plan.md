# Device Info Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fetch device info (firmware, hardware, device ID, MAC, standard GATT) on connect, persist per-device, and display via `[i]` modal in the devices panel.

**Architecture:** `DeviceInfo` dataclass on `DeviceEntry` holds all info fields. `BeelineConnection.fetch_device_info()` queries both custom protocol commands and standard GATT characteristics. Devices panel gains `[i]` binding that pushes a Textual `ModalScreen`.

**Tech Stack:** Python, Textual (TUI framework), bleak (BLE), dataclasses, pytest

---

### Task 1: DeviceInfo dataclass and serialization

**Files:**
- Modify: `src/devices.py`
- Test: `tests/test_devices.py`

**Step 1: Write failing tests for DeviceInfo**

Add to `tests/test_devices.py`:

```python
from src.devices import DeviceState, DeviceEntry, DeviceManager, DeviceInfo


class TestDeviceInfo:
    def test_create_default_nones(self):
        info = DeviceInfo()
        assert info.firmware_version is None
        assert info.mac_address is None
        assert info.last_updated is None

    def test_create_with_values(self):
        info = DeviceInfo(firmware_version="1.2.345", device_id="AABBCCDD")
        assert info.firmware_version == "1.2.345"
        assert info.device_id == "AABBCCDD"
        assert info.hardware_version is None

    def test_to_dict(self):
        info = DeviceInfo(firmware_version="1.0.3", mac_address="AA:BB:CC:DD:EE:FF")
        d = info.to_dict()
        assert d["firmware_version"] == "1.0.3"
        assert d["mac_address"] == "AA:BB:CC:DD:EE:FF"
        assert d["hardware_version"] is None

    def test_from_dict(self):
        d = {"firmware_version": "1.0.3", "device_id": "AABB"}
        info = DeviceInfo.from_dict(d)
        assert info.firmware_version == "1.0.3"
        assert info.device_id == "AABB"
        assert info.mac_address is None

    def test_from_dict_ignores_unknown_keys(self):
        d = {"firmware_version": "1.0.3", "unknown_field": "value"}
        info = DeviceInfo.from_dict(d)
        assert info.firmware_version == "1.0.3"

    def test_from_dict_empty(self):
        info = DeviceInfo.from_dict({})
        assert info.firmware_version is None
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_devices.py::TestDeviceInfo -v`
Expected: FAIL — `DeviceInfo` not defined

**Step 3: Implement DeviceInfo dataclass**

Add to `src/devices.py` after the `DeviceState` enum and before `DeviceEntry`:

```python
from dataclasses import dataclass, fields

@dataclass
class DeviceInfo:
    firmware_version: str | None = None
    hardware_version: str | None = None
    device_id: str | None = None
    mac_address: str | None = None
    model_number: str | None = None
    serial_number: str | None = None
    firmware_revision: str | None = None
    hardware_revision: str | None = None
    manufacturer_name: str | None = None
    last_updated: str | None = None

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, d: dict) -> "DeviceInfo":
        valid = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in valid})
```

**Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_devices.py::TestDeviceInfo -v`
Expected: all PASS

**Step 5: Commit**

```bash
git add src/devices.py tests/test_devices.py
git commit -m "Add DeviceInfo dataclass with serialization"
```

---

### Task 2: Add device_info to DeviceEntry and persistence

**Files:**
- Modify: `src/devices.py`
- Modify: `tests/test_devices.py`

**Step 1: Write failing tests for persistence with device_info**

Add to `tests/test_devices.py`:

```python
class TestDeviceInfoPersistence:
    def test_device_entry_has_device_info(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Dev", is_beeline=True)
        assert mgr.devices[0].device_info is None

    def test_save_and_load_device_info(self, tmp_path):
        path = tmp_path / "devices.json"
        mgr = DeviceManager(path=path)
        mgr.add_from_scan("AA:BB:CC", "Dev", is_beeline=True)
        mgr.mark_known("AA:BB:CC")
        mgr.devices[0].device_info = DeviceInfo(
            firmware_version="1.0.3",
            device_id="AABB",
        )
        mgr._save()

        mgr2 = DeviceManager(path=path)
        assert mgr2.devices[0].device_info is not None
        assert mgr2.devices[0].device_info.firmware_version == "1.0.3"
        assert mgr2.devices[0].device_info.device_id == "AABB"

    def test_load_without_device_info_key(self, tmp_path):
        """Old JSON format without device_info still loads."""
        path = tmp_path / "devices.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "devices": [{
                "address": "AA:BB:CC",
                "name": "Dev",
                "state": "known",
                "is_default": False,
                "is_beeline": True,
            }]
        }))
        mgr = DeviceManager(path=path)
        assert mgr.devices[0].device_info is None

    def test_update_device_info(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Dev", is_beeline=True)
        mgr.mark_known("AA:BB:CC")
        entry = mgr._find("AA:BB:CC")
        entry.device_info = DeviceInfo(firmware_version="1.0.0")
        mgr._save()
        entry.device_info = DeviceInfo(firmware_version="2.0.0")
        mgr._save()

        mgr2 = DeviceManager(path=tmp_path / "devices.json")
        assert mgr2.devices[0].device_info.firmware_version == "2.0.0"
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_devices.py::TestDeviceInfoPersistence -v`
Expected: FAIL — `DeviceEntry` doesn't accept `device_info`

**Step 3: Add device_info field and update persistence**

In `src/devices.py`, modify `DeviceEntry` to add the field:

```python
@dataclass
class DeviceEntry:
    address: str
    name: str
    state: DeviceState
    is_default: bool
    is_beeline: bool
    device_info: DeviceInfo | None = None
```

Update `DeviceManager._load()` to parse `device_info`:

```python
def _load(self) -> None:
    try:
        data = json.loads(self.path.read_text())
        for d in data.get("devices", []):
            info_data = d.get("device_info")
            device_info = DeviceInfo.from_dict(info_data) if info_data else None
            self.devices.append(DeviceEntry(
                address=d["address"],
                name=d["name"],
                state=DeviceState(d["state"]),
                is_default=d.get("is_default", False),
                is_beeline=d.get("is_beeline", True),
                device_info=device_info,
            ))
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        self.devices = []
```

Update `DeviceManager._save()` to include `device_info`:

```python
def _save(self) -> None:
    self.path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "devices": [
            {
                "address": d.address,
                "name": d.name,
                "state": d.state.value,
                "is_default": d.is_default,
                "is_beeline": d.is_beeline,
                **({"device_info": d.device_info.to_dict()} if d.device_info else {}),
            }
            for d in self.devices
            if d.state == DeviceState.KNOWN
        ]
    }
    self.path.write_text(json.dumps(data, indent=2) + "\n")
```

**Step 4: Run all device tests to verify they pass**

Run: `python -m pytest tests/test_devices.py -v`
Expected: all PASS (existing tests should still pass since `device_info` defaults to `None`)

**Step 5: Commit**

```bash
git add src/devices.py tests/test_devices.py
git commit -m "Add device_info field to DeviceEntry with persistence"
```

---

### Task 3: RX response parsers for structured data

**Files:**
- Modify: `src/ble/protocol.py`
- Modify: `tests/test_protocol.py`

Currently `decode_rx` returns display strings. We need parser functions that return structured data for `DeviceInfo` fields.

**Step 1: Write failing tests for parse functions**

Add to `tests/test_protocol.py`:

```python
class TestParseRxResponses:
    def test_parse_firmware_version(self):
        data = bytes([0x01, 0x01, 0x00, 0x00, 0x03])
        result = proto.parse_firmware_version(data)
        assert result == "1.0.3"

    def test_parse_firmware_version_large_build(self):
        data = bytes([0x01, 0x03, 0x04, 0x01, 0x00])
        result = proto.parse_firmware_version(data)
        assert result == "3.4.256"

    def test_parse_firmware_version_short_data(self):
        assert proto.parse_firmware_version(bytes([0x01, 0x02])) is None

    def test_parse_hardware_version(self):
        data = bytes([0x02, 0x00, 0x7B, 0x04, 0x05])
        result = proto.parse_hardware_version(data)
        assert result == "product=123 rev=4 variant=5"

    def test_parse_hardware_version_no_variant(self):
        data = bytes([0x02, 0x00, 0x7B, 0x04])
        result = proto.parse_hardware_version(data)
        assert result == "product=123 rev=4 variant=0"

    def test_parse_hardware_version_short_data(self):
        assert proto.parse_hardware_version(bytes([0x02, 0x00])) is None

    def test_parse_device_id(self):
        data = bytes([0x03, 0xAA, 0xBB, 0xCC, 0xDD])
        result = proto.parse_device_id(data)
        assert result == "AABBCCDD"

    def test_parse_device_id_short_data(self):
        assert proto.parse_device_id(bytes([0x03, 0xAA])) is None

    def test_parse_mac_address(self):
        data = bytes([0x0A, 0x00, 0x1A, 0x2B, 0x3C, 0x4D, 0x5E])
        result = proto.parse_mac_address(data)
        # First byte gets top 2 bits set: 0x00 | 0xC0 = 0xC0
        assert result == "C0:1A:2B:3C:4D:5E"

    def test_parse_mac_address_short_data(self):
        assert proto.parse_mac_address(bytes([0x0A, 0x00])) is None
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_protocol.py::TestParseRxResponses -v`
Expected: FAIL — functions not defined

**Step 3: Implement parse functions**

Add to `src/ble/protocol.py` after the `decode_rx` function:

```python
def parse_firmware_version(data: bytes) -> str | None:
    if len(data) < 5:
        return None
    major, minor = data[1], data[2]
    build = struct.unpack(">H", data[3:5])[0]
    return f"{major}.{minor}.{build}"


def parse_hardware_version(data: bytes) -> str | None:
    if len(data) < 4:
        return None
    product_id = struct.unpack(">h", data[1:3])[0]
    revision = data[3]
    variant = data[4] if len(data) >= 5 else 0
    return f"product={product_id} rev={revision} variant={variant}"


def parse_device_id(data: bytes) -> str | None:
    if len(data) < 5:
        return None
    return data[1:5].hex().upper()


def parse_mac_address(data: bytes) -> str | None:
    if len(data) < 7:
        return None
    mac_bytes = bytearray(data[1:7])
    mac_bytes[0] = mac_bytes[0] | 0xC0
    return ":".join(f"{b:02X}" for b in mac_bytes)
```

**Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_protocol.py::TestParseRxResponses -v`
Expected: all PASS

**Step 5: Commit**

```bash
git add src/ble/protocol.py tests/test_protocol.py
git commit -m "Add structured RX response parsers for device info"
```

---

### Task 4: fetch_device_info on BeelineConnection

**Files:**
- Modify: `src/ble/connection.py`
- Modify: `tests/test_connection.py`

**Step 1: Write failing tests**

Add to `tests/test_connection.py`:

```python
from unittest.mock import AsyncMock, patch, MagicMock
from src.devices import DeviceInfo


class TestFetchDeviceInfo:
    @pytest.mark.asyncio
    async def test_parses_custom_command_responses(self):
        """fetch_device_info sends commands and parses RX responses."""
        conn = BeelineConnection("fake-address")
        conn._client = MagicMock()
        conn._client.is_connected = True

        # Mock send_and_wait to return known RX bytes
        responses = {
            b"\x01": bytes([0x01, 0x01, 0x00, 0x00, 0x03]),  # firmware 1.0.3
            b"\x02": bytes([0x02, 0x00, 0x7B, 0x04, 0x05]),  # hw product=123 rev=4 variant=5
            b"\x03": bytes([0x03, 0xAA, 0xBB, 0xCC, 0xDD]),  # device id
            b"\x18": bytes([0x0A, 0x00, 0x1A, 0x2B, 0x3C, 0x4D, 0x5E]),  # mac
        }
        async def mock_send_and_wait(data, timeout=2.0):
            return responses.get(data)
        conn.send_and_wait = mock_send_and_wait

        # Mock GATT characteristic reads for Device Info Service
        gatt_reads = {
            "00002A24-0000-1000-8000-00805F9B34FB": b"Moto II",
            "00002A25-0000-1000-8000-00805F9B34FB": b"12345678",
            "00002A26-0000-1000-8000-00805F9B34FB": b"1.0",
            "00002A27-0000-1000-8000-00805F9B34FB": b"4",
            "00002A29-0000-1000-8000-00805F9B34FB": b"Beeline",
        }
        async def mock_read_gatt_char(uuid):
            return gatt_reads.get(uuid, b"")
        conn._client.read_gatt_char = mock_read_gatt_char

        info = await conn.fetch_device_info()

        assert isinstance(info, DeviceInfo)
        assert info.firmware_version == "1.0.3"
        assert info.hardware_version == "product=123 rev=4 variant=5"
        assert info.device_id == "AABBCCDD"
        assert info.mac_address == "C0:1A:2B:3C:4D:5E"
        assert info.model_number == "Moto II"
        assert info.serial_number == "12345678"
        assert info.firmware_revision == "1.0"
        assert info.hardware_revision == "4"
        assert info.manufacturer_name == "Beeline"
        assert info.last_updated is not None

    @pytest.mark.asyncio
    async def test_handles_failed_reads_gracefully(self):
        """Fields that fail to read are None."""
        conn = BeelineConnection("fake-address")
        conn._client = MagicMock()
        conn._client.is_connected = True

        async def mock_send_and_wait(data, timeout=2.0):
            return None  # all commands time out
        conn.send_and_wait = mock_send_and_wait

        async def mock_read_gatt_char(uuid):
            raise Exception("not found")
        conn._client.read_gatt_char = mock_read_gatt_char

        info = await conn.fetch_device_info()

        assert isinstance(info, DeviceInfo)
        assert info.firmware_version is None
        assert info.model_number is None
        assert info.last_updated is not None

    @pytest.mark.asyncio
    async def test_not_connected_returns_none(self):
        """Returns None if not connected."""
        conn = BeelineConnection("fake-address")
        result = await conn.fetch_device_info()
        assert result is None
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_connection.py::TestFetchDeviceInfo -v`
Expected: FAIL — `fetch_device_info` not defined

**Step 3: Implement fetch_device_info**

Add imports to top of `src/ble/connection.py`:

```python
from datetime import datetime
from ..devices import DeviceInfo
from .protocol import (
    TX_UUID, RX_UUID, BATTERY_UUID, SERVICE_UUID,
    format_command, decode_rx, get_firmware_version,
    get_hardware_version, get_device_id, get_mac_address,
    parse_firmware_version, parse_hardware_version, parse_device_id, parse_mac_address,
)
```

(Replace the existing import line from `.protocol`.)

Add standard GATT UUIDs and the method. Add the UUIDs as module-level constants:

```python
# Standard GATT Device Information Service characteristic UUIDs
MODEL_NUMBER_UUID = "00002A24-0000-1000-8000-00805F9B34FB"
SERIAL_NUMBER_UUID = "00002A25-0000-1000-8000-00805F9B34FB"
FIRMWARE_REVISION_UUID = "00002A26-0000-1000-8000-00805F9B34FB"
HARDWARE_REVISION_UUID = "00002A27-0000-1000-8000-00805F9B34FB"
MANUFACTURER_NAME_UUID = "00002A29-0000-1000-8000-00805F9B34FB"
```

Add the `fetch_device_info` method to `BeelineConnection` (before `__aenter__`):

```python
async def fetch_device_info(self) -> DeviceInfo | None:
    """Query device info from custom commands and standard GATT characteristics."""
    if not self.is_connected:
        return None

    info = DeviceInfo(last_updated=datetime.now().isoformat(timespec="seconds"))

    # Custom protocol commands
    fw_data = await self.send_and_wait(get_firmware_version())
    if fw_data:
        info.firmware_version = parse_firmware_version(fw_data)

    hw_data = await self.send_and_wait(get_hardware_version())
    if hw_data:
        info.hardware_version = parse_hardware_version(hw_data)

    id_data = await self.send_and_wait(get_device_id())
    if id_data:
        info.device_id = parse_device_id(id_data)

    mac_data = await self.send_and_wait(get_mac_address())
    if mac_data:
        info.mac_address = parse_mac_address(mac_data)

    # Standard GATT Device Information Service
    gatt_fields = [
        (MODEL_NUMBER_UUID, "model_number"),
        (SERIAL_NUMBER_UUID, "serial_number"),
        (FIRMWARE_REVISION_UUID, "firmware_revision"),
        (HARDWARE_REVISION_UUID, "hardware_revision"),
        (MANUFACTURER_NAME_UUID, "manufacturer_name"),
    ]
    for uuid, field_name in gatt_fields:
        try:
            data = await self._client.read_gatt_char(uuid)
            if data:
                setattr(info, field_name, data.decode("utf-8").strip())
        except Exception:
            pass

    return info
```

**Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_connection.py -v`
Expected: all PASS

**Step 5: Commit**

```bash
git add src/ble/connection.py tests/test_connection.py
git commit -m "Add fetch_device_info to BeelineConnection"
```

---

### Task 5: DeviceInfoModal

**Files:**
- Create: `src/tui/device_info_modal.py`

**Step 1: Create the modal**

This is a UI component — Textual `ModalScreen` widgets don't lend themselves well to unit testing (they need a running app). We'll test via the integration in Task 7.

Create `src/tui/device_info_modal.py`:

```python
"""Modal screen for displaying device information."""

from rich.text import Text
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static

from ..devices import DeviceEntry, DeviceInfo


class DeviceInfoModal(ModalScreen):
    """Modal that shows device information."""

    DEFAULT_CSS = """
    DeviceInfoModal {
        align: center middle;
    }
    DeviceInfoModal #info-container {
        width: 40;
        height: auto;
        max-height: 80%;
        border: tall $surface-lighten-2;
        background: $surface;
        padding: 1 2;
    }
    DeviceInfoModal #info-title {
        text-align: center;
        text-style: bold;
        margin-bottom: 1;
    }
    DeviceInfoModal #info-address {
        text-align: center;
        color: $text-muted;
        margin-bottom: 1;
    }
    DeviceInfoModal .info-row {
        height: 1;
    }
    DeviceInfoModal #info-warning {
        color: $warning;
        margin-top: 1;
    }
    DeviceInfoModal #info-updated {
        color: $text-muted;
        margin-top: 1;
    }
    DeviceInfoModal #info-hint {
        text-align: center;
        color: $text-muted;
        margin-top: 1;
    }
    """

    BINDINGS = [
        Binding("escape", "dismiss", "Close", show=False),
    ]

    def __init__(self, entry: DeviceEntry, is_connected: bool):
        super().__init__()
        self._entry = entry
        self._is_connected = is_connected

    def compose(self):
        with Vertical(id="info-container"):
            yield Static(self._entry.name, id="info-title")
            yield Static(
                Text(self._entry.address, style="dim"),
                id="info-address",
            )

            info = self._entry.device_info
            if info is None:
                yield Static("No device info available — connect first.")
            else:
                rows = [
                    ("Firmware", info.firmware_version),
                    ("Hardware", info.hardware_version),
                    ("Device ID", info.device_id),
                    ("MAC Address", info.mac_address),
                    ("Model", info.model_number),
                    ("Serial", info.serial_number),
                    ("FW Revision", info.firmware_revision),
                    ("HW Revision", info.hardware_revision),
                    ("Manufacturer", info.manufacturer_name),
                ]
                for label, value in rows:
                    display = value if value else "—"
                    yield Static(
                        Text(f"  {label:<14} {display}"),
                        classes="info-row",
                    )

                if not self._is_connected:
                    yield Static(
                        Text("⚠ Device disconnected — data may be stale", style="yellow"),
                        id="info-warning",
                    )

                if info.last_updated:
                    yield Static(
                        Text(f"Last updated: {info.last_updated}", style="dim"),
                        id="info-updated",
                    )

            yield Static(Text("[Escape] close", style="dim"), id="info-hint")
```

**Step 2: Commit**

```bash
git add src/tui/device_info_modal.py
git commit -m "Add DeviceInfoModal screen"
```

---

### Task 6: Wire [i] binding into devices panel

**Files:**
- Modify: `src/tui/devices_panel.py`

**Step 1: Add InfoRequested message and binding**

In `src/tui/devices_panel.py`:

1. Update `PANEL_HINTS`:
```python
PANEL_HINTS = """\
[s] scan  [S] scan all
[c] (dis)connect  [f] forget
[d] set default  [i] info"""
```

2. Add binding to `BINDINGS`:
```python
Binding("i", "device_info", "Info", show=False),
```

3. Add message class inside `DevicesPanel`:
```python
class InfoRequested(Message):
    def __init__(self, address: str):
        super().__init__()
        self.address = address
```

4. Add action method:
```python
def action_device_info(self) -> None:
    if addr := self._selected_address():
        self.post_message(self.InfoRequested(address=addr))
```

**Step 2: Commit**

```bash
git add src/tui/devices_panel.py
git commit -m "Add [i] info binding to devices panel"
```

---

### Task 7: Wire everything into the app

**Files:**
- Modify: `src/tui/app.py`

**Step 1: Import the modal**

Add to imports in `src/tui/app.py`:

```python
from .device_info_modal import DeviceInfoModal
```

**Step 2: Add info request handler**

Add method to `BeelineApp`:

```python
def on_devices_panel_info_requested(self, event: DevicesPanel.InfoRequested) -> None:
    entry = self.device_manager._find(event.address)
    if not entry:
        return
    is_connected = (
        self.conn is not None
        and self.conn.is_connected
        and self.conn.address == event.address
    )
    self.push_screen(DeviceInfoModal(entry, is_connected))
```

**Step 3: Fetch device info on connect**

In `on_devices_panel_connect_requested`, after the `self.conn = conn` and `mark_known` lines (around the else branch that handles new connections), add:

```python
info = await conn.fetch_device_info()
if info:
    entry = self.device_manager._find(event.address)
    if entry:
        entry.device_info = info
        self.device_manager._save()
```

**Step 4: Fetch device info on auto-reconnect**

In `auto_reconnect`, after `self.conn = conn` and before `self._refresh_device_list()`, add:

```python
info = await conn.fetch_device_info()
if info:
    default.device_info = info
    self.device_manager._save()
```

**Step 5: Commit**

```bash
git add src/tui/app.py
git commit -m "Wire device info fetch and modal into app"
```

---

### Task 8: Manual testing and polish

**Step 1: Run the full test suite**

Run: `python -m pytest -v`
Expected: all PASS

**Step 2: Manual testing checklist**

Start the TUI (`python -m src.tui.app` or however it's invoked), then:

1. Open device panel (`/`)
2. Scan for devices (`s`)
3. Connect to a device (`c`) — verify info is fetched (check logs)
4. Press `[i]` on the connected device — verify modal shows all fields
5. Press `[Escape]` — modal closes, back to panel
6. Disconnect (`c`) then press `[i]` again — verify staleness warning shows
7. Restart app, open panel, press `[i]` on the known device — verify cached info loads from JSON
8. Press `[i]` on a scanned (never-connected) device — verify "connect first" message

**Step 3: Fix any issues found during manual testing, commit**

```bash
git add -u
git commit -m "Polish device info feature"
```
