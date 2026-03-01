"""Devices panel widget for the Beeline TUI."""

from rich.text import Text
from textual.binding import Binding
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import ListView, ListItem, Static


PANEL_HINTS = """\
[s] scan  [S] scan all
[c] (dis)connect  [f] forget
[d] set default  [i] info"""


class DeviceListItem(ListItem):
    """A list item representing a single BLE device."""

    PANEL_INNER_WIDTH = 40  # 44 panel - 2*padding(0 1) - 2*listitem padding

    def __init__(
        self,
        address: str,
        name: str,
        is_beeline: bool,
        is_default: bool,
        css_class: str,
        battery: tuple[int, str] | None = None,
    ):
        super().__init__()
        self.device_address = address
        self.add_class(css_class)
        prefix = "[*] " if is_default else "~ " if not is_beeline else "    "
        name_part = f"{prefix}{name}"
        if battery:
            pct, status = battery
            if status == "CHARGING":
                indicator = f"\u26a1\ufe0f {pct}%"
            elif pct > 50:
                indicator = f"\U0001f50b {pct}%"
            else:
                indicator = f"\U0001faab {pct}%"
            # Right-align: pad between name and indicator
            gap = self.PANEL_INNER_WIDTH - len(name_part) - len(indicator)
            if gap < 1:
                gap = 1
            self.name_text = Text(f"{name_part}{' ' * gap}{indicator}")
        else:
            self.name_text = Text(name_part)
        self.addr_text = Text(f"    {address}", style="dim")

    def compose(self):
        yield Static(self.name_text)
        yield Static(self.addr_text)


class DevicesPanel(Vertical):
    """Left-side panel for managing BLE devices."""

    DEFAULT_CSS = """
    DevicesPanel {
        width: 44;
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

    # Bindings instead of on_key — an empty ListView is falsy, so Textual's
    # `self.focused or self.screen` in App.on_event skips forwarding Key events
    # to the focused widget. Bindings use `is not None` and work correctly.
    BINDINGS = [
        Binding("s", "scan", "Scan", show=False),
        Binding("S", "scan_all", "Scan All", show=False),
        Binding("escape", "close_panel", "Close", show=False),
        Binding("c", "device_connect", "Connect", show=False),
        Binding("f", "device_forget", "Forget", show=False),
        Binding("d", "device_default", "Default", show=False),
        Binding("i", "device_info", "Info", show=False),
    ]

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

    class InfoRequested(Message):
        def __init__(self, address: str):
            super().__init__()
            self.address = address

    def compose(self):
        yield Static("Scanning...", id="scan-indicator")
        yield ListView(id="device-list")
        yield Static(Text(PANEL_HINTS, style="dim"), id="panel-hints")

    def refresh_devices(
        self,
        devices,
        connected_address: str | None = None,
        battery: tuple[int, str] | None = None,
    ) -> None:
        """Rebuild the device list from DeviceManager.devices.

        battery: (percentage, status_name) for the connected device, if known.
        """
        list_view = self.query_one("#device-list", ListView)
        list_view.clear()
        for d in devices:
            is_connected = connected_address and d.address == connected_address
            if is_connected:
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
                battery=battery if is_connected else None,
            )
            list_view.append(item)

    def set_scanning(self, active: bool) -> None:
        self.query_one("#scan-indicator").display = active

    def action_scan(self) -> None:
        self.post_message(self.ScanRequested(scan_all=False))

    def action_scan_all(self) -> None:
        self.post_message(self.ScanRequested(scan_all=True))

    def action_close_panel(self) -> None:
        self.app.devices_visible = False

    def _selected_address(self) -> str | None:
        list_view = self.query_one("#device-list", ListView)
        if list_view.highlighted_child is None:
            return None
        return list_view.highlighted_child.device_address

    def action_device_connect(self) -> None:
        if addr := self._selected_address():
            self.post_message(self.ConnectRequested(address=addr))

    def action_device_forget(self) -> None:
        if addr := self._selected_address():
            self.post_message(self.ForgetRequested(address=addr))

    def action_device_default(self) -> None:
        if addr := self._selected_address():
            self.post_message(self.DefaultRequested(address=addr))

    def action_device_info(self) -> None:
        if addr := self._selected_address():
            self.post_message(self.InfoRequested(address=addr))
