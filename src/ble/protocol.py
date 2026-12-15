"""Beeline Moto II BLE protocol encoder/decoder.

Encodes commands into byte arrays ready to write to the BLE TX characteristic.
All multi-byte integers use big-endian (network) byte order.
"""

import enum
import re
import struct

from ..types import (
    Button,
    ChargeStatus,
    DismissReason,
    Junction,
    LoopScreen,
    MovingState,
    NavOverlay,
    NotificationType,
    OrientationState,
    PhoneAppStatus,
    RouteStatus,
    RxNotification,
    Screen,
    ScreenLoop,
    UserEvent,
)


# GATT UUIDs
SERVICE_UUID = "C5D70001-C45D-4F12-8693-7EF838E96446"
TX_UUID = "C5D70002-C45D-4F12-8693-7EF838E96446"  # Phone → Device (write)
RX_UUID = "C5D70003-C45D-4F12-8693-7EF838E96446"  # Device → Phone (notify)
BATTERY_UUID = "00002A19-0000-1000-8000-00805F9B34FB"


class Command(enum.IntEnum):
    RESERVED = 0
    GET_FIRMWARE_VERSION = 1
    GET_HARDWARE_VERSION = 2
    GET_DEVICE_UNIQUE_IDENTIFIER = 3
    GET_CHARGE_STATUS = 4
    REBOOT = 5
    SET_GEO_MAGNETICS = 6
    SET_SETTING = 7
    SET_DISTANCE = 8
    SET_BEARING = 9
    SET_SPEED = 10
    SET_BACKLIGHT = 11
    SET_PHONE_BATTERY_LEVEL = 12
    SET_SCREEN = 13
    SET_NAVIGATION_OVERLAY = 14
    FORCE_CALIBRATION = 15
    GET_CALIBRATION_OFFSET = 16
    SET_CALIBRATION_OFFSET = 17
    SET_GPS_BEARING = 18
    SET_WAYPOINT_INFO = 19
    SET_CURRENT_RIDE_STATS = 20
    SET_TOTAL_STATS = 21
    SET_RIDE_STATUS = 22
    GET_GYRO_CALIBRATION_STATUS = 23
    GET_MAC_ADDRESS = 24
    SET_ANTICIPATION_BEARING = 25
    SET_ROUTE_PROGRESS = 26
    SET_ROUTE_STATUS = 27
    SET_JUNCTION_INDICATOR = 28
    SET_NOTIFICATION_SCREEN = 29
    SET_DISTANCE_TO_DESTINATION = 30
    SET_POLYLINE = 31
    SET_END_RIDE_BUTTON = 32
    SET_ETA = 33
    SET_TIME_REMAINING = 34
    PLAY_BEEPS = 35
    SET_MOVING_STATE = 36
    SET_SPEED_LIMIT = 37
    SET_LED = 38
    GET_RIDE_MEAN_PWM = 39
    SET_PHONE_APP_STATUS = 40
    SET_ELEVATION_DATA = 41
    SET_CLIMB_STATE = 42
    SET_DESTINATIONS = 43


# ---------------------------------------------------------------------------
# Protobuf encoding helpers (manual, no protobuf package required)
# ---------------------------------------------------------------------------

def _encode_varint(value: int) -> bytes:
    """Encode an unsigned integer as a protobuf varint."""
    if value < 0:
        raise ValueError("varint must be non-negative")
    parts = []
    while value > 0x7F:
        parts.append((value & 0x7F) | 0x80)
        value >>= 7
    parts.append(value & 0x7F)
    return bytes(parts)


def _encode_sint32(value: int) -> bytes:
    """Encode a signed int32 using zigzag encoding, then varint."""
    zigzag = (value << 1) ^ (value >> 31)
    return _encode_varint(zigzag & 0xFFFFFFFF)


def _encode_field_varint(field_number: int, value: int) -> bytes:
    """Encode a varint protobuf field (wire type 0)."""
    tag = (field_number << 3) | 0  # wire type 0 = varint
    return _encode_varint(tag) + _encode_varint(value)


def _encode_field_bytes(field_number: int, data: bytes) -> bytes:
    """Encode a length-delimited protobuf field (wire type 2)."""
    tag = (field_number << 3) | 2  # wire type 2 = length-delimited
    return _encode_varint(tag) + _encode_varint(len(data)) + data


def _encode_field_string(field_number: int, text: str) -> bytes:
    """Encode a string protobuf field (wire type 2, UTF-8)."""
    return _encode_field_bytes(field_number, text.encode("utf-8"))


# ---------------------------------------------------------------------------
# Protobuf framing layer (r9 chunking for SET_POLYLINE / SET_DESTINATIONS)
# ---------------------------------------------------------------------------

