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
                        Text("Device disconnected — data may be stale", style="yellow"),
                        id="info-warning",
                    )

                if info.last_updated:
                    yield Static(
                        Text(f"Last updated: {info.last_updated}", style="dim"),
                        id="info-updated",
                    )

            yield Static(Text("[Escape] close", style="dim"), id="info-hint")
