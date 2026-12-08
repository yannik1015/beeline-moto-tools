"""Beeline device models and per-model command capabilities.

The command set (protocol.Command, ids 0-43) is shared across the product
line, but the official app gates which commands a device actually accepts by
model capability flags and firmware version thresholds. Verified against
Beeline Android APK v4.2.9196 (model enum `w11`, documented in
apk-analysis as `co.beeline.device.q`).

The original Beeline Moto ("Moto 1"), Moto Metal, Moto Triumph and Moto
Louis are classic-generation devices: no polyline interface, no moving state,
no LED, no elevation graph. They are driven by the simple SET_SCREEN V2
variant and the arrow-navigation command subset.
"""

import dataclasses
import enum
import re
from dataclasses import dataclass

from .protocol import Command


@dataclasses.dataclass(frozen=True, order=True)
class FirmwareVersion:
    """Device firmware version, e.g. from GET_FIRMWARE_VERSION (major.minor.build)."""

    major: int
    minor: int
    build: int

    @classmethod
    def parse(cls, text: str) -> "FirmwareVersion | None":
        """Parse '4.3.773' or 'product=...' style strings loosely; returns None on failure."""
        m = re.search(r"(\d+)\.(\d+)\.(\d+)", text)
        if not m:
            return None
        return cls(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    def at_least(self, other: "FirmwareVersion | None") -> bool:
        """Feature-gate comparison. Like the app's fa.b.g, build is ignored:
        4.3.773 counts as >= 4.3.0. None (feature never supported) -> False."""
        if other is None:
            return False
        return (self.major, self.minor) >= (other.major, other.minor)


class BeelineModel(enum.IntEnum):
    """Model enum ids as used in the firmware/app (`co.beeline.device.q`)."""

    VELO = 1
    MOTO = 2  # original "Moto 1"
    MOTO_METAL = 3
    MOTO_TRIUMPH = 5
    VELO2 = 6
    MOTO_LOUIS = 8
    MOTO2 = 9
    BOSCH = 100


@dataclass(frozen=True)
class ModelCapabilities:
    """Per-model capability matrix (APK 4.2.9196, `w11` static init)."""

    model: BeelineModel
    title: str
    legacy_dfu_prefix: str | None
    prn: int  # constant per model; matches the DFU PRN, see open questions
    supports_custom_orientation: bool
    supports_auto_backlight: bool
    supports_auto_brightness: bool
    supports_alerts: bool
    supports_moving_state: bool
    is_road_rating_always_enabled: bool
    supports_end_ride_button_on_arrow_nav: bool
    supports_pips_in_compass_mode: bool
    supports_polyline_interface: bool
    waypoint_screen_firmware_gate: FirmwareVersion | None
    start_ride_from_device_firmware_gate: FirmwareVersion | None
    start_navigation_from_device_firmware_gate: FirmwareVersion | None
    elevation_graph_firmware_gate: FirmwareVersion | None
    screens_v3_firmware_gate: FirmwareVersion | None
    supports_onboarding: bool
    has_led: bool
    has_odometer: bool


# Firmware gate constants (APK fa.c: 3.0.0 … 4.3.0)
_FW_3_0 = FirmwareVersion(3, 0, 0)
_FW_4_1 = FirmwareVersion(4, 1, 0)
_FW_4_2 = FirmwareVersion(4, 2, 0)
_FW_4_3 = FirmwareVersion(4, 3, 0)

VELO = ModelCapabilities(
    model=BeelineModel.VELO, title="Velo", legacy_dfu_prefix="BeeUp", prn=267425984,
    supports_custom_orientation=True, supports_auto_backlight=True,
    supports_auto_brightness=False, supports_alerts=False,
    supports_moving_state=False, is_road_rating_always_enabled=False,
    supports_end_ride_button_on_arrow_nav=True, supports_pips_in_compass_mode=True,
    supports_polyline_interface=False,
    waypoint_screen_firmware_gate=_FW_4_2, start_ride_from_device_firmware_gate=_FW_4_2,
    start_navigation_from_device_firmware_gate=None, elevation_graph_firmware_gate=None, screens_v3_firmware_gate=_FW_4_3,
    supports_onboarding=False, has_led=False, has_odometer=False,
)
MOTO = ModelCapabilities(
    model=BeelineModel.MOTO, title="Moto", legacy_dfu_prefix="MotoUp", prn=261134552,
    supports_custom_orientation=False, supports_auto_backlight=True,
    supports_auto_brightness=False, supports_alerts=False,
    supports_moving_state=False, is_road_rating_always_enabled=False,
    supports_end_ride_button_on_arrow_nav=True, supports_pips_in_compass_mode=True,
    supports_polyline_interface=False,
    waypoint_screen_firmware_gate=_FW_4_2, start_ride_from_device_firmware_gate=_FW_4_3,
    start_navigation_from_device_firmware_gate=None, elevation_graph_firmware_gate=None, screens_v3_firmware_gate=_FW_4_3,
    supports_onboarding=False, has_led=False, has_odometer=False,
)
MOTO_METAL = ModelCapabilities(
    model=BeelineModel.MOTO_METAL, title="Moto", legacy_dfu_prefix="MotoMetalUp", prn=261134552,
    supports_custom_orientation=False, supports_auto_backlight=True,
    supports_auto_brightness=False, supports_alerts=False,
    supports_moving_state=False, is_road_rating_always_enabled=False,
    supports_end_ride_button_on_arrow_nav=True, supports_pips_in_compass_mode=True,
    supports_polyline_interface=False,
    waypoint_screen_firmware_gate=_FW_4_2, start_ride_from_device_firmware_gate=_FW_4_3,
    start_navigation_from_device_firmware_gate=None, elevation_graph_firmware_gate=None, screens_v3_firmware_gate=_FW_4_3,
    supports_onboarding=False, has_led=False, has_odometer=False,
)
MOTO_TRIUMPH = ModelCapabilities(
    model=BeelineModel.MOTO_TRIUMPH, title="Moto", legacy_dfu_prefix="TriumphMotoUp", prn=261134552,
    supports_custom_orientation=False, supports_auto_backlight=True,
    supports_auto_brightness=False, supports_alerts=False,
    supports_moving_state=False, is_road_rating_always_enabled=False,
    supports_end_ride_button_on_arrow_nav=True, supports_pips_in_compass_mode=True,
    supports_polyline_interface=False,
    waypoint_screen_firmware_gate=_FW_4_2, start_ride_from_device_firmware_gate=_FW_4_3,
    start_navigation_from_device_firmware_gate=None, elevation_graph_firmware_gate=None, screens_v3_firmware_gate=_FW_4_3,
    supports_onboarding=False, has_led=False, has_odometer=False,
)
VELO2 = ModelCapabilities(
    model=BeelineModel.VELO2, title="Velo2", legacy_dfu_prefix="LiteUp", prn=68444216,
    supports_custom_orientation=False, supports_auto_backlight=False,
    supports_auto_brightness=True, supports_alerts=True,
    supports_moving_state=True, is_road_rating_always_enabled=True,
    supports_end_ride_button_on_arrow_nav=False, supports_pips_in_compass_mode=False,
    supports_polyline_interface=True,
    waypoint_screen_firmware_gate=_FW_4_2, start_ride_from_device_firmware_gate=_FW_4_2,
    start_navigation_from_device_firmware_gate=_FW_4_3, elevation_graph_firmware_gate=_FW_4_2,
    supports_onboarding=True, has_led=False, has_odometer=True,
    screens_v3_firmware_gate=_FW_4_1,
)
MOTO_LOUIS = ModelCapabilities(
    model=BeelineModel.MOTO_LOUIS, title="Moto", legacy_dfu_prefix=None, prn=261134556,
    supports_custom_orientation=False, supports_auto_backlight=True,
    supports_auto_brightness=False, supports_alerts=False,
    supports_moving_state=False, is_road_rating_always_enabled=False,
    supports_end_ride_button_on_arrow_nav=True, supports_pips_in_compass_mode=True,
    supports_polyline_interface=False,
    waypoint_screen_firmware_gate=_FW_4_2, start_ride_from_device_firmware_gate=_FW_4_3,
    start_navigation_from_device_firmware_gate=None, elevation_graph_firmware_gate=None, screens_v3_firmware_gate=_FW_4_3,
    supports_onboarding=False, has_led=False, has_odometer=False,
)
MOTO2 = ModelCapabilities(
    model=BeelineModel.MOTO2, title="Moto II", legacy_dfu_prefix=None, prn=17063996,
    supports_custom_orientation=False, supports_auto_backlight=False,
    supports_auto_brightness=True, supports_alerts=True,
    supports_moving_state=True, is_road_rating_always_enabled=True,
    supports_end_ride_button_on_arrow_nav=False, supports_pips_in_compass_mode=False,
    supports_polyline_interface=True,
    waypoint_screen_firmware_gate=_FW_4_1, start_ride_from_device_firmware_gate=_FW_4_2,
    start_navigation_from_device_firmware_gate=_FW_4_3, elevation_graph_firmware_gate=None, screens_v3_firmware_gate=_FW_4_1,
    supports_onboarding=True, has_led=True, has_odometer=True,
)
BOSCH = ModelCapabilities(
    model=BeelineModel.BOSCH, title="Bosch", legacy_dfu_prefix=None, prn=226779260,
    supports_custom_orientation=False, supports_auto_backlight=False,
    supports_auto_brightness=True, supports_alerts=True,
    supports_moving_state=True, is_road_rating_always_enabled=True,
    supports_end_ride_button_on_arrow_nav=False, supports_pips_in_compass_mode=False,
    supports_polyline_interface=True,
    waypoint_screen_firmware_gate=_FW_4_1, start_ride_from_device_firmware_gate=_FW_4_2,
    start_navigation_from_device_firmware_gate=None, elevation_graph_firmware_gate=None, screens_v3_firmware_gate=_FW_4_3,
    supports_onboarding=True, has_led=False, has_odometer=False,
)

ALL_MODELS: dict[BeelineModel, ModelCapabilities] = {
    m.model: m for m in (
        VELO, MOTO, MOTO_METAL, MOTO_TRIUMPH, VELO2, MOTO_LOUIS, MOTO2, BOSCH,
    )
}

#: Classic arrow-generation devices (SET_SCREEN V2 only, no map/polyline UI).
CLASSIC_MODELS = frozenset(
    {BeelineModel.MOTO, BeelineModel.MOTO_METAL, BeelineModel.MOTO_TRIUMPH,
     BeelineModel.MOTO_LOUIS}
)


def supports_waypoint_screen(model: BeelineModel, firmware: FirmwareVersion | None) -> bool:
    """Waypoint screens require the model gate (MOTO family: fw >= 4.2)."""
    caps = ALL_MODELS[model]
    return firmware is not None and firmware.at_least(caps.waypoint_screen_firmware_gate)


def supports_v3_screens(model: BeelineModel, firmware: FirmwareVersion | None) -> bool:
    """True when SET_SCREEN must use the V3 `[0D][loop][screen]` frame (enums
    v31/x31) instead of the legacy V2 `[0D][screen]` frame.

    Verified on a Moto 1 with fw 4.3.773: the device ignores legacy V2 screen
    ids and echoes V3 pairs (e.g. `04 03 01 02` = IDLE/BATTERY). The newer
    generation gate (4.1) is prior-art based; classic models were observed on
    4.3 only — older classic firmware untested."""
    caps = ALL_MODELS[model]
    return firmware is not None and firmware.at_least(caps.screens_v3_firmware_gate)


def supports_elevation_graph(model: BeelineModel, firmware: FirmwareVersion | None) -> bool:
    caps = ALL_MODELS[model]
    return firmware is not None and firmware.at_least(caps.elevation_graph_firmware_gate)


def hidden_interactions_handled_by_device(
    model: BeelineModel, firmware: FirmwareVersion | None
) -> bool:
    """VELO/MOTO/MOTO_METAL/MOTO_TRIUMPH/MOTO_LOUIS: always app-handled.
    VELO2/MOTO2/BOSCH: device-handled from firmware 3.0.0."""
    caps = ALL_MODELS[model]
    if model in CLASSIC_MODELS or model == BeelineModel.VELO:
        return False
    return firmware is not None and firmware.at_least(_FW_3_0)


# Commands unavailable on a model, with the capability that gates them.
# Firmware-gated commands (waypoint screen etc.) are checked separately.
_COMMAND_CAPABILITY: dict[Command, tuple[str, str]] = {
    Command.SET_POLYLINE: ("supports_polyline_interface", "no polyline interface"),
    Command.SET_DESTINATIONS: ("supports_polyline_interface", "no destinations menu"),
    Command.SET_MOVING_STATE: ("supports_moving_state", "no moving-state support"),
    Command.SET_LED: ("has_led", "no LED hardware"),
    Command.SET_ELEVATION_DATA: ("elevation_graph", "no elevation graph"),
    Command.SET_CLIMB_STATE: ("elevation_graph", "no elevation graph"),
}


def command_availability(
    model: BeelineModel, firmware: FirmwareVersion | None, command: Command
) -> str | None:
    """Return a human-readable reason why *command* is unavailable on the
    model (given firmware), or None if it is expected to work."""
    caps = ALL_MODELS[model]
    gate = _COMMAND_CAPABILITY.get(command)
    if gate:
        key, reason = gate
        if key == "elevation_graph":
            if not supports_elevation_graph(model, firmware):
                return f"{model.name}: {reason}"
        elif not getattr(caps, key):
            return f"{model.name}: {reason}"
    if command == Command.SET_WAYPOINT_INFO and not supports_waypoint_screen(model, firmware):
        return f"{model.name}: waypoint screen requires firmware >= 4.2"
    return None