PROTO_CHUNK_SIZE = 19  # BLE MTU 23 - 3 ATT overhead - 1 header byte


class _TransmissionType(enum.IntEnum):
    SINGLE = 0
    PARTIAL_START = 1
    PARTIAL_CONTINUE = 2
    PARTIAL_COMPLETE = 3


class _MessageType(enum.IntEnum):
    MAP = 0
    FEATURE = 1
    COMMAND = 2
    ELEVATION_OVERVIEW = 3
    CLIMB_OVERVIEW = 4
    DESTINATION = 5


def _r9_header(message_type: int, transmission_type: int) -> int:
    """Build the r9 header byte: (message_type << 4) | transmission_type."""
    return ((message_type & 0x0F) << 4) | (transmission_type & 0x0F)


def _end_of_transmission_proto() -> bytes:
    """Encode a Command { type = END_OF_TRANSMISSION (1) } protobuf message."""
    return _encode_field_varint(1, 1)


def frame_protobuf(
    command: Command,
    message_type: int,
    proto_bytes: bytes,
) -> list[bytes]:
    """Frame a protobuf payload into BLE write packets.

    Returns a list of byte arrays, each ready to write to the TX characteristic.
    The final entry is an END_OF_TRANSMISSION Command message.
    """
    cmd_byte = int(command)
    packets: list[bytes] = []

    if len(proto_bytes) <= PROTO_CHUNK_SIZE:
        header = _r9_header(message_type, _TransmissionType.SINGLE)
        packets.append(bytes([cmd_byte, header]) + proto_bytes)
    else:
        chunks = [
            proto_bytes[i : i + PROTO_CHUNK_SIZE]
            for i in range(0, len(proto_bytes), PROTO_CHUNK_SIZE)
        ]
        for idx, chunk in enumerate(chunks):
            if idx == 0:
                tt = _TransmissionType.PARTIAL_START
            elif idx == len(chunks) - 1:
                tt = _TransmissionType.PARTIAL_COMPLETE
            else:
                tt = _TransmissionType.PARTIAL_CONTINUE
            header = _r9_header(message_type, tt)
            packets.append(bytes([cmd_byte, header]) + chunk)

    # END_OF_TRANSMISSION
    eot_payload = _end_of_transmission_proto()
    eot_header = _r9_header(_MessageType.COMMAND, _TransmissionType.SINGLE)
    packets.append(bytes([cmd_byte, eot_header]) + eot_payload)

    return packets


# ---------------------------------------------------------------------------
# SET_DESTINATIONS (0x2B) — protobuf DestinationList
# ---------------------------------------------------------------------------

def _encode_destination_item(type_: int, id_: int, name: str) -> bytes:
    """Encode a DestinationItem protobuf message."""
    data = b""
    if type_ != 0:
        data += _encode_field_varint(1, type_)
    if id_ != 0:
        data += _encode_field_varint(2, id_)
    if name:
        data += _encode_field_string(3, name)
    return data


def _encode_destination_list(destinations: list[tuple[int, int, str]]) -> bytes:
    """Encode a DestinationList protobuf message.

    Each destination is (type, id, name) where type: 0=None, 1=Location, 2=Route.
    """
    data = b""
    for type_, id_, name in destinations:
        item = _encode_destination_item(type_, id_, name)
        data += _encode_field_bytes(1, item)  # field 1 = repeated locations
    return data


def set_destinations(destinations: list[tuple[int, int, str]]) -> list[bytes]:
    """Build framed BLE packets for SET_DESTINATIONS.

    Args:
        destinations: list of (type, id, name) tuples.
            type: 0=None, 1=Location, 2=Route
            id: destination identifier
            name: display name

    Returns:
        List of byte arrays to write sequentially to the TX characteristic.
    """
    proto_bytes = _encode_destination_list(destinations)
    return frame_protobuf(
        Command.SET_DESTINATIONS,
        _MessageType.DESTINATION,
        proto_bytes,
    )


def _int16_be(value: int) -> bytes:
    return struct.pack(">h", value)


def _uint16_be(value: int) -> bytes:
    return struct.pack(">H", value)


def _int32_be(value: int) -> bytes:
    return struct.pack(">i", value)


def _uint32_be(value: int) -> bytes:
    return struct.pack(">I", value)


def _int32_le(value: int) -> bytes:
    return struct.pack("<i", value)


def _uint32_le(value: int) -> bytes:
    return struct.pack("<I", value)


def set_bearing(degrees: float) -> bytes:
    """Set compass bearing in degrees (0-360)."""
    value = max(-32768, min(32767, round(degrees)))
    return bytes([Command.SET_BEARING]) + _int16_be(value)


