"""Tests for BeelineConnection log callback."""

from src.connection import BeelineConnection
from src.protocol import decode_rx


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
