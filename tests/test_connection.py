"""Tests for BeelineConnection."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.ble.connection import BeelineConnection
from src.ble.models import BeelineModel, FirmwareVersion
from src.ble.protocol import decode_rx
from src.devices import DeviceInfo


class TestModelAwareness:
    def test_guess_model_from_name(self):
        from src.ble.connection import guess_model_from_name
        from src.ble.models import BeelineModel
        assert guess_model_from_name("Beeline Moto II") == BeelineModel.MOTO2
        assert guess_model_from_name("Beeline Moto") == BeelineModel.MOTO
        assert guess_model_from_name("Beeline Moto Metal") == BeelineModel.MOTO_METAL
        assert guess_model_from_name("Beeline Velo") == BeelineModel.VELO
        assert guess_model_from_name("Beeline Velo 2") == BeelineModel.VELO2
        assert guess_model_from_name(None) is None
        assert guess_model_from_name("Random Thing") is None

    def test_guess_model_from_hardware(self):
        """Live Moto 1 capture: HARDWARE_VERSION payload identifies product=2 = MOTO."""
        from src.ble.connection import guess_model_from_hardware
        from src.ble.models import BeelineModel

        assert guess_model_from_hardware(b"\x02\x00\x02\x02\x00") == BeelineModel.MOTO
        assert guess_model_from_hardware(b"\x02\x00\x09\x01\x00") == BeelineModel.MOTO2
        assert guess_model_from_hardware(b"\x02\x00\x64\x00\x00") == BeelineModel.BOSCH
        assert guess_model_from_hardware(b"\x02\x00\x07\x00\x00") is None  # no id 7
        assert guess_model_from_hardware(None) is None
        assert guess_model_from_hardware(b"\x02\x00") is None

    def test_capabilities_property(self):
        from src.ble.models import BeelineModel

        conn = BeelineConnection("fake-address")
        assert conn.capabilities is None
        conn.set_model(BeelineModel.MOTO)
        assert conn.capabilities is not None
        assert conn.capabilities.legacy_dfu_prefix == "MotoUp"

    @pytest.mark.asyncio
    async def test_send_warns_on_unsupported_command(self):
        """Setting a model and sending a command it lacks logs a warning but still writes."""
        conn = BeelineConnection("fake-address")
        logs = []
        conn._log = lambda msg, level="info": logs.append((msg, level))
        conn.set_model(BeelineModel.MOTO)
        conn.firmware_version = FirmwareVersion(4, 3, 0)
        conn._client = AsyncMock()
        conn._client.is_connected = True

        await conn.send(bytes([0x26]))  # SET_LED — Moto 1 has no LED

        msgs = [m for m, _ in logs]
        assert any("no LED" in m for m in msgs)
        conn._client.write_gatt_char.assert_awaited_once()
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


class TestScreenStateStatus:
    """The TUI status bar shows the device loop/screen from the first
    SCREEN_CHANGE push, without waiting for a manual screen change."""

    def test_widget_updates_from_first_rx(self):
        import asyncio
        from src.tui.app import BeelineApp

        async def scenario():
            app = BeelineApp()
            async with app.run_test() as pilot:
                app._handle_device_rx(bytes([0x04, 0x03, 0x01, 0x01]))
                await pilot.pause()
                assert app.query_one("#status-screen").render().plain.strip() == "loop=idle screen=home"
                app._handle_device_rx(bytes([0x04, 0x03, 0x01, 0x26]))
                await pilot.pause()
                assert app.query_one("#status-screen").render().plain.strip() == "loop=idle screen=start_ride"

        asyncio.run(scenario())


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
        async def mock_send_and_wait(data, timeout=2.0, predicate=None):
            return responses.get(data)
        conn.send_and_wait = mock_send_and_wait

        info = await conn.fetch_device_info()

        assert isinstance(info, DeviceInfo)
        assert info.firmware_version == "1.0.3"
        assert info.hardware_version == "product=123 rev=4 variant=5"
        assert info.device_id == "AABBCCDD"
        assert info.mac_address == "C0:1A:2B:3C:4D:5E"
        assert info.last_updated is not None

    @pytest.mark.asyncio
    async def test_handles_failed_reads_gracefully(self):
        """Fields that fail to read are None."""
        conn = BeelineConnection("fake-address")
        conn._client = MagicMock()
        conn._client.is_connected = True

        async def mock_send_and_wait(data, timeout=2.0, predicate=None):
            return None
        conn.send_and_wait = mock_send_and_wait

        info = await conn.fetch_device_info()

        assert isinstance(info, DeviceInfo)
        assert info.firmware_version is None
        assert info.last_updated is not None

    @pytest.mark.asyncio
    async def test_not_connected_returns_none(self):
        """Returns None if not connected."""
        conn = BeelineConnection("fake-address")
        result = await conn.fetch_device_info()
        assert result is None