def set_distance(meters: float) -> bytes:
    """Set distance in meters."""
    value = max(-2147483648, min(2147483647, round(meters)))
    return bytes([Command.SET_DISTANCE]) + _int32_be(value)


def set_speed(speed: float) -> bytes:
    """Set speed (value is multiplied by 100 for fixed-point encoding)."""
    value = max(-2147483648, min(2147483647, round(speed * 100.0)))
    return bytes([Command.SET_SPEED]) + _int32_be(value)


def set_speed_limit(speed: float) -> bytes:
    """Set speed limit (same encoding as set_speed)."""
    value = max(-2147483648, min(2147483647, round(speed * 100.0)))
    return bytes([Command.SET_SPEED_LIMIT]) + _int32_be(value)


def set_backlight(on: bool) -> bytes:
    """Turn backlight on or off."""
    return bytes([Command.SET_BACKLIGHT, 0x01 if on else 0x00])


def set_screen(screen: Screen) -> bytes:
    """Set the active screen (V2 simple format)."""
    return bytes([Command.SET_SCREEN, int(screen)])


def set_screen_v3(loop: ScreenLoop, screen: LoopScreen) -> bytes:
    """Set the active screen (V3 format with loop type)."""
    return bytes([Command.SET_SCREEN, int(loop), int(screen)])


#: Legacy V2 screen ids mapped to V3 (loop, screen) pairs, for firmware that
#: only accepts the V3 frame (see models.supports_v3_screens). Loop/screen wire
#: values are the firmware v31/x31 enums. Loop choice: idle/disconnected
#: screens follow their legacy name; ride screens use TRACKING; nav screens
#: ARROW_NAVIGATION; settings screens SETTING; screen-only transitions
#: (align, confirm, go back) use NONE = "keep the current loop" — the pairing
#: the app itself sends (APK 4.2.9196 as8: NONE+CONFIRM_END_RIDE,
#: NONE+ORIENTATION_ALIGNMENT, NONE+PREVIOUS_SCREEN, IDLE+HOME).
#: Only screens verified/mapped are listed; BACKLIGHT (use SET_BACKLIGHT),
#: CALIBRATION and UNKNOWN have no V3 equivalent in the 4.2.9196 x31 enum.
_V2_TO_V3_SCREEN: dict[Screen, tuple[ScreenLoop, LoopScreen]] = {
    Screen.NAVIGATION: (ScreenLoop.ARROW_NAVIGATION, LoopScreen.ARROW_NAVIGATION),
    Screen.SPEEDOMETER: (ScreenLoop.TRACKING, LoopScreen.SPEEDOMETER),
    Screen.CLOCK: (ScreenLoop.IDLE, LoopScreen.CLOCK),
    Screen.BATTERY_INFO: (ScreenLoop.IDLE, LoopScreen.BATTERY),
    Screen.RIDE_SUMMARY: (ScreenLoop.TRACKING, LoopScreen.RIDE_SUMMARY),
    Screen.END_RIDE_CONFIRMATION: (ScreenLoop.NONE, LoopScreen.CONFIRM_END_RIDE),
    Screen.WHERE_TO: (ScreenLoop.IDLE, LoopScreen.START_RIDE_LIST),  # start-ride menu is IDLE loop (live)
    Screen.PAIRING_DETAILS: (ScreenLoop.SETTING, LoopScreen.SETTINGS_PAIRED_WITH),
    Screen.UNPAIR_CONFIRMATION: (ScreenLoop.SETTING, LoopScreen.SETTINGS_UNPAIR_CONFIRMATION),
    Screen.CLOCK_DISCONNECTED: (ScreenLoop.IDLE_DISCONNECTED, LoopScreen.CLOCK),
    Screen.COMPASS_NORTH_DISCONNECTED: (ScreenLoop.IDLE_DISCONNECTED, LoopScreen.ORIENTATION_ALIGNMENT),
    Screen.BATTERY_INFO_DISCONNECTED: (ScreenLoop.IDLE_DISCONNECTED, LoopScreen.BATTERY),
    Screen.UNPAIR_DISCONNECTED: (ScreenLoop.SETTING, LoopScreen.SETTINGS_UNPAIR),
    Screen.UNPAIR_CONFIRMATION_DISCONNECTED: (ScreenLoop.SETTING, LoopScreen.SETTINGS_UNPAIR_CONFIRMATION),
    Screen.BATTERY_INFO_AWAITING_DESTINATION: (ScreenLoop.IDLE, LoopScreen.BATTERY),
    Screen.HW_TEST: (ScreenLoop.TEST, LoopScreen.NONE),
    Screen.HW_TEST_COMPLETE: (ScreenLoop.TEST, LoopScreen.NONE),
    Screen.CURRENT_STATS: (ScreenLoop.TRACKING, LoopScreen.DISTANCE_STATISTICS),
    Screen.SETTINGS_CALIBRATE: (ScreenLoop.SETTING, LoopScreen.ENTERING_SETTINGS_MENU),
    Screen.SETTINGS_UNPAIR: (ScreenLoop.SETTING, LoopScreen.SETTINGS_UNPAIR),
    Screen.SETTINGS_ABOUT: (ScreenLoop.SETTING, LoopScreen.SETTINGS_ABOUT),
    Screen.SETTINGS_EXIT: (ScreenLoop.SETTING, LoopScreen.SETTINGS_EXIT),
    Screen.SETTINGS_FIRMWARE_VERSION: (ScreenLoop.SETTING, LoopScreen.SETTINGS_FIRMWARE_VERSION),
    Screen.SETTINGS_ENTRY: (ScreenLoop.SETTING, LoopScreen.ENTERING_SETTINGS_MENU),
    Screen.SETTINGS_ENTRY_RIDING: (ScreenLoop.SETTING, LoopScreen.ENTERING_SETTINGS_MENU),
    Screen.SETTINGS_ENTRY_IDLE: (ScreenLoop.SETTING, LoopScreen.ENTERING_SETTINGS_MENU),
    Screen.SETTINGS_ENTRY_DISCONNECTED: (ScreenLoop.SETTING, LoopScreen.ENTERING_SETTINGS_MENU),
    Screen.NAVIGATION_ALIGNMENT: (ScreenLoop.NONE, LoopScreen.ORIENTATION_ALIGNMENT),
    Screen.REROUTING_ERROR: (ScreenLoop.ARROW_NAVIGATION, LoopScreen.REROUTE_ERROR),
    Screen.RIDE_STATS_DISTANCE: (ScreenLoop.TRACKING, LoopScreen.DISTANCE_STATISTICS),
    Screen.RIDE_STATS_TIME: (ScreenLoop.TRACKING, LoopScreen.TIME_STATISTICS),
    Screen.SETTINGS_REG_INFO: (ScreenLoop.SETTING, LoopScreen.SETTINGS_LEGAL),
    Screen.BRIGHTNESS: (ScreenLoop.SETTING, LoopScreen.ADJUST_BRIGHTNESS),
    # Moto 1 (classic generation) has no map/polyline UI; only Velo2/Moto II/Bosch.
    Screen.NAVIGATION_MAP: (ScreenLoop.MAP_NAVIGATION, LoopScreen.MAP_NAVIGATION),
    Screen.RETURN_TO_LAST_SCREEN: (ScreenLoop.NONE, LoopScreen.PREVIOUS_SCREEN),
    Screen.RIDE_BRIGHTNESS_ADJUST: (ScreenLoop.SETTING, LoopScreen.ADJUST_BRIGHTNESS),
    Screen.RIDE_JOURNEY_INFO: (ScreenLoop.TRACKING, LoopScreen.JOURNEY_INFORMATION),
    Screen.RIDE_MANUAL_PAUSE: (ScreenLoop.TRACKING, LoopScreen.MANUAL_PAUSE),
}


