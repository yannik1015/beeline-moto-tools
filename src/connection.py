"""BLE connection manager for Beeline Moto II."""

import asyncio
from collections.abc import Callable

from bleak import BleakClient
from bleak.backends.device import BLEDevice

from .protocol import TX_UUID, RX_UUID, BATTERY_UUID, SERVICE_UUID, format_command, decode_rx, get_firmware_version


class BeelineConnection:
    """Manages a BLE connection to a Beeline Moto II device."""

    def __init__(self, device: BLEDevice | str):
        """Initialize with a BLEDevice or address string."""
        self._device = device
        self._client: BleakClient | None = None
        self._rx_callbacks: list[Callable[[bytes], None]] = []
        self._rx_log: list[bytes] = []

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    def on_rx(self, callback: Callable[[bytes], None]) -> None:
        """Register a callback for RX notifications."""
        self._rx_callbacks.append(callback)

    def _handle_rx(self, _sender: int, data: bytearray) -> None:
        """Internal RX notification handler."""
        raw = bytes(data)
        self._rx_log.append(raw)
        print(f"  ← RX: {decode_rx(raw)}")
        for cb in self._rx_callbacks:
            cb(raw)

    async def connect(self) -> None:
        """Connect to the device and subscribe to RX notifications."""
        print(f"Connecting to {self._device}...")
        self._client = BleakClient(self._device)
        await self._client.connect()
        print(f"Connected. MTU: {self._client.mtu_size}")

        # Discover services
        services = self._client.services
        print("Services:")
        for service in services:
            print(f"  {service.uuid}: {service.description}")
            for char in service.characteristics:
                props = ", ".join(char.properties)
                print(f"    {char.uuid}: {char.description} [{props}]")

        # Subscribe to RX notifications
        await self._client.start_notify(RX_UUID, self._handle_rx)
        print(f"Subscribed to RX notifications ({RX_UUID})")

        # Query firmware version to wake the device
        await self.send_and_wait(get_firmware_version())

    async def disconnect(self) -> None:
        """Disconnect from the device."""
        if self._client and self._client.is_connected:
            await self._client.stop_notify(RX_UUID)
            await self._client.disconnect()
            print("Disconnected.")
        self._client = None

    async def send(self, data: bytes) -> None:
        """Send a command to the TX characteristic."""
        if not self.is_connected:
            raise RuntimeError("Not connected")
        print(f"  → TX: {format_command(data)}")
        await self._client.write_gatt_char(TX_UUID, data, response=False)

    async def send_and_wait(self, data: bytes, timeout: float = 2.0) -> bytes | None:
        """Send a command and wait for the first RX response."""
        if not self.is_connected:
            raise RuntimeError("Not connected")

        response: asyncio.Future[bytes] = asyncio.get_event_loop().create_future()

        def on_response(rx_data: bytes) -> None:
            if not response.done():
                response.set_result(rx_data)

        self._rx_callbacks.append(on_response)
        try:
            await self.send(data)
            return await asyncio.wait_for(response, timeout=timeout)
        except asyncio.TimeoutError:
            print("  (no response within timeout)")
            return None
        finally:
            self._rx_callbacks.remove(on_response)

    async def read_battery(self) -> int | None:
        """Read battery level from standard battery characteristic."""
        if not self.is_connected:
            return None
        try:
            data = await self._client.read_gatt_char(BATTERY_UUID)
            return data[0] if data else None
        except Exception as e:
            print(f"  Battery read failed: {e}")
            return None

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *args):
        await self.disconnect()
