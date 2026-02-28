"""Tests for the Beeline protocol encoder."""

from src import protocol as proto


class TestSetBearing:
    def test_zero(self):
        assert proto.set_bearing(0) == bytes([0x09, 0x00, 0x00])

    def test_180(self):
        assert proto.set_bearing(180) == bytes([0x09, 0x00, 0xB4])

    def test_360(self):
        assert proto.set_bearing(360) == bytes([0x09, 0x01, 0x68])

    def test_negative(self):
        # -1 in int16 big-endian = FF FF
        assert proto.set_bearing(-1) == bytes([0x09, 0xFF, 0xFF])

    def test_rounds(self):
        # 180.7 rounds to 181
        assert proto.set_bearing(180.7) == bytes([0x09, 0x00, 0xB5])


class TestSetDistance:
    def test_zero(self):
        assert proto.set_distance(0) == bytes([0x08, 0x00, 0x00, 0x00, 0x00])

    def test_1500(self):
        # 1500 = 0x000005DC
        assert proto.set_distance(1500) == bytes([0x08, 0x00, 0x00, 0x05, 0xDC])

    def test_large(self):
        # 100000 = 0x000186A0
        assert proto.set_distance(100000) == bytes([0x08, 0x00, 0x01, 0x86, 0xA0])


class TestSetSpeed:
    def test_zero(self):
        assert proto.set_speed(0) == bytes([0x0A, 0x00, 0x00, 0x00, 0x00])

    def test_45_5(self):
        # 45.5 * 100 = 4550 = 0x000011C6
        assert proto.set_speed(45.5) == bytes([0x0A, 0x00, 0x00, 0x11, 0xC6])

    def test_integer(self):
        # 100 * 100 = 10000 = 0x00002710
        assert proto.set_speed(100) == bytes([0x0A, 0x00, 0x00, 0x27, 0x10])


class TestSetBacklight:
    def test_on(self):
        assert proto.set_backlight(True) == bytes([0x0B, 0x01])

    def test_off(self):
        assert proto.set_backlight(False) == bytes([0x0B, 0x00])


class TestSetScreen:
    def test_navigation(self):
        assert proto.set_screen(proto.Screen.NAVIGATION) == bytes([0x0D, 0x00])

    def test_speedometer(self):
        assert proto.set_screen(proto.Screen.SPEEDOMETER) == bytes([0x0D, 0x01])

    def test_clock(self):
        assert proto.set_screen(proto.Screen.CLOCK) == bytes([0x0D, 0x02])

    def test_navigation_map(self):
        assert proto.set_screen(proto.Screen.NAVIGATION_MAP) == bytes([0x0D, 0x23])


class TestSetRouteStatus:
    def test_on_route(self):
        assert proto.set_route_status(proto.RouteStatus.ON_ROUTE) == bytes([0x1B, 0x00])

    def test_off_route(self):
        assert proto.set_route_status(proto.RouteStatus.OFF_ROUTE_REROUTING) == bytes([0x1B, 0x02])


class TestSetJunctionIndicator:
    def test_no_junction(self):
        result = proto.set_junction_indicator(proto.Junction.NO_JUNCTION)
        assert result == bytes([0x1C, 0x00, 0x00, 0x00])

    def test_turn_left(self):
        # TURN_LEFT = 0x100B, big-endian
        result = proto.set_junction_indicator(proto.Junction.TURN_LEFT)
        assert result == bytes([0x1C, 0x10, 0x0B, 0x00])

    def test_turn_right_with_exit(self):
        result = proto.set_junction_indicator(proto.Junction.TURN_RIGHT, exit_number=2)
        assert result == bytes([0x1C, 0x10, 0x0C, 0x02])

    def test_with_road_ref(self):
        result = proto.set_junction_indicator(proto.Junction.STRAIGHT, road_ref="A1")
        assert result == bytes([0x1C, 0x10, 0x11, 0x00]) + b"A1"


class TestSetEta:
    def test_set(self):
        assert proto.set_eta(14, 30) == bytes([0x21, 0x0E, 0x1E])

    def test_clear(self):
        assert proto.clear_eta() == bytes([0x21, 0x00, 0xFF])


class TestPlayBeeps:
    def test_default(self):
        assert proto.play_beeps() == bytes([0x23, 0x01, 0x32, 0x32])

    def test_custom(self):
        assert proto.play_beeps(3, 100, 200) == bytes([0x23, 0x03, 0x64, 0xC8])


class TestSetRideStatus:
    def test_start(self):
        # Timestamp 1709136000 = 0x65DF5880
        result = proto.set_ride_status(1709136000)
        assert result == bytes([0x16, 0x65, 0xDF, 0x58, 0x80])

    def test_end(self):
        assert proto.set_ride_status(0) == bytes([0x16, 0x00, 0x00, 0x00, 0x00])


class TestGetCommands:
    def test_firmware(self):
        assert proto.get_firmware_version() == bytes([0x01])

    def test_hardware(self):
        assert proto.get_hardware_version() == bytes([0x02])

    def test_device_id(self):
        assert proto.get_device_id() == bytes([0x03])

    def test_charge(self):
        assert proto.get_charge_status() == bytes([0x04])

    def test_mac(self):
        assert proto.get_mac_address() == bytes([0x18])

    def test_reboot(self):
        assert proto.reboot() == bytes([0x05])


class TestFormatCommand:
    def test_simple(self):
        result = proto.format_command(bytes([0x09, 0x00, 0xB4]))
        assert "SET_BEARING" in result
        assert "09 00 B4" in result

    def test_unknown(self):
        result = proto.format_command(bytes([0xFE]))
        assert "UNKNOWN" in result

    def test_empty(self):
        assert proto.format_command(b"") == "<empty>"


class TestDecodeRx:
    def test_firmware_response(self):
        result = proto.decode_rx(bytes([0x01]) + b"1.2.3")
        assert "GET_FIRMWARE_VERSION" in result
        assert "1.2.3" in result

    def test_empty(self):
        assert proto.decode_rx(b"") == "<empty>"
