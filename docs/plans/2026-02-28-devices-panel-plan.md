# Devices Panel Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a toggleable left-side devices panel that manages BLE device scanning, connecting, and state, replacing the REPL-based connection commands.

**Architecture:** Two new modules — `devices.py` (state model + persistence) and `devices_panel.py` (Textual widget). The panel integrates into the existing `BeelineApp` layout alongside the help panel. Device list state and connection state are orthogonal: `DeviceManager` owns discovery/memory, `BeelineConnection` remains the singleton runtime connection.

**Tech Stack:** Python 3, Textual (ListView, ListItem, Static), JSON persistence

**Design doc:** `docs/plans/2026-02-28-devices-panel-design.md`

---

### Task 1: DeviceManager model — data classes and basic operations

**Files:**
- Create: `src/devices.py`
- Create: `tests/test_devices.py`

**Step 1: Write failing tests for DeviceEntry and DeviceState**

```python
# tests/test_devices.py
"""Tests for device state model and manager."""

import json
from pathlib import Path

from src.devices import DeviceState, DeviceEntry, DeviceManager


class TestDeviceEntry:
    def test_create_scanned_beeline(self):
        entry = DeviceEntry(
            address="AA:BB:CC:DD:EE:FF",
            name="Moto II D459",
            state=DeviceState.SCANNED,
            is_default=False,
            is_beeline=True,
        )
        assert entry.address == "AA:BB:CC:DD:EE:FF"
        assert entry.name == "Moto II D459"
        assert entry.state == DeviceState.SCANNED
        assert entry.is_default is False
        assert entry.is_beeline is True

    def test_create_non_beeline(self):
        entry = DeviceEntry(
            address="11:22:33:44:55:66",
            name="Other Device",
            state=DeviceState.SCANNED,
            is_default=False,
            is_beeline=False,
        )
        assert entry.is_beeline is False
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/test_devices.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.devices'`

**Step 3: Write minimal DeviceState and DeviceEntry**

```python
# src/devices.py
"""Device state model and manager for the Beeline TUI."""

import enum
import json
from dataclasses import dataclass, asdict
from pathlib import Path


class DeviceState(enum.Enum):
    SCANNED = "scanned"
    KNOWN = "known"


@dataclass
class DeviceEntry:
    address: str
    name: str
    state: DeviceState
    is_default: bool
    is_beeline: bool
```

**Step 4: Run tests to verify they pass**

Run: `pytest tests/test_devices.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add src/devices.py tests/test_devices.py
git commit -m "Add DeviceState and DeviceEntry data classes"
```

---

### Task 2: DeviceManager — add/update devices from scans

**Files:**
- Modify: `src/devices.py`
- Modify: `tests/test_devices.py`

**Step 1: Write failing tests for DeviceManager scan operations**

Append to `tests/test_devices.py`:

```python
class TestDeviceManagerScan:
    def test_add_from_scan_new_device(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Moto II", is_beeline=True)
        assert len(mgr.devices) == 1
        assert mgr.devices[0].address == "AA:BB:CC"
        assert mgr.devices[0].state == DeviceState.SCANNED

    def test_add_from_scan_updates_existing_scanned(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Old Name", is_beeline=True)
        mgr.add_from_scan("AA:BB:CC", "New Name", is_beeline=True)
        assert len(mgr.devices) == 1
        assert mgr.devices[0].name == "New Name"

    def test_add_from_scan_does_not_demote_known(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Moto II", is_beeline=True)
        mgr.mark_known("AA:BB:CC")
        mgr.add_from_scan("AA:BB:CC", "Moto II", is_beeline=True)
        assert mgr.devices[0].state == DeviceState.KNOWN

    def test_add_multiple_devices(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Dev1", is_beeline=True)
        mgr.add_from_scan("DD:EE:FF", "Dev2", is_beeline=False)
        assert len(mgr.devices) == 2

    def test_clear_scanned_removes_only_scanned(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Scanned", is_beeline=True)
        mgr.add_from_scan("DD:EE:FF", "Known", is_beeline=True)
        mgr.mark_known("DD:EE:FF")
        mgr.clear_scanned()
        assert len(mgr.devices) == 1
        assert mgr.devices[0].address == "DD:EE:FF"
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/test_devices.py::TestDeviceManagerScan -v`
Expected: FAIL — `cannot import name 'DeviceManager'`