def v3_screen_pair(screen: Screen) -> tuple[ScreenLoop, LoopScreen] | None:
    """V3 (loop, screen) pair for a legacy V2 screen id, or None if unmapped."""
    return _V2_TO_V3_SCREEN.get(screen)


#: Default loop for V3-native screen names that have no legacy V2 counterpart
#: (home, start_ride, …). Same loop-inference rules as _V2_TO_V3_SCREEN.
_V3_DEFAULT_LOOP: dict[LoopScreen, ScreenLoop] = {
    LoopScreen.NONE: ScreenLoop.NONE,
    LoopScreen.HOME: ScreenLoop.IDLE,  # APK as8:527 sends IDLE+HOME
    LoopScreen.BATTERY: ScreenLoop.IDLE,  # live RX 04 03 01 02 = IDLE/BATTERY
    LoopScreen.ENTERING_SETTINGS_MENU: ScreenLoop.SETTING,
    LoopScreen.CLOCK: ScreenLoop.IDLE,
    LoopScreen.ARROW_NAVIGATION: ScreenLoop.ARROW_NAVIGATION,
    LoopScreen.MAP_NAVIGATION: ScreenLoop.MAP_NAVIGATION,
    LoopScreen.JOURNEY_INFORMATION: ScreenLoop.TRACKING,
    LoopScreen.SPEEDOMETER: ScreenLoop.TRACKING,
    LoopScreen.TRACKING: ScreenLoop.TRACKING,  # w11.getInitialTrackingScreen
    LoopScreen.MANUAL_PAUSE: ScreenLoop.TRACKING,
    LoopScreen.DISTANCE_STATISTICS: ScreenLoop.TRACKING,
    LoopScreen.TIME_STATISTICS: ScreenLoop.TRACKING,
    LoopScreen.RIDE_SUMMARY: ScreenLoop.TRACKING,
    LoopScreen.CONFIRM_END_RIDE: ScreenLoop.NONE,  # APK as8:364
    LoopScreen.REROUTE_ERROR: ScreenLoop.ARROW_NAVIGATION,
    LoopScreen.SETTINGS_ABOUT: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_LEGAL: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_UNPAIR: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_PAIRED_WITH: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_UNPAIR_CONFIRMATION: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_EXIT: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_FIRMWARE_VERSION: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_LEGAL_FCC: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_LEGAL_CE: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_LEGAL_CONTACT: ScreenLoop.SETTING,
    LoopScreen.ADJUST_BRIGHTNESS: ScreenLoop.SETTING,
    LoopScreen.ORIENTATION_ALIGNMENT: ScreenLoop.NONE,  # APK as8:508
    LoopScreen.SETTINGS_RESET: ScreenLoop.SETTING,
    LoopScreen.SETTINGS_RESET_CONFIRMATION: ScreenLoop.SETTING,
    # Live correction 2026-12-08: Moto 1 fw 4.3.773 shows the start-ride menu
    # with IDLE loop (SCREEN_CHANGE 04 03 01 26), not TRACKING as inferred.
    LoopScreen.START_RIDE: ScreenLoop.IDLE,
    LoopScreen.CONFIRM_START_RIDE: ScreenLoop.IDLE,
    LoopScreen.ELEVATION_OVERVIEW: ScreenLoop.MAP_NAVIGATION,  # APK as8:370
    LoopScreen.START_RIDE_LIST: ScreenLoop.IDLE,
    LoopScreen.START_RIDE_PLACES: ScreenLoop.IDLE,
    LoopScreen.START_RIDE_ROUTES: ScreenLoop.IDLE,
    LoopScreen.START_RIDE_PLACES_CONFIRM: ScreenLoop.IDLE,
    LoopScreen.START_RIDE_ROUTES_CONFIRM: ScreenLoop.IDLE,
    LoopScreen.PREVIOUS_SCREEN: ScreenLoop.NONE,  # APK as8:334
}


