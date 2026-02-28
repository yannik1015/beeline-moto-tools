"""Persistent config for the Beeline CLI."""

import json
from pathlib import Path

DEFAULT_CONFIG_PATH = Path.home() / ".beeline" / "config.json"


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> dict:
    """Load config from JSON file. Returns {} if missing or corrupt."""
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_last_device(address: str, name: str, path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Save last connected device to config."""
    path.parent.mkdir(parents=True, exist_ok=True)
    config = load_config(path)
    config["last_device"] = {"address": address, "name": name}
    path.write_text(json.dumps(config, indent=2) + "\n")


def clear_last_device(path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Remove saved device from config."""
    config = load_config(path)
    if "last_device" in config:
        del config["last_device"]
        path.write_text(json.dumps(config, indent=2) + "\n")
