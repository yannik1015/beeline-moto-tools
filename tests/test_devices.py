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
