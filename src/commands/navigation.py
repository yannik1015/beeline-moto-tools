"""Navigation commands."""

from __future__ import annotations

import textwrap

from ..ble import protocol as proto
from ..ble.models import supports_12bit_route_progress, supports_v3_screens
from ..types import (
    Junction,
    LoopScreen,
    NavOverlay,
    NotificationType,
    RouteStatus,
    Screen,
    ScreenLoop,
)
from . import Command, CommandContext
from .parsers import (
    JUNCTION_ALIASES,
    parse_junction,
    parse_loop_screen,
    parse_nav_overlay,
    parse_notification,
    parse_route_status,
    parse_screen,
    parse_screen_loop,
)


def _enum_names(enum_cls: type) -> list[str]:
    return sorted(m.name.lower() for m in enum_cls)


def _junction_completion_names() -> list[str]:
    """Completer vocabulary for `junction <type>`: all 51 enum names plus the
    natural aliases the parser accepts (left, slight left, u turn, ...)."""
    names = {m.name.lower() for m in Junction}
    names.update(alias.lower() for alias in JUNCTION_ALIASES)
    return sorted(names)


# Screen names offered to the completer: the legacy V2 `Screen` enum names
# first, plus the V3-only `LoopScreen` names (home, start_ride, ...). Members
# that exist in both enums (speedometer, clock, ...) appear only once. This
# list mirrors exactly what parse_screen() accepts.
def _screen_completion_names() -> list[str]:
    legacy_screen_names = _enum_names(Screen)
    v3_only_names = [
        screen.name.lower()
        for screen in LoopScreen
        if screen.name not in Screen.__members__
    ]
    return sorted(legacy_screen_names + v3_only_names)


async def cmd_bearing(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_bearing(float(args[0])))


async def cmd_gps_bearing(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_gps_bearing(float(args[0])))


async def cmd_anticipation(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_anticipation_bearing(float(args[0])))


async def cmd_distance(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_distance(float(args[0])))


async def cmd_speed(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_speed(float(args[0])))


async def cmd_speed_limit(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_speed_limit(float(args[0])))


async def cmd_screen(ctx: CommandContext, args: list[str]) -> None:
    if not args:
        ctx.log_info("Usage: screen <name|id> [loop]")
        opts = ", ".join(s.name.lower() for s in Screen)
        v3_only = ", ".join(
            s.name.lower() for s in LoopScreen if not Screen.__members__.get(s.name)
        )
        for line in textwrap.wrap(f"  Options: {opts}", width=72, subsequent_indent="    "):
            ctx.log_info(line)
        for line in textwrap.wrap(f"  V3 screens: {v3_only}", width=72, subsequent_indent="    "):
            ctx.log_info(line)
        ctx.log_info("  [loop] overrides the default loop (V3 screens only)")
        return
    screen = parse_screen(args[0])
    conn = ctx.conn
    if isinstance(screen, LoopScreen):
        if len(args) > 1:
            loop = parse_screen_loop(args[1])
        else:
            loop = proto.v3_default_loop(screen)
        ctx.log_info(f"sending V3 frame loop={loop.name.lower()} screen={screen.name.lower()}")
        await conn.send(proto.set_screen_v3(loop, screen))
        return
    if conn.model is not None and supports_v3_screens(conn.model, conn.firmware_version):
        pair = proto.v3_screen_pair(screen)
        if pair is not None:
            ctx.log_info(
                f"firmware {conn.firmware_version} uses V3 screens: sending "
                f"loop={pair[0].name.lower()} screen={pair[1].name.lower()}"
            )
            await conn.send(proto.set_screen_v3(*pair))
            return
        ctx.log_info("no V3 mapping for that screen; sending legacy V2 frame")
    await conn.send(proto.set_screen(screen))


async def cmd_screen_v3(ctx: CommandContext, args: list[str]) -> None:
    if len(args) < 2:
        ctx.log_info("Usage: screen_v3 <loop> <screen>")
        loops = ", ".join(s.name.lower() for s in ScreenLoop)
        screens = ", ".join(s.name.lower() for s in LoopScreen)
        ctx.log_info(f"  Loops: {loops}")
        ctx.log_info(f"  Screens: {screens}")
        return
    loop = parse_screen_loop(args[0])
    scr = parse_loop_screen(args[1])
    await ctx.conn.send(proto.set_screen_v3(loop, scr))


async def cmd_nav_overlay(ctx: CommandContext, args: list[str]) -> None:
    if not args:
        ctx.log_info("Usage: nav_overlay <type> [duration_10ms]")
        opts = ", ".join(s.name.lower() for s in NavOverlay)
        ctx.log_info(f"  Options: {opts}")
        return
    overlay = parse_nav_overlay(args[0])
    dur = int(args[1]) if len(args) > 1 else 0
    await ctx.conn.send(proto.set_navigation_overlay(overlay, dur))


