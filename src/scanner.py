"""BLE scanner to find Beeline Moto II devices."""

import asyncio

from bleak import BleakScanner
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from .protocol import SERVICE_UUID


async def find_beelines(timeout: float = 10.0) -> list[BLEDevice]:
    """Scan for Beeline devices advertising the custom service UUID."""
    found: list[BLEDevice] = []

    def callback(device: BLEDevice, adv: AdvertisementData) -> None:
        if SERVICE_UUID.lower() in [u.lower() for u in (adv.service_uuids or [])]:
            if device not in found:
                found.append(device)
                print(f"  Found: {device.name or 'Unknown'} [{device.address}] RSSI={adv.rssi}")

    print(f"Scanning for Beeline devices ({timeout}s)...")
    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()
    await asyncio.sleep(timeout)
    await scanner.stop()

    if not found:
        # Fall back to scanning by name
        print("No devices found by UUID. Scanning by name...")
        scanner = BleakScanner()
        devices = await scanner.discover(timeout=timeout)
        for d in devices:
            if d.name and "beeline" in d.name.lower():
                found.append(d)
                print(f"  Found by name: {d.name} [{d.address}]")

    return found


async def scan_all(timeout: float = 10.0) -> list[BLEDevice]:
    """Scan for ALL BLE devices (useful for debugging)."""
    print(f"Scanning all BLE devices ({timeout}s)...")
    scanner = BleakScanner()
    devices = await scanner.discover(timeout=timeout)
    for d in sorted(devices, key=lambda x: x.name or ""):
        print(f"  {d.name or '(unnamed)':<30} [{d.address}]")
    print(f"Total: {len(devices)} devices")
    return devices
