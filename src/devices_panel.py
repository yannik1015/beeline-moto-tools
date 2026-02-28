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
        """Rebuild the device list from DeviceManager.devices."""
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
