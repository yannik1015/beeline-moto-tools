"""BLE connection manager for Beeline Moto II."""

import asyncio
from collections.abc import Callable
from datetime import datetime

from bleak import BleakClient
from bleak.backends.device import BLEDevice

from ..devices import DeviceInfo
from ..types import ChargeStatus
from .protocol import (
    TX_UUID, RX_UUID, BATTERY_UUID, SERVICE_UUID,
    Command, format_command, decode_rx, get_firmware_version,
    get_hardware_version, get_device_id, get_mac_address, get_charge_status,
    parse_firmware_version, parse_hardware_version, parse_device_id, parse_mac_address,
    parse_charge_status,
)
from ..types import RxNotification
from .models import (
    ALL_MODELS, BeelineModel, FirmwareVersion, ModelCapabilities,
    command_availability,
)


def guess_model_from_name(name: str | None) -> BeelineModel | None:
    """Best-effort model detection from the BLE advertised name.

    Note: Moto II advertises "Moto II"; classic Motos advertise "Moto".
    Order matters — check longer names first.
    """
    if not name:
        return None
    n = name.lower()
    if "moto ii" in n or "moto2" in n:
        return BeelineModel.MOTO2
    if "moto metal" in n:
        return BeelineModel.MOTO_METAL
    if "triumph" in n:
        return BeelineModel.MOTO_TRIUMPH
    if "velo" in n:
        return BeelineModel.VELO2 if ("velo 2" in n or "velo2" in n) else BeelineModel.VELO
    if "moto" in n:
        return BeelineModel.MOTO
    return None


def guess_model_from_hardware(hw_data: bytes | None) -> BeelineModel | None:
    """Model id reported by GET_HARDWARE_VERSION (int16 at payload[1:3]).

    Verified live on a Moto 1: product=2 == BeelineModel.MOTO.
    """
    if not hw_data or len(hw_data) < 3:
        return None
    try:
        return BeelineModel(int.from_bytes(hw_data[1:3], "big"))
    except ValueError:
        return None


def _default_log(msg: str, level: str = "info") -> None:
    print(msg)