def v3_default_loop(screen: LoopScreen) -> ScreenLoop:
    """Best-guess loop for a V3-native screen name (overridable per command)."""
    return _V3_DEFAULT_LOOP.get(screen, ScreenLoop.NONE)


def set_navigation_screen(overlay: NavOverlay = NavOverlay.DISTANCE) -> bytes:
    """Enter navigation screen with overlay (matches APK's ShowNavigationScreenV2).

    V2 firmware only: V3 firmware parses SET_SCREEN as [loop][screen], so use
    set_screen_v3(ScreenLoop.ARROW_NAVIGATION, LoopScreen.ARROW_NAVIGATION)."""
    return bytes([Command.SET_SCREEN, int(Screen.NAVIGATION), int(overlay)])


def set_navigation_overlay(overlay: NavOverlay, duration_10ms: int = 0) -> bytes:
    """Set navigation overlay. Duration is in units of 10ms."""
    return bytes([Command.SET_NAVIGATION_OVERLAY, int(overlay), duration_10ms & 0xFF])


def set_route_status(status: RouteStatus) -> bytes:
    """Set route status."""
    return bytes([Command.SET_ROUTE_STATUS, int(status)])


# The Android app validates street names against this charset and truncates
# to 10 characters before sending (APK 4.2.9196: c2c.d regex + vxc.Y UTF-8).
_ROAD_REF_ALLOWED = re.compile(r"[^A-Za-z0-9\s.,\-:/\\()½¼¾]")


def _sanitize_road_ref(road_ref: str) -> str:
    """Filter to the device charset and cap at 10 chars, like the official app."""
    return _ROAD_REF_ALLOWED.sub("", road_ref)[:10]


def set_junction_indicator(
    junction: Junction,
    exit_number: int = 0,
    road_ref: str = "",
) -> bytes:
    """Set junction/turn indicator.

    road_ref is sanitized: characters outside [A-Za-z0-9 space . , - : / \\ ( ) ½ ¼ ¾]
    are dropped (names with leftovers are silently truncated to 10 chars).
    """
    data = bytes([Command.SET_JUNCTION_INDICATOR])
    data += _int16_be(int(junction))
    data += bytes([exit_number & 0xFF])
    ref = _sanitize_road_ref(road_ref)
    if ref:
        data += ref.encode("utf-8")
    return data


def set_ride_status(elapsed_seconds: int) -> bytes:
    """Start ride with initial elapsed seconds (0 to start fresh)."""
    return bytes([Command.SET_RIDE_STATUS]) + _uint32_be(elapsed_seconds & 0xFFFFFFFF)


