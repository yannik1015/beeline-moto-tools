"""Enum parsers shared by command handlers."""

from ..types import (
    Junction,
    LoopScreen,
    MovingState,
    NavOverlay,
    NotificationType,
    RouteStatus,
    Screen,
    ScreenLoop,
)


def parse_screen(arg: str) -> Screen | LoopScreen:
    """Parse a screen name or ID.

    Names resolve against the legacy V2 Screen enum first (stable names), then
    native V3 LoopScreen names (home, start_ride, ...). Numeric IDs keep their
    historic meaning: legacy Screen ids; use `screen_v3 <loop> <id>` for raw
    V3 ids."""
    try:
        return Screen(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return Screen[name]
    except KeyError:
        pass
    try:
        return LoopScreen[name]
    except KeyError:
        names = [s.name.lower() for s in Screen] + [
            s.name.lower() for s in LoopScreen if not Screen.__members__.get(s.name)
        ]
        raise ValueError(f"Unknown screen '{arg}'. Options: {', '.join(names)}")


#: Natural-language aliases accepted by `junction` in addition to the exact
#: Junction enum names — the way maneuvers are phrased in nav apps
#: ("Turn left in 300 m"). Google Maps bridge (M4) can reuse this table.
JUNCTION_ALIASES = {
    "LEFT": "TURN_LEFT",
    "RIGHT": "TURN_RIGHT",
    "SHARP_LEFT": "TURN_SHARP_LEFT",
    "SHARP_RIGHT": "TURN_SHARP_RIGHT",
    "SLIGHT_LEFT": "TURN_SLIGHT_LEFT",
    "SLIGHT_RIGHT": "TURN_SLIGHT_RIGHT",
    "STRAIGHT_ON": "STRAIGHT",
    "U_TURN": "U_TURN_LEFT",
    "UTURN": "U_TURN_LEFT",
    "ROUNDABOUT": "ROUNDABOUT_CLOCKWISE",
    "ARRIVE": "ARRIVE_STRAIGHT",
    "DEPART": "DEPART_STRAIGHT",
}


def parse_junction(arg: str) -> Junction:
    """Parse junction type name (enum name, or a natural alias like 'left')."""
    name = arg.upper().replace("-", "_").replace(" ", "_")
    name = JUNCTION_ALIASES.get(name, name)
    try:
        return Junction[name]
    except KeyError:
        aliases = ", ".join(sorted(a.lower() for a in JUNCTION_ALIASES))
        raise ValueError(
            f"Unknown junction '{arg}'. Aliases: {aliases}. "
            "Run 'junction' with no args to list all 51 types."
        )


def parse_screen_loop(arg: str) -> ScreenLoop:
    """Parse screen loop name or ID."""
    try:
        return ScreenLoop(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return ScreenLoop[name]
    except KeyError:
        names = [s.name.lower() for s in ScreenLoop]
        raise ValueError(f"Unknown screen loop '{arg}'. Options: {', '.join(names)}")


def parse_loop_screen(arg: str) -> LoopScreen:
    """Parse loop screen name or ID."""
    try:
        return LoopScreen(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return LoopScreen[name]
    except KeyError:
        names = [s.name.lower() for s in LoopScreen]
        raise ValueError(f"Unknown loop screen '{arg}'. Options: {', '.join(names)}")


def parse_nav_overlay(arg: str) -> NavOverlay:
    """Parse navigation overlay name or ID."""
    try:
        return NavOverlay(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return NavOverlay[name]
    except KeyError:
        names = [s.name.lower() for s in NavOverlay]
        raise ValueError(f"Unknown overlay '{arg}'. Options: {', '.join(names)}")


def parse_notification(arg: str) -> NotificationType:
    """Parse notification type name or ID."""
    try:
        return NotificationType(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return NotificationType[name]
    except KeyError:
        names = [s.name.lower() for s in NotificationType]
        raise ValueError(f"Unknown notification '{arg}'. Options: {', '.join(names)}")


def parse_moving_state(arg: str) -> MovingState:
    """Parse moving state name or ID."""
    try:
        return MovingState(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return MovingState[name]
    except KeyError:
        names = [s.name.lower() for s in MovingState]
        raise ValueError(f"Unknown moving state '{arg}'. Options: {', '.join(names)}")


def parse_route_status(arg: str) -> RouteStatus:
    """Parse route status name."""
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return RouteStatus[name]
    except KeyError:
        names = [s.name.lower() for s in RouteStatus]
        raise ValueError(f"Unknown route status '{arg}'. Options: {', '.join(names)}")
