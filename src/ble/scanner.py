"""BLE scanner to find Beeline Moto II devices."""

import asyncio
from collections.abc import Callable

from bleak import BleakScanner
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from .protocol import SERVICE_UUID


async def find_beelines(
    timeout: float = 10.0,
    log: Callable[[str], None] | None = None,
) -> list[BLEDevice]:
    """Scan for Beeline devices advertising the custom service UUID."""
    _log = log or print
    found: list[BLEDevice] = []

    def callback(device: BLEDevice, adv: AdvertisementData) -> None:
        service_uuids = [u.lower() for u in (adv.service_uuids or [])]
        if SERVICE_UUID.lower() in service_uuids and device not in found:
            found.append(device)
            _log(f"  Found: {device.name or 'Unknown'} [{device.address}] RSSI={adv.rssi}")

    _log(f"Scanning for Beeline devices ({timeout}s)...")
    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()
    await asyncio.sleep(timeout)
    await scanner.stop()

    if not found:
        _log("No devices found by UUID. Scanning by name...")
        scanner = BleakScanner()
        devices = await scanner.discover(timeout=timeout)
        for d in devices:
            if d.name and "beeline" in d.name.lower():
                found.append(d)
                _log(f"  Found by name: {d.name} [{d.address}]")

    return found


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