def end_ride_status() -> bytes:
    """End ride (sentinel 0xFFFFFFFF)."""
    return bytes([Command.SET_RIDE_STATUS, 0xFF, 0xFF, 0xFF, 0xFF])


def set_distance_to_destination(meters: float) -> bytes:
    """Set remaining distance to destination in meters."""
    value = max(-2147483648, min(2147483647, round(meters)))
    return bytes([Command.SET_DISTANCE_TO_DESTINATION]) + _int32_be(value)


def set_eta(hour: int, minute: int) -> bytes:
    """Set ETA (24-hour format). Use hour=0, minute=255 to clear."""
    return bytes([Command.SET_ETA, hour & 0xFF, minute & 0xFF])


def clear_eta() -> bytes:
    """Clear ETA display."""
    return bytes([Command.SET_ETA, 0x00, 0xFF])


def play_beeps(count: int = 1, on_duration: int = 50, off_duration: int = 50) -> bytes:
    """Play beeps. Duration values are raw byte values."""
    return bytes([
        Command.PLAY_BEEPS,
        count & 0xFF,
        on_duration & 0xFF,
        off_duration & 0xFF,
    ])


def set_phone_battery_level(percent: int) -> bytes:
    """Set phone battery level (0-100)."""
    return bytes([Command.SET_PHONE_BATTERY_LEVEL, max(0, min(100, percent))])


def set_geo_magnetics(declination: float, inclination: float, field_strength: float) -> bytes:
    """Set geomagnetics values.

    The Android app rounds declination/inclination after scaling by 1000 and
    sends all three values as big-endian 32-bit integers.
    """
    decl = max(-2147483648, min(2147483647, round(declination * 1000.0)))
    incl = max(-2147483648, min(2147483647, round(inclination * 1000.0)))
    field = max(-2147483648, min(2147483647, round(field_strength)))
    return (
        bytes([Command.SET_GEO_MAGNETICS])
        + _int32_be(decl)
        + _int32_be(incl)
        + _int32_be(field)
    )


def set_phone_app_status(status: PhoneAppStatus) -> bytes:
    """Set phone app status on device."""
    return bytes([Command.SET_PHONE_APP_STATUS, int(status)])


def set_setting(setting_type: int, value: int) -> bytes:
    """Set a device setting."""
    return bytes([Command.SET_SETTING, setting_type & 0xFF, value & 0xFF])


def get_firmware_version() -> bytes:
    return bytes([Command.GET_FIRMWARE_VERSION])


def get_hardware_version() -> bytes:
    return bytes([Command.GET_HARDWARE_VERSION])


def get_device_id() -> bytes:
    return bytes([Command.GET_DEVICE_UNIQUE_IDENTIFIER])


def get_charge_status() -> bytes:
    return bytes([Command.GET_CHARGE_STATUS])


def get_mac_address() -> bytes:
    return bytes([Command.GET_MAC_ADDRESS])


def reboot() -> bytes:
    return bytes([Command.REBOOT])


def set_gps_bearing(degrees: float, accuracy: int = 0, speed: float = 0.0) -> bytes:
    """Set GPS bearing with accuracy and speed.

    Args:
        degrees: Bearing in degrees (0-360), encoded as int16 BE.
        accuracy: GPS accuracy, encoded as uint16 BE.
        speed: Speed, encoded as int32 BE fixed-point (×100).
    """
    bearing = max(-32768, min(32767, round(degrees)))
    acc = max(0, min(65535, accuracy))
    spd = max(-2147483648, min(2147483647, round(speed * 100.0)))
    return (
        bytes([Command.SET_GPS_BEARING])
        + _int16_be(bearing)
        + _uint16_be(acc)
        + _int32_be(spd)
    )


def set_anticipation_bearing(degrees: float) -> bytes:
    """Set look-ahead bearing (same encoding as set_bearing)."""
    value = max(-32768, min(32767, round(degrees)))
    return bytes([Command.SET_ANTICIPATION_BEARING]) + _int16_be(value)


def clear_anticipation_bearing() -> bytes:
    """Hide the anticipation marker: FF FF sentinel, verified live (L30) —
    mirrors the production null path in the a0 snapshot batch (L29)."""
    return bytes([Command.SET_ANTICIPATION_BEARING]) + b"\xff\xff"