async def cmd_junction(ctx: CommandContext, args: list[str]) -> None:
    if not args:
        ctx.log_info("Usage: junction <type> [exit_number] [road_ref]")
        ctx.log_info("  Natural aliases: left, right, slight left, sharp right, u turn, ...")
        names = ", ".join(sorted(j.name.lower() for j in Junction))
        for line in textwrap.wrap(names, width=72, subsequent_indent="    "):
            ctx.log_info(f"    {line}")
        return
    junction_text = args[0]
    rest = args[1:]
    # Accept multi-word maneuvers ("slight left", "roundabout lhs left") by
    # matching the LONGEST arg prefix that parses as a junction, so
    # `roundabout lhs left 3` doesn't stop at the shorter alias "roundabout".
    for take in range(len(args), 0, -1):
        try:
            junction_text = " ".join(args[:take])
            junc = parse_junction(junction_text)
            rest = args[take:]
            break
        except ValueError:
            continue
    else:
        junc = parse_junction(args[0])  # raise the helpful error
        rest = args[1:]
    exit_num = int(rest[0]) if rest else 0
    road = rest[1] if len(rest) > 1 else ""
    if ctx.nav_junction_override is not None:
        # The app (TUI) owns the user-facing outcome message: steering a live
        # session vs. guidance when none is running.
        await ctx.nav_junction_override(junc, exit_num, road)
        return
    await ctx.conn.send(proto.set_junction_indicator(junc, exit_num, road))
    ctx.log_info(
        f"Sent junction {junc.name.lower()} — the device only displays it on "
        "the arrow-navigation screen while navigation frames are streaming."
    )


async def cmd_route_status(ctx: CommandContext, args: list[str]) -> None:
    if not args:
        ctx.log_info("Usage: route_status <status>")
        opts = ", ".join(s.name.lower() for s in RouteStatus)
        for line in textwrap.wrap(f"  Options: {opts}", width=72, subsequent_indent="    "):
            ctx.log_info(line)
        return
    status = parse_route_status(args[0])
    await ctx.conn.send(proto.set_route_status(status))


async def cmd_route_progress(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(
        proto.set_route_progress(
            float(args[0]) / 100.0,
            wide=supports_12bit_route_progress(ctx.conn.firmware_version),
        )
    )


async def cmd_distance_to_dest(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_distance_to_destination(float(args[0])))


async def cmd_waypoint(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_waypoint_info(int(args[0]), int(args[1])))


async def cmd_eta(ctx: CommandContext, args: list[str]) -> None:
    if args[0].lower() == "clear":
        await ctx.conn.send(proto.clear_eta())
    else:
        h, m = args[0].split(":")
        await ctx.conn.send(proto.set_eta(int(h), int(m)))


async def cmd_time_remaining(ctx: CommandContext, args: list[str]) -> None:
    h, m = args[0].split(":")
    await ctx.conn.send(proto.set_time_remaining(int(h), int(m)))


async def cmd_notification(ctx: CommandContext, args: list[str]) -> None:
    if not args:
        ctx.log_info("Usage: notification <type> [duration_secs]")
        opts = ", ".join(s.name.lower() for s in NotificationType)
        ctx.log_info(f"  Options: {opts}")
        return
    notif = parse_notification(args[0])
    dur = float(args[1]) if len(args) > 1 else 3.0
    await ctx.conn.send(proto.set_notification_screen(notif, dur))


COMMANDS: list[Command] = [
    Command(name="bearing", usage="bearing <degrees>", handler=cmd_bearing, min_args=1),
    Command(name="gps_bearing", usage="gps_bearing <degrees>", handler=cmd_gps_bearing, min_args=1),
    Command(name="anticipation", usage="anticipation <degrees>", handler=cmd_anticipation, min_args=1),
    Command(name="distance", usage="distance <meters>", handler=cmd_distance, min_args=1),
    Command(name="speed", usage="speed <value>", handler=cmd_speed, min_args=1),
    Command(name="speed_limit", usage="speed_limit <value>", handler=cmd_speed_limit, min_args=1),
    Command(
        name="screen", usage="screen <name|id> [loop]", handler=cmd_screen,
        arg_completions={0: _screen_completion_names(), 1: _enum_names(ScreenLoop)},
    ),
    Command(
        name="screen_v3", usage="screen_v3 <loop> <screen>", handler=cmd_screen_v3,
        arg_completions={0: _enum_names(ScreenLoop), 1: _enum_names(LoopScreen)},
    ),
    Command(
        name="nav_overlay", usage="nav_overlay <type> [dur]", handler=cmd_nav_overlay,
        arg_completions={0: _enum_names(NavOverlay)},
    ),
    Command(
        name="junction", usage="junction <type> [exit] [road]", handler=cmd_junction,
        arg_completions={0: _junction_completion_names()},
    ),
    Command(
        name="route_status", usage="route_status <status>", handler=cmd_route_status,
        arg_completions={0: _enum_names(RouteStatus)},
    ),
    Command(name="route_progress", usage="route_progress <0-100>", handler=cmd_route_progress, min_args=1),
    Command(name="distance_to_dest", usage="distance_to_dest <meters>", handler=cmd_distance_to_dest, min_args=1),
    Command(name="waypoint", usage="waypoint <current> <total>", handler=cmd_waypoint, min_args=2),
    Command(name="eta", usage="eta <HH:MM>", handler=cmd_eta, min_args=1),
    Command(name="time_remaining", usage="time_remaining <HH:MM>", handler=cmd_time_remaining, min_args=1),
    Command(
        name="notification", usage="notification <type> [dur]", handler=cmd_notification,
        arg_completions={0: _enum_names(NotificationType)},
    ),
    Command(name="nav_destination", usage="nav_destination <lat> <lon>", handler=None, min_args=2),
    Command(
        name="nav_position",
        usage="nav_position <lat> <lon> [speed_mps] [heading_deg]",
        handler=None,
        min_args=2,
    ),
]
