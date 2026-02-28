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
        # RX type 1 = FIRMWARE_VERSION, payload: major=1, minor=0, build=3
        result = proto.decode_rx(bytes([0x01, 0x01, 0x00, 0x00, 0x03]))
        assert "FIRMWARE_VERSION" in result
        assert "1.0.3" in result

    def test_empty(self):
        assert proto.decode_rx(b"") == "<empty>"

    def test_screen_change_legacy_format(self):
        # Legacy 3-byte: USER_TRIGGERED_EVENT=4, SCREEN_CHANGE=3, screen=1 (SPEEDOMETER)
        result = proto.decode_rx(bytes([0x04, 0x03, 0x01]))
        assert "SCREEN_CHANGE" in result
        assert "SPEEDOMETER" in result

    def test_screen_change_v3_format(self):
        # V3 4-byte: loop=IDLE(1), screen=BATTERY(2)
        result = proto.decode_rx(bytes([0x04, 0x03, 0x01, 0x02]))
        assert "SCREEN_CHANGE" in result
        assert "screen=BATTERY" in result
        assert "loop=" not in result  # IDLE is suppressed

    def test_screen_change_v3_non_idle_loop(self):
        # V3 4-byte: loop=TRACKING(3), screen=SPEEDOMETER(8)
        result = proto.decode_rx(bytes([0x04, 0x03, 0x03, 0x08]))
        assert "SCREEN_CHANGE" in result
        assert "screen=SPEEDOMETER" in result
        assert "loop=TRACKING" in result

    def test_button_press_legacy_format(self):
        # Legacy 4-byte: BUTTON_PRESS_SHORT=5, from=1 (SPEEDOMETER), to=2 (CLOCK)
        result = proto.decode_rx(bytes([0x04, 0x05, 0x01, 0x02]))
        assert "BUTTON_PRESS_SHORT" in result
        assert "from=SPEEDOMETER" in result
        assert "to=CLOCK" in result

    def test_button_press_v3_format(self):
        # V3 5-byte: loop=IDLE(1), screen=BATTERY(2), direction=4
        result = proto.decode_rx(bytes([0x04, 0x05, 0x01, 0x02, 0x04]))
        assert "BUTTON_PRESS_SHORT" in result
        assert "screen=BATTERY" in result
        assert "button=DOWN" in result

    def test_button_press_long_legacy(self):
        # Legacy 4-byte: BUTTON_PRESS_LONG=6, from=0 (NAVIGATION), to=5 (RIDE_SUMMARY)
        result = proto.decode_rx(bytes([0x04, 0x06, 0x00, 0x05]))
        assert "BUTTON_PRESS_LONG" in result
        assert "from=NAVIGATION" in result
        assert "to=RIDE_SUMMARY" in result

    def test_button_press_unknown_screen(self):
        # Unknown screen value falls back to number (legacy format)
        result = proto.decode_rx(bytes([0x04, 0x05, 0x01, 0xFF]))
        assert "from=SPEEDOMETER" in result
        assert "to=255" in result

    def test_screen_change_unknown_screen(self):
        # Unknown screen value falls back to number (legacy format)
        result = proto.decode_rx(bytes([0x04, 0x03, 0xFF]))
        assert "SCREEN_CHANGE" in result
        assert "255" in result

    def test_notification_screen_change_resolves(self):
        # NOTIFICATION_SCREEN_CHANGE=9, type=RECONNECTED(9), reason=DISMISSED_DUE_TO_TIMEOUT(2)
        result = proto.decode_rx(bytes([0x04, 0x09, 0x09, 0x02]))
        assert "NOTIFICATION_SCREEN_CHANGE" in result
        assert "RECONNECTED" in result
        assert "DISMISSED_DUE_TO_TIMEOUT" in result