**Step 3: Implement DeviceManager with scan operations**

Add to `src/devices.py`:

```python
DEFAULT_DEVICES_PATH = Path.home() / ".beeline" / "devices.json"


class DeviceManager:
    """Manages the device list with persistence."""

    def __init__(self, path: Path = DEFAULT_DEVICES_PATH):
        self.path = path
        self.devices: list[DeviceEntry] = []
        self._load()

    def _find(self, address: str) -> DeviceEntry | None:
        for d in self.devices:
            if d.address == address:
                return d
        return None

    def add_from_scan(self, address: str, name: str, is_beeline: bool) -> DeviceEntry:
        existing = self._find(address)
        if existing:
            existing.name = name
            return existing
        entry = DeviceEntry(
            address=address,
            name=name,
            state=DeviceState.SCANNED,
            is_default=False,
            is_beeline=is_beeline,
        )
        self.devices.append(entry)
        return entry

    def mark_known(self, address: str) -> None:
        entry = self._find(address)
        if entry:
            entry.state = DeviceState.KNOWN
            self._save()

    def clear_scanned(self) -> None:
        self.devices = [d for d in self.devices if d.state != DeviceState.SCANNED]

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text())
            for d in data.get("devices", []):
                self.devices.append(DeviceEntry(
                    address=d["address"],
                    name=d["name"],
                    state=DeviceState(d["state"]),
                    is_default=d.get("is_default", False),
                    is_beeline=d.get("is_beeline", True),
                ))
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            self.devices = []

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
                }
                for d in self.devices
                if d.state == DeviceState.KNOWN
            ]
        }
        self.path.write_text(json.dumps(data, indent=2) + "\n")
```

**Step 4: Run tests to verify they pass**

Run: `pytest tests/test_devices.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add src/devices.py tests/test_devices.py
git commit -m "Add DeviceManager with scan and state operations"
```

---

### Task 3: DeviceManager — forget, set default, persistence

**Files:**
- Modify: `src/devices.py`
- Modify: `tests/test_devices.py`

**Step 1: Write failing tests**

Append to `tests/test_devices.py`:

```python
class TestDeviceManagerForget:
    def test_forget_known_device(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Dev", is_beeline=True)
        mgr.mark_known("AA:BB:CC")
        mgr.forget("AA:BB:CC")
        assert len(mgr.devices) == 0

    def test_forget_scanned_device(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Dev", is_beeline=True)
        mgr.forget("AA:BB:CC")
        assert len(mgr.devices) == 0

    def test_forget_nonexistent_noop(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.forget("NOPE")  # should not raise


class TestDeviceManagerDefault:
    def test_set_default(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Dev", is_beeline=True)
        mgr.toggle_default("AA:BB:CC")
        assert mgr.devices[0].is_default is True

    def test_toggle_default_off(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Dev", is_beeline=True)
        mgr.toggle_default("AA:BB:CC")
        mgr.toggle_default("AA:BB:CC")
        assert mgr.devices[0].is_default is False

    def test_set_default_clears_previous(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        mgr.add_from_scan("AA:BB:CC", "Dev1", is_beeline=True)
        mgr.add_from_scan("DD:EE:FF", "Dev2", is_beeline=True)
        mgr.toggle_default("AA:BB:CC")
        mgr.toggle_default("DD:EE:FF")
        assert mgr._find("AA:BB:CC").is_default is False
        assert mgr._find("DD:EE:FF").is_default is True

    def test_get_default_device(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "devices.json")
        assert mgr.get_default() is None
        mgr.add_from_scan("AA:BB:CC", "Dev", is_beeline=True)
        mgr.toggle_default("AA:BB:CC")
        assert mgr.get_default().address == "AA:BB:CC"


class TestDeviceManagerPersistence:
    def test_save_and_load_known_devices(self, tmp_path):
        path = tmp_path / "devices.json"
        mgr = DeviceManager(path=path)
        mgr.add_from_scan("AA:BB:CC", "Dev1", is_beeline=True)
        mgr.mark_known("AA:BB:CC")
        mgr.toggle_default("AA:BB:CC")
        mgr.add_from_scan("DD:EE:FF", "Dev2", is_beeline=True)  # scanned only

        mgr2 = DeviceManager(path=path)
        assert len(mgr2.devices) == 1
        assert mgr2.devices[0].address == "AA:BB:CC"
        assert mgr2.devices[0].is_default is True

    def test_missing_file_loads_empty(self, tmp_path):
        mgr = DeviceManager(path=tmp_path / "nope.json")
        assert mgr.devices == []

    def test_corrupt_file_loads_empty(self, tmp_path):
        path = tmp_path / "devices.json"
        path.write_text("not json")
        mgr = DeviceManager(path=path)
        assert mgr.devices == []
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/test_devices.py::TestDeviceManagerForget tests/test_devices.py::TestDeviceManagerDefault tests/test_devices.py::TestDeviceManagerPersistence -v`
Expected: FAIL — `has no attribute 'forget'` / `has no attribute 'toggle_default'`