def set_route_progress(
    progress: float, elevation_progress: float = 0.0, wide: bool = False
) -> bytes:
    """Set route progress (0.0 to 1.0).

    Firmware >= 4.2 (APK 4.2.9196 builder `l2c`, gate `zj6.q`) expects a
    5-byte frame: [0x1A][route progress u16 BE, round(p*4095)][elevation
    progress u16 BE, round(e*4095)]. Older firmware (>= 2.10) receives the
    2-byte [0x1A][byte floor(p*100)]; sending it to new firmware leaves the
    progress ring in its indeterminate (spinner) state — the 5-byte frame is
    required for the arrow-navigation screen to settle.
    """
    p = max(0.0, min(1.0, progress))
    if wide:
        e = max(0.0, min(1.0, elevation_progress))
        return (
            bytes([Command.SET_ROUTE_PROGRESS])
            + _uint16_be(round(p * 4095))
            + _uint16_be(round(e * 4095))
        )
    return bytes([Command.SET_ROUTE_PROGRESS, int(p * 100)])


def set_route_progress_indeterminate(wide: bool = False) -> bytes:
    """Set route progress to indeterminate (loading) state.

    The APK (`ru3` case 0) sends this before entering navigation. The 5-byte
    format is for firmware >= 4.2 (gate `zj6.q`); older firmware uses
    [0x1A, 0xFF].
    """
    if wide:
        return bytes([Command.SET_ROUTE_PROGRESS, 0xFF, 0xFF, 0xFF, 0xFF])
    return bytes([Command.SET_ROUTE_PROGRESS, 0xFF])


def set_waypoint_info(current: int, total: int) -> bytes:
    """Set waypoint info (current index and total count)."""
    return bytes([Command.SET_WAYPOINT_INFO, current & 0xFF, total & 0xFF])


def set_current_ride_stats(
    distance_m: int,
    elevation_m: int = 0,
    avg_speed_100: int = 0,
    moving_time_s: int = 0,
) -> bytes:
    """Set current ride statistics."""
    data = bytes([Command.SET_CURRENT_RIDE_STATS])
    data += _int32_be(distance_m)
    data += _int32_be(elevation_m)
    data += _int32_be(avg_speed_100)
    if moving_time_s:
        data += _uint32_be(moving_time_s & 0xFFFFFFFF)
    return data


def set_notification_screen(notification: NotificationType, duration_secs: float = 3.0) -> bytes:
    """Show a notification screen. Duration in seconds (stored as tenths)."""
    duration_tenths = max(0, min(255, round(duration_secs * 10)))
    return bytes([Command.SET_NOTIFICATION_SCREEN, int(notification), duration_tenths])


def set_end_ride_button(visible: bool) -> bytes:
    """Show or hide the end ride button on device."""
    return bytes([Command.SET_END_RIDE_BUTTON, 0x01 if visible else 0x00])


def set_time_remaining(hours: int, minutes: int) -> bytes:
    """Set time remaining to destination."""
    return bytes([Command.SET_TIME_REMAINING, hours & 0xFF, minutes & 0xFF])


def set_moving_state(state: MovingState) -> bytes:
    """Set moving state."""
    return bytes([Command.SET_MOVING_STATE, int(state)])


def set_led(effect: int, r: int, g: int, b: int, count: int = 1, transition: int = 0) -> bytes:
    """Set LED effect with RGB color."""
    return bytes([
        Command.SET_LED,
        effect & 0xFF,
        r & 0xFF, g & 0xFF, b & 0xFF,
        count & 0xFF,
        transition & 0xFF,
    ])


def format_command(data: bytes) -> str:
    """Format a command byte array as a human-readable string."""
    if not data:
        return "<empty>"
    cmd_byte = data[0]
    try:
        cmd = Command(cmd_byte)
        name = cmd.name
    except ValueError:
        name = f"UNKNOWN(0x{cmd_byte:02X})"
    hex_str = " ".join(f"{b:02X}" for b in data)
    return f"{name}: {hex_str}"


def _enum_name(enum_cls: type, value: int) -> str:
    """Resolve an int to an enum member name, or return the raw value."""
    try:
        return enum_cls(value).name
    except ValueError:
        return str(value)


def parse_firmware_version(data: bytes) -> str | None:
    if len(data) < 5:
        return None
    major, minor = data[1], data[2]
    build = struct.unpack(">H", data[3:5])[0]
    return f"{major}.{minor}.{build}"


def parse_hardware_version(data: bytes) -> str | None:
    if len(data) < 4:
        return None
    product_id = struct.unpack(">h", data[1:3])[0]
    revision = data[3]
    variant = data[4] if len(data) >= 5 else 0
    return f"product={product_id} rev={revision} variant={variant}"


def parse_device_id(data: bytes) -> str | None:
    if len(data) < 5:
        return None
    return data[1:5].hex().upper()


def parse_mac_address(data: bytes) -> str | None:
    if len(data) < 7:
        return None
    mac_bytes = bytearray(data[1:7])
    mac_bytes[0] = mac_bytes[0] | 0xC0
    return ":".join(f"{b:02X}" for b in mac_bytes)


