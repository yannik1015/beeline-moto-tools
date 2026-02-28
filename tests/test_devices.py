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
