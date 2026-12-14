"""Tests for the Beeline protocol encoder."""

from src.ble import protocol as proto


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

    def test_battery_v3(self):
        # Live Moto 1 fw 4.3.773: device reports IDLE loop + BATTERY screen as
        # SCREEN_CHANGE 04 03 01 02; V2 value 4 means CLOCK in the V3 space.
        assert proto.set_screen_v3(proto.ScreenLoop.IDLE, proto.LoopScreen.BATTERY) == bytes([0x0D, 0x01, 0x02])

    def test_arrow_navigation_v3(self):
        # Live: [0D 04 05] renders arrow navigation on Moto 1 fw 4.3.773.
        assert proto.set_screen_v3(
            proto.ScreenLoop.ARROW_NAVIGATION, proto.LoopScreen.ARROW_NAVIGATION
        ) == bytes([0x0D, 0x04, 0x05])

    def test_v3_pair_maps_legacy_battery(self):
        assert proto.v3_screen_pair(proto.Screen.BATTERY_INFO) == (
            proto.ScreenLoop.IDLE, proto.LoopScreen.BATTERY,
        )

    def test_v3_pair_unmapped(self):
        assert proto.v3_screen_pair(proto.Screen.BACKLIGHT) is None

    def test_v3_default_loop_matches_apk_pairs(self):
        # APK as8: IDLE+HOME, NONE+CONFIRM_END_RIDE; w11 initial tracking screen.
        assert proto.v3_default_loop(proto.LoopScreen.HOME) == proto.ScreenLoop.IDLE
        assert proto.v3_default_loop(proto.LoopScreen.CONFIRM_END_RIDE) == proto.ScreenLoop.NONE
        assert proto.v3_default_loop(proto.LoopScreen.START_RIDE) == proto.ScreenLoop.IDLE
        assert proto.v3_default_loop(proto.LoopScreen.ELEVATION_OVERVIEW) == proto.ScreenLoop.MAP_NAVIGATION

    def test_v3_default_loop_covers_every_screen(self):
        missing = [s for s in proto.LoopScreen if s not in proto._V3_DEFAULT_LOOP]
        assert not missing


