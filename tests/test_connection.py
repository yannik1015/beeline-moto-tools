"""Tests for BeelineConnection."""

import asyncio

import pytest

from src.ble.connection import BeelineConnection
from src.ble.protocol import decode_rx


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