**Step 3: Implement forget, toggle_default, get_default**

Add to `DeviceManager` in `src/devices.py`:

```python
    def forget(self, address: str) -> None:
        self.devices = [d for d in self.devices if d.address != address]
        self._save()

    def toggle_default(self, address: str) -> None:
        entry = self._find(address)
        if not entry:
            return
        if entry.is_default:
            entry.is_default = False
        else:
            for d in self.devices:
                d.is_default = False
            entry.is_default = True
        self._save()

    def get_default(self) -> DeviceEntry | None:
        for d in self.devices:
            if d.is_default:
                return d
        return None
```

**Step 4: Run tests to verify they pass**

Run: `pytest tests/test_devices.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add src/devices.py tests/test_devices.py
git commit -m "Add forget, toggle_default, and persistence to DeviceManager"
```

---

### Task 4: Expose address property on BeelineConnection

**Files:**
- Modify: `src/connection.py:16-33`
- Modify: `tests/test_connection.py`

**Step 1: Write failing test**

Append to `tests/test_connection.py`:

```python
class TestAddressProperty:
    def test_address_from_string(self):
        conn = BeelineConnection("AA:BB:CC:DD:EE:FF")
        assert conn.address == "AA:BB:CC:DD:EE:FF"

    def test_address_from_ble_device(self):
        """BLEDevice has an .address attribute; connection should expose it."""
        class FakeDevice:
            address = "11:22:33:44:55:66"
        conn = BeelineConnection(FakeDevice())
        assert conn.address == "11:22:33:44:55:66"
```

**Step 2: Run to verify fail**

Run: `pytest tests/test_connection.py::TestAddressProperty -v`
Expected: FAIL — `has no attribute 'address'`

**Step 3: Add address property to BeelineConnection**

Add after the `is_connected` property in `src/connection.py`:

```python
    @property
    def address(self) -> str:
        if hasattr(self._device, "address"):
            return self._device.address
        return str(self._device)
```

**Step 4: Run tests**

Run: `pytest tests/test_connection.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add src/connection.py tests/test_connection.py
git commit -m "Expose address property on BeelineConnection"
```

---

### Task 5: DevicesPanel widget — basic structure and rendering

**Files:**
- Create: `src/devices_panel.py`

This task creates the panel widget with its visual structure. No keyboard actions yet — just rendering.

**Step 1: Create the DevicesPanel widget**

