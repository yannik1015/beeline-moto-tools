"""Command names and argument value lists for TUI tab completion."""

from . import protocol as proto

# Sorted list of all TUI command names.
COMMANDS = sorted([
    "anticipation", "app_status", "backlight", "battery", "bearing", "beep",
    "charge", "destination", "destinations",
    "distance", "distance_to_dest", "device_id", "end_ride", "end_ride_button",
    "eta", "exit", "firmware", "gps_bearing", "hardware", "help",
    "junction", "led", "log", "mac", "moving_state", "nav_overlay",
    "notification", "phone_battery", "quit", "raw", "reboot", "ride_stats",
    "route_progress", "route_status", "s_end_ride", "s_start_ride", "screen", "screen_v3", "setting",
    "speed", "speed_limit", "start_ride", "time_remaining", "waypoint",
])


def _enum_names(enum_cls: type) -> list[str]:
    return sorted(m.name.lower() for m in enum_cls)


# Map of (command, arg_index) -> sorted list of valid values.
# arg_index is 0-based (first argument after the command name).
ARG_COMPLETIONS: dict[tuple[str, int], list[str]] = {
    ("screen", 0): _enum_names(proto.Screen),
    ("screen_v3", 0): _enum_names(proto.ScreenLoop),
    ("screen_v3", 1): _enum_names(proto.LoopScreen),
    ("junction", 0): _enum_names(proto.Junction),
    ("nav_overlay", 0): _enum_names(proto.NavOverlay),
    ("notification", 0): _enum_names(proto.NotificationType),
    ("moving_state", 0): _enum_names(proto.MovingState),
    ("route_status", 0): _enum_names(proto.RouteStatus),
    ("app_status", 0): sorted(["fg", "bg", "foreground", "background"]),
    ("backlight", 0): sorted(["on", "off"]),
    ("end_ride_button", 0): sorted(["on", "off"]),
    ("start_ride", 0): sorted(["arrow", "map"]),
    ("s_start_ride", 0): sorted(["arrow", "map"]),
    ("eta", 0): ["clear"],
}
