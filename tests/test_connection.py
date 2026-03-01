"""Tests for BeelineConnection."""

import asyncio
from unittest.mock import MagicMock

import pytest

from src.ble.connection import BeelineConnection
from src.ble.protocol import decode_rx
from src.devices import DeviceInfo


class TestLogCallback:
    def test_rx_handler_uses_callback(self):
        """_handle_rx should call log_callback with level='rx'."""
        logs = []
        conn = BeelineConnection(
            "fake-address",
            log_callback=lambda msg, level="info": logs.append((msg, level)),
        )
        conn._handle_rx(0, bytearray(b"\x01\x03\x04\x00\x01"))

        assert len(logs) == 1
        msg, level = logs[0]
        assert level == "rx"
        assert msg == decode_rx(b"\x01\x03\x04\x00\x01")

    def test_default_callback_prints(self, capsys):
        """Without log_callback, _handle_rx prints to stdout."""
        conn = BeelineConnection("fake-address")
        conn._handle_rx(0, bytearray(b"\x01\x03\x04\x00\x01"))

        captured = capsys.readouterr()
        assert decode_rx(b"\x01\x03\x04\x00\x01") in captured.out


class TestAddressProperty:
    def test_address_from_string(self):
        conn = BeelineConnection("AA:BB:CC:DD:EE:FF")
        assert conn.address == "AA:BB:CC:DD:EE:FF"

    def test_address_from_ble_device(self):
        """BLEDevice has an .address attribute; connection should expose it."""
        class FakeDevice:
            address = "11:22:33:44:55:66"
        conn = BeelineConnection(FakeDevice())
        assert conn.address == "11:22:33:44:55:66"


class TestWaitForRx:
    @pytest.mark.asyncio
    async def test_resolves_on_matching_notification(self):
        """wait_for_rx resolves when predicate matches."""
        conn = BeelineConnection("fake-address")

        async def deliver():
            await asyncio.sleep(0.01)
            conn._handle_rx(0, bytearray(b"\x04\x04"))

        asyncio.get_event_loop().call_soon(lambda: asyncio.ensure_future(deliver()))
        result = await conn.wait_for_rx(lambda d: d[:2] == bytes([0x04, 0x04]), timeout=1.0)
        assert result == b"\x04\x04"

    @pytest.mark.asyncio
    async def test_ignores_non_matching_notifications(self):
        """wait_for_rx ignores notifications that don't match the predicate."""
        conn = BeelineConnection("fake-address")

        async def deliver():
            await asyncio.sleep(0.01)
            conn._handle_rx(0, bytearray(b"\x01\x02\x03"))  # non-match
            await asyncio.sleep(0.01)
            conn._handle_rx(0, bytearray(b"\x04\x04"))  # match

        asyncio.get_event_loop().call_soon(lambda: asyncio.ensure_future(deliver()))
        result = await conn.wait_for_rx(lambda d: d[:2] == bytes([0x04, 0x04]), timeout=1.0)
        assert result == b"\x04\x04"

    @pytest.mark.asyncio
    async def test_timeout_raises(self):
        """wait_for_rx raises TimeoutError when no match within timeout."""
        conn = BeelineConnection("fake-address")
        with pytest.raises(asyncio.TimeoutError):
            await conn.wait_for_rx(lambda d: False, timeout=0.05)

    @pytest.mark.asyncio
    async def test_cleans_up_callback_on_success(self):
        """Callback is removed from _rx_callbacks after match."""
        conn = BeelineConnection("fake-address")
        initial_count = len(conn._rx_callbacks)

        async def deliver():
            await asyncio.sleep(0.01)
            conn._handle_rx(0, bytearray(b"\x04\x04"))

        asyncio.get_event_loop().call_soon(lambda: asyncio.ensure_future(deliver()))
        await conn.wait_for_rx(lambda d: d[:2] == bytes([0x04, 0x04]), timeout=1.0)
        assert len(conn._rx_callbacks) == initial_count

    @pytest.mark.asyncio
    async def test_cleans_up_callback_on_timeout(self):
        """Callback is removed from _rx_callbacks after timeout."""
        conn = BeelineConnection("fake-address")
        initial_count = len(conn._rx_callbacks)
        with pytest.raises(asyncio.TimeoutError):
            await conn.wait_for_rx(lambda d: False, timeout=0.05)
        assert len(conn._rx_callbacks) == initial_count


class TestFetchDeviceInfo:
    @pytest.mark.asyncio
    async def test_parses_custom_command_responses(self):
        """fetch_device_info sends commands and parses RX responses."""
        conn = BeelineConnection("fake-address")
        conn._client = MagicMock()
        conn._client.is_connected = True

        responses = {
            b"\x01": bytes([0x01, 0x01, 0x00, 0x00, 0x03]),  # firmware 1.0.3
            b"\x02": bytes([0x02, 0x00, 0x7B, 0x04, 0x05]),  # hw product=123 rev=4 variant=5
            b"\x03": bytes([0x03, 0xAA, 0xBB, 0xCC, 0xDD]),  # device id
            b"\x18": bytes([0x0A, 0x00, 0x1A, 0x2B, 0x3C, 0x4D, 0x5E]),  # mac
        }
        async def mock_send_and_wait(data, timeout=2.0):
            return responses.get(data)
        conn.send_and_wait = mock_send_and_wait

        gatt_reads = {
            "00002A24-0000-1000-8000-00805F9B34FB": b"Moto II",
            "00002A25-0000-1000-8000-00805F9B34FB": b"12345678",
            "00002A26-0000-1000-8000-00805F9B34FB": b"1.0",
            "00002A27-0000-1000-8000-00805F9B34FB": b"4",
            "00002A29-0000-1000-8000-00805F9B34FB": b"Beeline",
        }
        async def mock_read_gatt_char(uuid):
            return gatt_reads.get(uuid, b"")
        conn._client.read_gatt_char = mock_read_gatt_char

        info = await conn.fetch_device_info()

        assert isinstance(info, DeviceInfo)
        assert info.firmware_version == "1.0.3"
        assert info.hardware_version == "product=123 rev=4 variant=5"
        assert info.device_id == "AABBCCDD"
        assert info.mac_address == "C0:1A:2B:3C:4D:5E"
        assert info.model_number == "Moto II"
        assert info.serial_number == "12345678"
        assert info.firmware_revision == "1.0"
        assert info.hardware_revision == "4"
        assert info.manufacturer_name == "Beeline"
        assert info.last_updated is not None

    @pytest.mark.asyncio
    async def test_handles_failed_reads_gracefully(self):
        """Fields that fail to read are None."""
        conn = BeelineConnection("fake-address")
        conn._client = MagicMock()
        conn._client.is_connected = True

        async def mock_send_and_wait(data, timeout=2.0):
            return None
        conn.send_and_wait = mock_send_and_wait

        async def mock_read_gatt_char(uuid):
            raise Exception("not found")
        conn._client.read_gatt_char = mock_read_gatt_char

        info = await conn.fetch_device_info()

        assert isinstance(info, DeviceInfo)
        assert info.firmware_version is None
        assert info.model_number is None
        assert info.last_updated is not None

    @pytest.mark.asyncio
    async def test_not_connected_returns_none(self):
        """Returns None if not connected."""
        conn = BeelineConnection("fake-address")
        result = await conn.fetch_device_info()
        assert result is None
