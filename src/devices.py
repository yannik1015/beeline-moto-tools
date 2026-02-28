"""Device state model and manager for the Beeline TUI."""

import enum
import json
from dataclasses import dataclass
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


DEFAULT_DEVICES_PATH = Path.home() / ".beeline" / "devices.json"


class DeviceManager:
    """Manages the device list with persistence."""

    def __init__(self, path: Path = DEFAULT_DEVICES_PATH):
        self.path = path
        self.devices: list[DeviceEntry] = []
        self._load()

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