```python
# src/devices_panel.py
"""Devices panel widget for the Beeline TUI."""

from rich.text import Text
from textual.containers import Vertical
from textual.widgets import ListView, ListItem, Static


PANEL_HINTS = """\
[s] scan  [S] scan all
[c] (dis)connect  [f] forget
[d] set default"""


class DeviceListItem(ListItem):
    """A list item representing a single BLE device."""

    def __init__(self, address: str, name: str, is_beeline: bool, is_default: bool, css_class: str):
        super().__init__()
        self.device_address = address
        self.add_class(css_class)
        prefix = "[*] " if is_default else "~ " if not is_beeline else "    "
        self.name_text = Text(f"{prefix}{name}")
        self.addr_text = Text(f"    {address}", style="dim")

    def compose(self):
        yield Static(self.name_text)
        yield Static(self.addr_text)


class DevicesPanel(Vertical):
    """Left-side panel for managing BLE devices."""

    DEFAULT_CSS = """
    DevicesPanel {
        width: 30;
        display: none;
        border-right: tall $surface-lighten-2;
        padding: 0 1;
        background: $surface;
    }
    DevicesPanel #scan-indicator {
        height: 1;
        display: none;
        color: $accent;
    }
    DevicesPanel #device-list {
        height: 1fr;
    }
    DevicesPanel #panel-hints {
        height: auto;
        color: $text-muted;
    }
    DevicesPanel .device-scanned {
        color: $text-disabled;
    }
    DevicesPanel .device-known {
        color: $text;
    }
    DevicesPanel .device-connected {
        color: $success;
    }
    DevicesPanel .device-non-beeline {
        color: $error;
    }
    """

    def compose(self):
        yield Static("Scanning...", id="scan-indicator")
        yield ListView(id="device-list")
        yield Static(Text(PANEL_HINTS, style="dim"), id="panel-hints")

    def refresh_devices(self, devices, connected_address: str | None = None) -> None:
        """Rebuild the device list from DeviceManager.devices.

        Args:
            devices: list of DeviceEntry from DeviceManager
            connected_address: address of currently connected device (if any)
        """
        list_view = self.query_one("#device-list", ListView)
        list_view.clear()
        for d in devices:
            if connected_address and d.address == connected_address:
                css_class = "device-connected"
            elif not d.is_beeline:
                css_class = "device-non-beeline"
            elif d.state.value == "known":
                css_class = "device-known"
            else:
                css_class = "device-scanned"
            item = DeviceListItem(
                address=d.address,
                name=d.name,
                is_beeline=d.is_beeline,
                is_default=d.is_default,
                css_class=css_class,
            )
            list_view.append(item)

    def set_scanning(self, active: bool) -> None:
        self.query_one("#scan-indicator").display = active
```

**Step 2: Verify no import errors**

Run: `python -c "from src.devices_panel import DevicesPanel; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add src/devices_panel.py
git commit -m "Add DevicesPanel widget with device list rendering"
```

---

### Task 6: Wire DevicesPanel into BeelineApp layout

**Files:**
- Modify: `src/cli.py`

This task integrates the panel into the app layout, adds the `/` toggle binding, and manages focus.

**Step 1: Update imports in `src/cli.py`**

Replace the config import (line 17) and add devices imports:

```python
# Replace:
from .config import load_config, save_last_device, clear_last_device
# With:
from .devices import DeviceManager
from .devices_panel import DevicesPanel
```

**Step 2: Add `/` binding to BINDINGS (line 231-234)**

```python
    BINDINGS = [
        Binding("question_mark", "show_help", "Help", priority=True, show=False),
        Binding("slash", "toggle_devices", "Devices", priority=True, show=False),
        Binding("q", "quit_app", "Quit", priority=True, show=False),
    ]
```

**Step 3: Add CSS for the devices panel**

Add inside the CSS string, after `#main-area`:

```css
    DevicesPanel {
        width: 30;
        display: none;
        border-right: tall $surface-lighten-2;
        padding: 0 1;
        background: $surface;
    }
```

**Step 4: Add reactive for devices_visible and DeviceManager to `__init__`**

```python
    help_visible: reactive[bool] = reactive(False)
    devices_visible: reactive[bool] = reactive(False)

    def __init__(self):
        super().__init__()
        self.conn: BeelineConnection | None = None
        self.last_scan: dict = {}
        self.history = CommandHistory()
        self.device_manager = DeviceManager()
```

**Step 5: Update `compose()` to include DevicesPanel (line 280-294)**

```python
    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static(
            Text("[/] toggle devices / [?] toggle help / [q] quit"),
            id="keyhints",
        )
        with Horizontal(id="main-area"):
            yield DevicesPanel(id="devices-panel")
            yield RichLog(id="log", highlight=True, markup=True)
            with VerticalScroll(id="help-panel"):
                yield Static(Text(HELP_TEXT), id="help-text")
        with Horizontal(id="input-bar"):
            yield Static("beeline>", id="prompt")
            yield CommandInput(
                self.history,
                placeholder="Type a command...",
                id="command-input",
                suggester=CommandSuggester(),
            )
```