def parse_charge_status(data: bytes) -> tuple[int, ChargeStatus] | None:
    """Parse a POWER_STATUS response into (percentage, ChargeStatus)."""
    if len(data) < 5:
        return None
    percentage = data[1]
    try:
        status = ChargeStatus(data[2])
    except ValueError:
        return None
    return (percentage, status)


def decode_rx(data: bytes) -> str:
    """Decode an RX notification from the device."""
    if not data:
        return "<empty>"
    hex_str = " ".join(f"{b:02X}" for b in data)
    rx_byte = data[0]
    try:
        rx_type = RxNotification(rx_byte)
        name = rx_type.name
    except ValueError:
        return f"UNKNOWN(0x{rx_byte:02X}): {hex_str}"

    detail = ""

    if rx_type == RxNotification.FIRMWARE_VERSION and len(data) >= 5:
        major, minor = data[1], data[2]
        build = struct.unpack(">H", data[3:5])[0]
        detail = f" → {major}.{minor}.{build}"

    elif rx_type == RxNotification.HARDWARE_VERSION and len(data) >= 4:
        product_id = struct.unpack(">h", data[1:3])[0]
        revision = data[3]
        variant = data[4] if len(data) >= 5 else 0
        detail = f" → product={product_id} rev={revision} variant={variant}"

    elif rx_type == RxNotification.DEVICE_UNIQUE_IDENTIFIER and len(data) == 5:
        detail = f" → {data[1:5].hex().upper()}"

    elif rx_type == RxNotification.USER_TRIGGERED_EVENT and len(data) >= 2:
        try:
            event = UserEvent(data[1])
            event_name = event.name
        except ValueError:
            event_name = f"UNKNOWN({data[1]})"
        detail = f" → {event_name}"
        if data[1] == UserEvent.SCREEN_CHANGE:
            if len(data) >= 4:
                # V3 format: [loop_type, screen] — always show the loop so the
                # current loop state is visible on every screen change.
                loop = _enum_name(ScreenLoop, data[2])
                detail += f" loop={loop} screen={_enum_name(LoopScreen, data[3])}"
            elif len(data) >= 3:
                # Legacy format: [screen]
                detail += f" screen={_enum_name(Screen, data[2])}"
        elif data[1] == UserEvent.NOTIFICATION_SCREEN_CHANGE and len(data) >= 4:
            detail += f" type={_enum_name(NotificationType, data[2])} reason={_enum_name(DismissReason, data[3])}"
        elif data[1] == UserEvent.BACKLIGHT_CHANGE and len(data) >= 3:
            detail += f" on={bool(data[2])}"
        elif data[1] in (UserEvent.BUTTON_PRESS_SHORT, UserEvent.BUTTON_PRESS_LONG):
            if len(data) >= 5:
                # V3 format: [loop_type, screen, direction]
                detail += f" screen={_enum_name(LoopScreen, data[3])}"
                loop = _enum_name(ScreenLoop, data[2])
                if loop not in ("NONE", "IDLE"):
                    detail += f" loop={loop}"
                detail += f" button={_enum_name(Button, data[4])}"
            elif len(data) >= 4:
                # Legacy format: [from_screen, to_screen]
                detail += f" from={_enum_name(Screen, data[2])} to={_enum_name(Screen, data[3])}"

    elif rx_type == RxNotification.POWER_STATUS and len(data) >= 5:
        percentage = data[1]
        try:
            charge = ChargeStatus(data[2]).name
        except ValueError:
            charge = f"UNKNOWN({data[2]})"
        millivolts = struct.unpack(">h", data[3:5])[0]
        detail = f" → {percentage}% {charge} ({millivolts}mV)"

    elif rx_type == RxNotification.MAC_ADDRESS and len(data) >= 7:
        mac_bytes = bytearray(data[1:7])
        mac_bytes[0] = mac_bytes[0] | 0xC0  # app sets top 2 bits
        detail = f" → {':'.join(f'{b:02X}' for b in mac_bytes)}"

    elif rx_type == RxNotification.ORIENTATION_STATE_CHANGE and len(data) >= 2:
        try:
            state = OrientationState(data[1]).name
        except ValueError:
            state = f"UNKNOWN({data[1]})"
        detail = f" → {state}"

    elif rx_type in (RxNotification.MAGNETIC_DATA_SAMPLE, RxNotification.SENSOR_DATA_SAMPLE,
                     RxNotification.MAGNETIC_CALIBRATION, RxNotification.GYROSCOPE_CALIBRATION,
                     RxNotification.GYROSCOPE_READING, RxNotification.FRAMES_PER_SECOND):
        detail = f" → ({len(data)-1} bytes sensor data)"

    return f"{name}: {hex_str}{detail}"
