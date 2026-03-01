"""Enum parsers shared by command handlers."""

from ..ble import protocol as proto


def parse_screen(arg: str) -> proto.Screen:
    """Parse screen name or ID."""
    try:
        return proto.Screen(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.Screen[name]
    except KeyError:
        names = [s.name.lower() for s in proto.Screen]
        raise ValueError(f"Unknown screen '{arg}'. Options: {', '.join(names)}")


def parse_junction(arg: str) -> proto.Junction:
    """Parse junction type name."""
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.Junction[name]
    except KeyError:
        names = [j.name.lower() for j in proto.Junction]
        raise ValueError(f"Unknown junction '{arg}'. Options: {', '.join(names)}")


def parse_screen_loop(arg: str) -> proto.ScreenLoop:
    """Parse screen loop name or ID."""
    try:
        return proto.ScreenLoop(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.ScreenLoop[name]
    except KeyError:
        names = [s.name.lower() for s in proto.ScreenLoop]
        raise ValueError(f"Unknown screen loop '{arg}'. Options: {', '.join(names)}")


def parse_loop_screen(arg: str) -> proto.LoopScreen:
    """Parse loop screen name or ID."""
    try:
        return proto.LoopScreen(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.LoopScreen[name]
    except KeyError:
        names = [s.name.lower() for s in proto.LoopScreen]
        raise ValueError(f"Unknown loop screen '{arg}'. Options: {', '.join(names)}")


def parse_nav_overlay(arg: str) -> proto.NavOverlay:
    """Parse navigation overlay name or ID."""
    try:
        return proto.NavOverlay(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.NavOverlay[name]
    except KeyError:
        names = [s.name.lower() for s in proto.NavOverlay]
        raise ValueError(f"Unknown overlay '{arg}'. Options: {', '.join(names)}")


def parse_notification(arg: str) -> proto.NotificationType:
    """Parse notification type name or ID."""
    try:
        return proto.NotificationType(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.NotificationType[name]
    except KeyError:
        names = [s.name.lower() for s in proto.NotificationType]
        raise ValueError(f"Unknown notification '{arg}'. Options: {', '.join(names)}")


def parse_moving_state(arg: str) -> proto.MovingState:
    """Parse moving state name or ID."""
    try:
        return proto.MovingState(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.MovingState[name]
    except KeyError:
        names = [s.name.lower() for s in proto.MovingState]
        raise ValueError(f"Unknown moving state '{arg}'. Options: {', '.join(names)}")


def parse_route_status(arg: str) -> proto.RouteStatus:
    """Parse route status name."""
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.RouteStatus[name]
    except KeyError:
        names = [s.name.lower() for s in proto.RouteStatus]
        raise ValueError(f"Unknown route status '{arg}'. Options: {', '.join(names)}")