**Step 6: Add toggle action and watcher**

```python
    def action_toggle_devices(self) -> None:
        self.devices_visible = not self.devices_visible

    def watch_devices_visible(self, value: bool) -> None:
        try:
            panel = self.query_one("#devices-panel", DevicesPanel)
            panel.display = value
            if value:
                self._refresh_device_list()
                panel.query_one("#device-list", ListView).focus()
            else:
                self.query_one(CommandInput).focus()
        except Exception:
            pass
```

Note: import `ListView` at the top of cli.py: `from textual.widgets import Header, Input, ListView, RichLog, Static`

**Step 7: Add helper to refresh device list**

```python
    def _refresh_device_list(self) -> None:
        try:
            panel = self.query_one("#devices-panel", DevicesPanel)
            connected_addr = self.conn.address if self.conn and self.conn.is_connected else None
            panel.refresh_devices(self.device_manager.devices, connected_addr)
        except Exception:
            pass
```

**Step 8: Verify the app starts**

Run: `python beeline.py` — the app should start. Press `/` to toggle the (empty) devices panel. Press `/` again to close it and return focus to the REPL. Press `q` to quit.

**Step 9: Commit**

```bash
git add src/cli.py
git commit -m "Wire DevicesPanel into BeelineApp layout with toggle and focus"
```

---

### Task 7: Panel keyboard actions — scan, connect, forget, default

**Files:**
- Modify: `src/devices_panel.py`
- Modify: `src/cli.py`

This task adds the keyboard handlers for `s`, `S`, `c`, `f`, `d`, and `escape` in the panel. The panel posts Textual messages that the app handles.

**Step 1: Define custom messages in `src/devices_panel.py`**

Add to the top of the file, after imports:

```python
from textual.message import Message
```

Add inside `DevicesPanel` class, before `compose`:

```python
    class ScanRequested(Message):
        def __init__(self, scan_all: bool = False):
            super().__init__()
            self.scan_all = scan_all

    class ConnectRequested(Message):
        def __init__(self, address: str):
            super().__init__()
            self.address = address

    class ForgetRequested(Message):
        def __init__(self, address: str):
            super().__init__()
            self.address = address

    class DefaultRequested(Message):
        def __init__(self, address: str):
            super().__init__()
            self.address = address
```

**Step 2: Add key handler to DevicesPanel**

```python
    def on_key(self, event) -> None:
        if event.key == "s":
            event.prevent_default()
            event.stop()
            self.post_message(self.ScanRequested(scan_all=False))
        elif event.key == "S":
            event.prevent_default()
            event.stop()
            self.post_message(self.ScanRequested(scan_all=True))
        elif event.key == "escape":
            event.prevent_default()
            event.stop()
            # App watches devices_visible, which will refocus CommandInput
            self.app.devices_visible = False
        elif event.key in ("c", "f", "d"):
            list_view = self.query_one("#device-list", ListView)
            if list_view.highlighted_child is None:
                return
            event.prevent_default()
            event.stop()
            item = list_view.highlighted_child
            addr = item.device_address
            if event.key == "c":
                self.post_message(self.ConnectRequested(address=addr))
            elif event.key == "f":
                self.post_message(self.ForgetRequested(address=addr))
            elif event.key == "d":
                self.post_message(self.DefaultRequested(address=addr))
```

**Step 3: Handle messages in BeelineApp**

Add these handlers to `BeelineApp` in `src/cli.py`:

```python
    @work(thread=False)
    async def on_devices_panel_scan_requested(self, event: DevicesPanel.ScanRequested) -> None:
        panel = self.query_one("#devices-panel", DevicesPanel)
        panel.set_scanning(True)
        try:
            if event.scan_all:
                devices = await scan_all(log=self._scanner_log)
            else:
                devices = await find_beelines(log=self._scanner_log)
            # Clear old scanned devices before adding new scan results
            self.device_manager.clear_scanned()
            beeline_addresses = set()
            if not event.scan_all:
                for d in devices:
                    self.device_manager.add_from_scan(d.address, d.name or d.address, is_beeline=True)
            else:
                # For scan all, determine which are Beeline by checking service UUID
                beeline_devices = await find_beelines(timeout=0.1, log=lambda _: None)
                beeline_addresses = {d.address for d in beeline_devices}
                for d in devices:
                    is_bee = d.address in beeline_addresses
                    self.device_manager.add_from_scan(d.address, d.name or d.address, is_beeline=is_bee)
        finally:
            panel.set_scanning(False)
            self._refresh_device_list()

    @work(thread=False)
    async def on_devices_panel_connect_requested(self, event: DevicesPanel.ConnectRequested) -> None:
        entry = self.device_manager._find(event.address)
        if not entry or not entry.is_beeline:
            return
        if self.conn and self.conn.is_connected:
            if self.conn.address == event.address:
                # Disconnect
                await self.conn.disconnect()
                self.conn = None
            else:
                self.log_error("Already connected to another device. Disconnect first.")
                return
        else:
            # Connect
            self.conn = BeelineConnection(event.address, log_callback=self._connection_log)
            await self.conn.connect()
            self.device_manager.mark_known(event.address)
        self._refresh_device_list()

    def on_devices_panel_forget_requested(self, event: DevicesPanel.ForgetRequested) -> None:
        self.device_manager.forget(event.address)
        self.log_info(f"Forgot device {event.address}")
        self._refresh_device_list()

    def on_devices_panel_default_requested(self, event: DevicesPanel.DefaultRequested) -> None:
        entry = self.device_manager._find(event.address)
        if not entry or not entry.is_beeline:
            return
        self.device_manager.toggle_default(event.address)
        self._refresh_device_list()
```

**Step 4: Verify manually**

Run `python beeline.py`:
1. Press `/` to open devices panel
2. Press `s` to scan (should show scanning indicator, then populate list)
3. Use up/down to select a device
4. Press `d` to toggle default
5. Press `c` to connect
6. Press `c` again to disconnect
7. Press `f` to forget
8. Press `escape` to close panel

**Step 5: Commit**

```bash
git add src/devices_panel.py src/cli.py
git commit -m "Add keyboard actions for scan, connect, forget, default in devices panel"
```

---

### Task 8: Handle scan_all Beeline detection properly

**Files:**
- Modify: `src/scanner.py`
- Modify: `src/cli.py`

The `scan_all` case needs to know which devices are Beeline vs not. Rather than doing a double-scan, modify `scan_all` to also report which devices advertise the Beeline service UUID.

**Step 1: Update `scan_all` to return Beeline info**

Modify `scan_all` in `src/scanner.py` to track which devices advertise the Beeline service UUID:

```python
async def scan_all(
    timeout: float = 10.0,
    log: Callable[[str], None] | None = None,
) -> list[tuple[BLEDevice, bool]]:
    """Scan for ALL BLE devices. Returns list of (device, is_beeline) tuples."""
    _log = log or print
    _log(f"Scanning all BLE devices ({timeout}s)...")
    beeline_addrs: set[str] = set()

    def callback(device: BLEDevice, adv: AdvertisementData) -> None:
        if SERVICE_UUID.lower() in [u.lower() for u in (adv.service_uuids or [])]:
            beeline_addrs.add(device.address)

    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()
    await asyncio.sleep(timeout)
    await scanner.stop()

    devices = await BleakScanner.discover(timeout=timeout)
    result = []
    for d in sorted(devices, key=lambda x: x.name or ""):
        is_bee = d.address in beeline_addrs
        marker = "" if is_bee else "~ "
        _log(f"  {marker}{d.name or '(unnamed)':<30} [{d.address}]")
        result.append((d, is_bee))
    _log(f"Total: {len(devices)} devices")
    return result
```

**Step 2: Update the scan handler in `src/cli.py`**

Simplify `on_devices_panel_scan_requested` to use the new return type:

