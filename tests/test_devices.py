"""Tests for device state model and manager."""

import json
from pathlib import Path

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