class TestParseScreen:
    def test_v3_native_name(self):
        from src.commands.parsers import parse_screen
        from src.types import LoopScreen

        assert parse_screen("home") is LoopScreen.HOME
        assert parse_screen("start-ride") is LoopScreen.START_RIDE

    def test_legacy_name_prefers_v2_enum(self):
        from src.commands.parsers import parse_screen
        from src.types import Screen

        assert parse_screen("speedometer") is Screen.SPEEDOMETER  # auto-mapped to V3 in cmd_screen

    def test_numeric_stays_legacy(self):
        from src.commands.parsers import parse_screen
        from src.types import Screen

        assert parse_screen("4") is Screen.BATTERY_INFO

    def test_unknown_lists_v3_names(self):
        from src.commands.parsers import parse_screen
        import pytest

        with pytest.raises(ValueError, match="home"):
            parse_screen("definitely-not-a-screen")

    def test_every_screen_mapped_or_known_exception(self):
        # BACKLIGHT is a command (SET_BACKLIGHT), CALIBRATION/UNKNOWN have no
        # x31 equivalent in APK 4.2.9196. Everything else must have a V3 pair.
        exceptions = {proto.Screen.BACKLIGHT, proto.Screen.CALIBRATION, proto.Screen.UNKNOWN}
        unmapped = {s for s in proto.Screen if proto.v3_screen_pair(s) is None}
        assert unmapped == exceptions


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

    def test_road_ref_truncated_to_10_chars(self):
        result = proto.set_junction_indicator(
            proto.Junction.TURN_LEFT, road_ref="ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        )
        assert result == bytes([0x1C, 0x10, 0x0B, 0x00]) + b"ABCDEFGHIJ"

    def test_road_ref_out_of_charset_dropped(self):
        # App charset: [A-Za-z0-9\s.,-:/\\()½¼¾]* — 'é' and '!' are dropped.
        result = proto.set_junction_indicator(proto.Junction.TURN_LEFT, road_ref="A!é1")
        assert result == bytes([0x1C, 0x10, 0x0B, 0x00]) + b"A1"

    def test_road_ref_fraction_chars_utf8(self):
        # ½ is in the device charset and encodes as 2 UTF-8 bytes.
        result = proto.set_junction_indicator(proto.Junction.TURN_LEFT, road_ref="A½")
        assert result == bytes([0x1C, 0x10, 0x0B, 0x00]) + "A½".encode("utf-8")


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


class TestSetMovingState:
    def test_moving_is_zero(self):
        # VERIFIED live on Moto 1 fw 4.3 (docs/assumptions.md L11): MOVING is 0.
        from src.types import MovingState
        assert proto.set_moving_state(MovingState.MOVING) == bytes([0x24, 0x00])
        assert proto.set_moving_state(MovingState.AUTO_PAUSED) == bytes([0x24, 0x01])
        assert proto.set_moving_state(MovingState.MANUALLY_PAUSED) == bytes([0x24, 0x02])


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
        # V3 4-byte: loop=IDLE(1), screen=BATTERY(2). The loop is always shown:
        # live Moto 1 reports IDLE/BATTERY as 04 03 01 02.
        result = proto.decode_rx(bytes([0x04, 0x03, 0x01, 0x02]))
        assert "SCREEN_CHANGE" in result
        assert "loop=IDLE" in result
        assert "screen=BATTERY" in result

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


class TestEncodeVarint:
    def test_zero(self):
        assert proto._encode_varint(0) == bytes([0x00])

    def test_one(self):
        assert proto._encode_varint(1) == bytes([0x01])

    def test_127(self):
        assert proto._encode_varint(127) == bytes([0x7F])

    def test_128(self):
        assert proto._encode_varint(128) == bytes([0x80, 0x01])

    def test_300(self):
        # 300 = 0b100101100 → varint: 0xAC 0x02
        assert proto._encode_varint(300) == bytes([0xAC, 0x02])

    def test_16384(self):
        # 16384 = 0x4000 → varint: 0x80 0x80 0x01
        assert proto._encode_varint(16384) == bytes([0x80, 0x80, 0x01])


class TestEncodeFieldVarint:
    def test_field1_value1(self):
        # field 1, wire type 0 → tag = 0x08, value 1 → 0x01
        assert proto._encode_field_varint(1, 1) == bytes([0x08, 0x01])

    def test_field2_value5(self):
        # field 2, wire type 0 → tag = 0x10, value 5 → 0x05
        assert proto._encode_field_varint(2, 5) == bytes([0x10, 0x05])


class TestEncodeFieldString:
    def test_simple(self):
        # field 3, wire type 2 → tag = 0x1A, length 4, "Home"
        result = proto._encode_field_string(3, "Home")
        assert result == bytes([0x1A, 0x04]) + b"Home"


class TestR9Header:
    def test_single_destination(self):
        # message_type=5 (Destination), transmission_type=0 (Single)
        assert proto._r9_header(5, 0) == 0x50

    def test_partial_start_feature(self):
        # message_type=1 (Feature), transmission_type=1 (PartialStart)
        assert proto._r9_header(1, 1) == 0x11

    def test_command_single(self):
        # message_type=2 (Command), transmission_type=0 (Single)
        assert proto._r9_header(2, 0) == 0x20


class TestFrameProtobuf:
    def test_single_packet(self):
        """Small payload fits in one packet (plus EOT)."""
        payload = bytes([0x08, 0x01])  # field 1 = 1
        packets = proto.frame_protobuf(
            proto.Command.SET_DESTINATIONS, 5, payload
        )
        assert len(packets) == 2  # data + EOT

        # First packet: [cmd=0x2B] [header=0x50 (dest/single)] [payload]
        assert packets[0] == bytes([0x2B, 0x50, 0x08, 0x01])

        # Second packet: EOT — [cmd=0x2B] [header=0x20 (command/single)] [command proto]
        assert packets[1][0] == 0x2B
        assert packets[1][1] == 0x20  # command message type, single

    def test_multi_packet_chunking(self):
        """Payload larger than 19 bytes gets chunked."""
        payload = bytes(range(40))  # 40 bytes → 3 chunks (19 + 19 + 2)
        packets = proto.frame_protobuf(
            proto.Command.SET_DESTINATIONS, 5, payload
        )
        # 3 data chunks + 1 EOT = 4 packets
        assert len(packets) == 4

        # Check transmission types in headers
        assert packets[0][1] == proto._r9_header(5, 1)  # PartialStart
        assert packets[1][1] == proto._r9_header(5, 2)  # PartialContinue
        assert packets[2][1] == proto._r9_header(5, 3)  # PartialComplete
        assert packets[3][1] == proto._r9_header(2, 0)  # EOT (Command/Single)

        # Verify chunk sizes: cmd(1) + header(1) + chunk
        assert len(packets[0]) == 2 + 19
        assert len(packets[1]) == 2 + 19
        assert len(packets[2]) == 2 + 2  # remaining 2 bytes

    def test_exact_chunk_boundary(self):
        """Payload exactly 19 bytes → single packet."""
        payload = bytes(19)
        packets = proto.frame_protobuf(
            proto.Command.SET_DESTINATIONS, 5, payload
        )
        assert len(packets) == 2  # single + EOT
        assert packets[0][1] == proto._r9_header(5, 0)  # Single

    def test_two_chunks(self):
        """Payload of 20 bytes → 2 chunks (19 + 1)."""
        payload = bytes(20)
        packets = proto.frame_protobuf(
            proto.Command.SET_DESTINATIONS, 5, payload
        )
        assert len(packets) == 3  # 2 data + EOT
        assert packets[0][1] == proto._r9_header(5, 1)  # PartialStart
        assert packets[1][1] == proto._r9_header(5, 3)  # PartialComplete (no Continue)


class TestSetDestinations:
    def test_single_destination(self):
        """Single destination encodes to a small protobuf, fits in one packet."""
        packets = proto.set_destinations([(1, 1, "Home")])
        assert len(packets) == 2  # data + EOT

        # First packet starts with SET_DESTINATIONS command byte
        assert packets[0][0] == 0x2B

        # Header should be Destination/Single
        assert packets[0][1] == 0x50

        # Decode the protobuf payload manually:
        # DestinationList { locations: [ DestinationItem { type=1, id=1, name="Home" } ] }
        # Inner: field1(varint 1) + field2(varint 1) + field3(string "Home")
        #   = 08 01 10 01 1A 04 "Home"
        # Outer: field1(bytes <inner>)
        #   = 0A <len> <inner>
        inner = bytes([0x08, 0x01, 0x10, 0x01, 0x1A, 0x04]) + b"Home"
        outer = bytes([0x0A, len(inner)]) + inner
        expected = bytes([0x2B, 0x50]) + outer
        assert packets[0] == expected

    def test_empty_list(self):
        """Empty destination list still sends EOT."""
        packets = proto.set_destinations([])
        assert len(packets) == 2  # empty data + EOT
        # Empty protobuf = 0 bytes payload
        assert packets[0] == bytes([0x2B, 0x50])  # cmd + header, no payload

    def test_multiple_destinations(self):
        """Multiple destinations encode into DestinationList, may need chunking."""
        packets = proto.set_destinations([
            (1, 1, "Home"),
            (1, 2, "Work"),
        ])
        # 22 bytes payload > 19 byte chunk limit → 2 data chunks + EOT
        assert len(packets) == 3
        assert packets[0][0] == 0x2B
        # First chunk is PartialStart, second is PartialComplete
        assert packets[0][1] == proto._r9_header(5, 1)
        assert packets[1][1] == proto._r9_header(5, 3)


class TestSetRouteProgress:
    """Encoding gate verified in APK 4.2.9196: builders `l2c` (determinate)
    and `ru3` (indeterminate) switch at `zj6.q` = firmware 4.2.0."""

    def test_legacy_firmware_uses_percent_byte(self):
        assert proto.set_route_progress(0.0) == bytes([0x1A, 0x00])
        assert proto.set_route_progress(0.5) == bytes([0x1A, 0x32])
        assert proto.set_route_progress(1.0) == bytes([0x1A, 0x64])

    def test_new_firmware_uses_12bit_progress_and_elevation(self):
        # 12-bit values: round(value * 4095), each a BE u16.
        assert proto.set_route_progress(0.5, wide=True) == bytes(
            [0x1A, 0x08, 0x00, 0x00, 0x00]
        )
        assert proto.set_route_progress(1.0, 0.5, wide=True) == bytes(
            [0x1A, 0x0F, 0xFF, 0x08, 0x00]
        )

    def test_out_of_range_clamps(self):
        assert proto.set_route_progress(-1.0, wide=True) == bytes(
            [0x1A, 0x00, 0x00, 0x00, 0x00]
        )
        assert proto.set_route_progress(2.0, 2.0, wide=True) == bytes(
            [0x1A, 0x0F, 0xFF, 0x0F, 0xFF]
        )


class TestSetRouteProgressIndeterminate:
    def test_legacy_two_byte_variant(self):
        assert proto.set_route_progress_indeterminate() == bytes([0x1A, 0xFF])

    def test_new_firmware_five_byte_variant(self):
        assert proto.set_route_progress_indeterminate(wide=True) == bytes(
            [0x1A, 0xFF, 0xFF, 0xFF, 0xFF]
        )


class TestSetNavigationScreen:
    def test_next_waypoint(self):
        assert proto.set_navigation_screen(proto.NavOverlay.NEXT_WAYPOINT) == bytes(
            [0x0D, 0x00, 0x02]
        )

    def test_distance(self):
        assert proto.set_navigation_screen(proto.NavOverlay.DISTANCE) == bytes(
            [0x0D, 0x00, 0x00]
        )

    def test_default_is_distance(self):
        assert proto.set_navigation_screen() == bytes([0x0D, 0x00, 0x00])


class TestParseRxResponses:
    def test_parse_firmware_version(self):
        data = bytes([0x01, 0x01, 0x00, 0x00, 0x03])
        result = proto.parse_firmware_version(data)
        assert result == "1.0.3"

    def test_parse_firmware_version_large_build(self):
        data = bytes([0x01, 0x03, 0x04, 0x01, 0x00])
        result = proto.parse_firmware_version(data)
        assert result == "3.4.256"

    def test_parse_firmware_version_short_data(self):
        assert proto.parse_firmware_version(bytes([0x01, 0x02])) is None

    def test_parse_hardware_version(self):
        data = bytes([0x02, 0x00, 0x7B, 0x04, 0x05])
        result = proto.parse_hardware_version(data)
        assert result == "product=123 rev=4 variant=5"

    def test_parse_hardware_version_no_variant(self):
        data = bytes([0x02, 0x00, 0x7B, 0x04])
        result = proto.parse_hardware_version(data)
        assert result == "product=123 rev=4 variant=0"

    def test_parse_hardware_version_short_data(self):
        assert proto.parse_hardware_version(bytes([0x02, 0x00])) is None

    def test_parse_device_id(self):
        data = bytes([0x03, 0xAA, 0xBB, 0xCC, 0xDD])
        result = proto.parse_device_id(data)
        assert result == "AABBCCDD"

    def test_parse_device_id_short_data(self):
        assert proto.parse_device_id(bytes([0x03, 0xAA])) is None

    def test_parse_mac_address(self):
        data = bytes([0x0A, 0x00, 0x1A, 0x2B, 0x3C, 0x4D, 0x5E])
        result = proto.parse_mac_address(data)
        # First byte gets top 2 bits set: 0x00 | 0xC0 = 0xC0
        assert result == "C0:1A:2B:3C:4D:5E"

    def test_parse_mac_address_short_data(self):
        assert proto.parse_mac_address(bytes([0x0A, 0x00])) is None