```python
    @work(thread=False)
    async def on_devices_panel_scan_requested(self, event: DevicesPanel.ScanRequested) -> None:
        panel = self.query_one("#devices-panel", DevicesPanel)
        panel.set_scanning(True)
        try:
            self.device_manager.clear_scanned()
            if event.scan_all:
                results = await scan_all(log=self._scanner_log)
                for device, is_bee in results:
                    self.device_manager.add_from_scan(
                        device.address, device.name or device.address, is_beeline=is_bee,
                    )
            else:
                devices = await find_beelines(log=self._scanner_log)
                for d in devices:
                    self.device_manager.add_from_scan(
                        d.address, d.name or d.address, is_beeline=True,
                    )
        finally:
            panel.set_scanning(False)
            self._refresh_device_list()
```

**Step 3: Commit**

```bash
git add src/scanner.py src/cli.py
git commit -m "Return Beeline detection info from scan_all"
```

---

### Task 9: Remove REPL connection commands and update help text

**Files:**
- Modify: `src/cli.py:22-84` (HELP_TEXT)
- Modify: `src/cli.py:384-476` (_dispatch)
- Modify: `src/completions.py`

**Step 1: Update HELP_TEXT**

Replace lines 22-84 of `src/cli.py`:

```python
HELP_TEXT = """\
Device Info:
  battery                    Read battery level
  firmware                   Get firmware version
  hardware                   Get hardware version
  device_id                  Get device identifier
  mac                        Get MAC address
  charge                     Get charge status

Navigation:
  bearing <degrees>          Set compass bearing (0-360)
  gps_bearing <degrees>      Set GPS-derived bearing
  anticipation <degrees>     Set look-ahead bearing
  distance <meters>          Set distance
  speed <value>              Set speed
  speed_limit <value>        Set speed limit
  screen <name|id>           Set screen (V2)
  screen_v3 <loop> <screen>  Set screen (V3 loop+screen)
  nav_overlay <type> [dur]   Set navigation overlay
  junction <type> [exit]     Set junction indicator
  route_status <status>      Set route status
  route_progress <0-100>     Set route progress percent
  distance_to_dest <meters>  Set distance to destination
  waypoint <current> <total> Set waypoint info
  eta <HH:MM>               Set ETA (24h format)
  eta clear                  Clear ETA
  time_remaining <HH:MM>     Set time remaining
  notification <type> [dur]  Show notification screen

Protobuf:
  destination <name>         Send a test destination
  destinations <n1> [n2]...  Send multiple destinations

Ride:
  start_ride [arrow|map]     Start ride (default: arrow)
  end_ride                   End ride
  app_status <fg|bg>         Set phone app status
  moving_state <state>       Set moving state
  end_ride_button <on|off>   Show/hide end ride button
  ride_stats <dist> [elev] [spd] [time]  Set ride statistics

Misc:
  backlight <on|off>         Toggle backlight
  beep [count] [on] [off]    Play beeps
  led <fx> <r> <g> <b>       Set LED effect + color
  phone_battery <0-100>      Set phone battery level
  setting <type> <value>     Set device setting
  reboot                     Reboot device

Raw:
  raw <hex bytes>            Send raw bytes
  log                        Show RX log

  help / ?                   Show this help
  quit / exit                Exit\
"""
```

**Step 2: Remove scan/connect/disconnect/forget from `_dispatch`**

Delete the `elif cmd == "scan":`, `elif cmd == "connect":`, `elif cmd == "disconnect":`, and `elif cmd == "forget":` blocks (lines 404-476) from `_dispatch()`.

**Step 3: Update `src/completions.py`**

Remove `connect`, `disconnect`, `forget`, `scan` from `COMMANDS` list. Remove `("scan", 0): ["all"]` from `ARG_COMPLETIONS`:

```python
COMMANDS = sorted([
    "anticipation", "app_status", "backlight", "battery", "bearing", "beep",
    "charge", "destination", "destinations",
    "distance", "distance_to_dest", "device_id", "end_ride", "end_ride_button",
    "eta", "exit", "firmware", "gps_bearing", "hardware", "help",
    "junction", "led", "log", "mac", "moving_state", "nav_overlay",
    "notification", "phone_battery", "quit", "raw", "reboot", "ride_stats",
    "route_progress", "route_status", "screen", "screen_v3", "setting",
    "speed", "speed_limit", "start_ride", "time_remaining", "waypoint",
])
```

And remove the `("scan", 0)` entry from `ARG_COMPLETIONS`.