class BeelineConnection:
    """Manages a BLE connection to a Beeline device (Moto II and classic Moto/Velo)."""

    def __init__(
        self,
        device: BLEDevice | str,
        log_callback: Callable[[str, str], None] | None = None,
    ):
        """Initialize with a BLEDevice or address string.

        log_callback receives (message, level) where level is one of:
        "tx", "rx", "info", "error".
        """
        self._device = device
        self._client: BleakClient | None = None
        self._rx_callbacks: list[Callable[[bytes], None]] = []
        self._rx_log: list[bytes] = []
        self._log = log_callback or _default_log
        self.charge_status: tuple[int, ChargeStatus] | None = None
        self.firmware_version: FirmwareVersion | None = None
        self.model: BeelineModel | None = None

    @property
    def capabilities(self) -> ModelCapabilities | None:
        """Capability matrix for the detected model, or None if unknown."""
        return ALL_MODELS.get(self.model) if self.model is not None else None

    def set_model(self, model: BeelineModel | None) -> None:
        """Set/override the device model used for command capability warnings."""
        self.model = model
        if model is not None:
            caps = ALL_MODELS[model]
            self._log(
                f"Device model: {caps.title} (id={model.value})", "info"
            )

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    @property
    def address(self) -> str:
        if hasattr(self._device, "address"):
            return self._device.address
        return str(self._device)

    def on_rx(self, callback: Callable[[bytes], None]) -> None:
        """Register a callback for RX notifications."""
        self._rx_callbacks.append(callback)

    async def wait_for_rx(
        self, predicate: Callable[[bytes], bool], timeout: float = 30.0
    ) -> bytes:
        """Wait for an RX notification matching the predicate.

        Other notifications continue to flow normally (logged, other callbacks fire).
        Raises asyncio.TimeoutError if no match within timeout.
        """
        future: asyncio.Future[bytes] = asyncio.get_event_loop().create_future()

        def on_match(data: bytes) -> None:
            if not future.done() and predicate(data):
                future.set_result(data)

        self._rx_callbacks.append(on_match)
        try:
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            self._rx_callbacks.remove(on_match)

    def _handle_rx(self, _sender: int, data: bytearray) -> None:
        """Internal RX notification handler."""
        raw = bytes(data)
        self._rx_log.append(raw)
        if len(raw) >= 1 and raw[0] == RxNotification.POWER_STATUS:
            result = parse_charge_status(raw)
            if result:
                self.charge_status = result
        self._log(decode_rx(raw), "rx")
        for cb in list(self._rx_callbacks):
            try:
                cb(raw)
            except Exception as e:
                detail = str(e) or type(e).__name__
                self._log(f"RX callback failed: {detail}", "error")

    async def connect(self, timeout: float = 10.0) -> None:
        """Connect to the device and subscribe to RX notifications."""
        self._log(f"Connecting to {self._device}...", "info")
        self._client = BleakClient(self._device)
        await self._client.connect(timeout=timeout)
        self._log(f"Connected. MTU: {self._client.mtu_size}", "info")

        services = self._client.services
        self._log("Services:", "info")
        for service in services:
            self._log(f"  {service.uuid}: {service.description}", "info")
            for char in service.characteristics:
                props = ", ".join(char.properties)
                self._log(f"    {char.uuid}: {char.description} [{props}]", "info")

        await self._client.start_notify(RX_UUID, self._handle_rx)
        self._log(f"Subscribed to RX notifications ({RX_UUID})", "info")

        # Query firmware version to wake the device
        await self.send_and_wait(
            get_firmware_version(),
            predicate=lambda d: len(d) >= 1 and d[0] == RxNotification.FIRMWARE_VERSION,
        )

    async def disconnect(self) -> None:
        """Disconnect from the device."""
        if self._client and self._client.is_connected:
            await self._client.stop_notify(RX_UUID)
            await self._client.disconnect()
            self._log("Disconnected.", "info")
        self._client = None

    async def send(self, data: bytes) -> None:
        """Send a command to the TX characteristic."""
        if not self.is_connected:
            raise RuntimeError("Not connected")
        if self.model is not None and data:
            try:
                reason = command_availability(self.model, self.firmware_version, Command(data[0]))
            except ValueError:
                reason = None
            if reason:
                # Warn but still send — firmware behaviour is the final word,
                # and experimentation on unknown builds should stay possible.
                self._log(f"Warning: {reason} — sending anyway", "error")
        self._log(format_command(data), "tx")
        await self._client.write_gatt_char(TX_UUID, data, response=False)

    async def send_framed(self, packets: list[bytes]) -> None:
        """Send a sequence of framed protobuf packets to the TX characteristic."""
        for packet in packets:
            await self.send(packet)

    async def send_and_wait(
        self,
        data: bytes,
        timeout: float = 2.0,
        predicate: Callable[[bytes], bool] | None = None,
    ) -> bytes | None:
        """Send a command and wait for the first RX response that matches predicate."""
        if not self.is_connected:
            raise RuntimeError("Not connected")

        response: asyncio.Future[bytes] = asyncio.get_event_loop().create_future()

        def on_response(rx_data: bytes) -> None:
            if predicate is not None and not predicate(rx_data):
                return
            if not response.done():
                response.set_result(rx_data)

        self._rx_callbacks.append(on_response)
        try:
            await self.send(data)
            return await asyncio.wait_for(response, timeout=timeout)
        except asyncio.TimeoutError:
            try:
                cmd_name = Command(data[0]).name
            except (ValueError, IndexError):
                cmd_name = f"0x{data[0]:02X}" if data else "empty"
            self._log(f"(no response within timeout for {cmd_name})", "error")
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
            self._log(f"Battery read failed: {e}", "error")
            return None

    async def fetch_charge_status(self) -> tuple[int, ChargeStatus] | None:
        """Query charge status, store it, and return (percentage, ChargeStatus) or None."""
        if not self.is_connected:
            return None
        data = await self.send_and_wait(
            get_charge_status(),
            predicate=lambda d: len(d) >= 1 and d[0] == RxNotification.POWER_STATUS,
        )
        if data:
            result = parse_charge_status(data)
            if result:
                self.charge_status = result
            return result
        return None

    async def fetch_device_info(self) -> DeviceInfo | None:
        """Query device info from custom commands and standard GATT characteristics."""
        if not self.is_connected:
            return None

        info = DeviceInfo(last_updated=datetime.now().isoformat(timespec="seconds"))

        fw_data = await self.send_and_wait(
            get_firmware_version(),
            predicate=lambda d: len(d) >= 1 and d[0] == RxNotification.FIRMWARE_VERSION,
        )
        if fw_data:
            info.firmware_version = parse_firmware_version(fw_data)
            if info.firmware_version:
                self.firmware_version = FirmwareVersion.parse(info.firmware_version)

        hw_data = await self.send_and_wait(
            get_hardware_version(),
            predicate=lambda d: len(d) >= 1 and d[0] == RxNotification.HARDWARE_VERSION,
        )
        if hw_data:
            info.hardware_version = parse_hardware_version(hw_data)
            if self.model is None:
                detected = guess_model_from_hardware(hw_data)
                if detected is not None:
                    self.set_model(detected)

        id_data = await self.send_and_wait(
            get_device_id(),
            predicate=lambda d: len(d) >= 1 and d[0] == RxNotification.DEVICE_UNIQUE_IDENTIFIER,
        )
        if id_data:
            info.device_id = parse_device_id(id_data)

        mac_data = await self.send_and_wait(
            get_mac_address(),
            predicate=lambda d: len(d) >= 1 and d[0] == RxNotification.MAC_ADDRESS,
        )
        if mac_data:
            info.mac_address = parse_mac_address(mac_data)

        if self.model is None:
            guessed = guess_model_from_name(getattr(self._device, "name", None))
            if guessed is not None:
                self.set_model(guessed)

        return info

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *args):
        await self.disconnect()