**Step 4: Run tests to check nothing is broken**

Run: `pytest tests/ -v`
Expected: PASS (except test_config.py which we'll handle next)

**Step 5: Commit**

```bash
git add src/cli.py src/completions.py
git commit -m "Remove scan/connect/disconnect/forget REPL commands, update help text"
```

---

### Task 10: Delete config.py and update auto-reconnect

**Files:**
- Delete: `src/config.py`
- Delete: `tests/test_config.py`
- Modify: `src/cli.py`

**Step 1: Update auto_reconnect to use DeviceManager**

Replace the `auto_reconnect` method in `src/cli.py`:

```python
    @work(thread=False)
    async def auto_reconnect(self) -> None:
        default = self.device_manager.get_default()
        if not default:
            return
        self.log_system(f"Reconnecting to {default.name}...")
        try:
            conn = BeelineConnection(default.address, log_callback=self._connection_log)
            await conn.connect()
            self.conn = conn
            self._refresh_device_list()
        except Exception as e:
            self.log_error(f"Auto-reconnect failed: {e}")
```

**Step 2: Remove the `last_scan` dict from `__init__`**

The `last_scan` dict is no longer needed. Remove `self.last_scan: dict = {}` from `__init__`.

**Step 3: Remove config import from cli.py**

The `from .config import ...` line should already be removed from Task 6. Verify it's gone.

**Step 4: Delete config.py and test_config.py**

```bash
git rm src/config.py tests/test_config.py
```

**Step 5: Run all tests**

Run: `pytest tests/ -v`
Expected: PASS

**Step 6: Commit**

```bash
git add -u
git commit -m "Delete config.py, update auto-reconnect to use DeviceManager"
```

---

### Task 11: Handle `/` key in input and Escape from panel

**Files:**
- Modify: `src/cli.py`

The `/` key needs special handling: when typed in the CommandInput, it should toggle the devices panel (like `?` toggles help). When in the panel, `escape` closes it.

**Step 1: Add `/` handling to `on_input_changed`**

Update `on_input_changed` in `src/cli.py` to handle `/`:

```python
    def on_input_changed(self, event: Input.Changed) -> None:
        if event.value == "?":
            event.input.clear()
            self.help_visible = not self.help_visible
        elif event.value == "/":
            event.input.clear()
            self.devices_visible = not self.devices_visible
        elif event.value == "q":
            event.input.clear()
            self.run_worker(self.action_quit_app())
```

**Step 2: Verify manually**

Run `python beeline.py`:
- Type `/` in the REPL → panel opens, focus moves to panel
- Press `escape` → panel closes, focus returns to REPL
- Type `/` again → panel opens again

**Step 3: Commit**

```bash
git add src/cli.py
git commit -m "Handle / key in CommandInput to toggle devices panel"
```

---

### Task 12: Final cleanup and test pass

**Files:**
- Modify: `tests/test_completions.py` (if it references removed commands)
- Run full test suite

**Step 1: Check test_completions.py for references to removed commands**

Read `tests/test_completions.py` and remove any assertions about `scan`, `connect`, `disconnect`, `forget`.

**Step 2: Run full test suite**

Run: `pytest tests/ -v`
Expected: All PASS

**Step 3: Manual smoke test**

Run `python beeline.py` and verify:
1. App starts, shows `[/] toggle devices / [?] toggle help / [q] quit` hints
2. `/` opens devices panel on the left with "Devices" title area
3. Panel shows usage hints at bottom
4. `s` triggers a Beeline scan, spinner shows, results populate
5. `S` triggers an all-device scan, non-Beeline devices shown with `~` and red
6. Arrow keys navigate device list
7. `c` connects/disconnects
8. `f` forgets a device
9. `d` toggles default (`[*]` indicator)
10. `escape` or `/` closes panel, focus returns to REPL
11. `?` still toggles help panel
12. REPL no longer accepts `scan`, `connect`, `disconnect`, `forget`
13. `battery` works from REPL when connected
14. Help text shows `battery` under Device Info
15. Quit with `q`

**Step 4: Commit**

```bash
git add -A
git commit -m "Clean up tests and finalize devices panel integration"
```
