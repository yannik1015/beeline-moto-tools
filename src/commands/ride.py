"""Ride commands."""

from __future__ import annotations

from ..ble import protocol as proto
from ..types import MovingState, PhoneAppStatus
from . import Command, CommandContext
from .parsers import parse_moving_state


def _enum_names(enum_cls: type) -> list[str]:
    return sorted(m.name.lower() for m in enum_cls)


async def cmd_end_ride(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.end_ride_status())
    await ctx.conn.send(proto.set_phone_app_status(PhoneAppStatus.BACKGROUND))


async def cmd_app_status(ctx: CommandContext, args: list[str]) -> None:
    s = args[0].lower()
    if s in ("fg", "foreground", "riding"):
        status = PhoneAppStatus.FOREGROUND_OR_RIDING
    elif s in ("bg", "background"):
        status = PhoneAppStatus.BACKGROUND
    else:
        ctx.log_error("Use 'foreground'/'fg' or 'background'/'bg'.")
        return
    await ctx.conn.send(proto.set_phone_app_status(status))


async def cmd_moving_state(ctx: CommandContext, args: list[str]) -> None:
    state = parse_moving_state(args[0])
    await ctx.conn.send(proto.set_moving_state(state))


async def cmd_end_ride_button(ctx: CommandContext, args: list[str]) -> None:
    visible = args[0].lower() in ("on", "1", "true", "yes", "show")
    await ctx.conn.send(proto.set_end_ride_button(visible))


async def cmd_ride_stats(ctx: CommandContext, args: list[str]) -> None:
    dist = int(args[0])
    elev = int(args[1]) if len(args) > 1 else 0
    spd = int(float(args[2]) * 100) if len(args) > 2 else 0
    time_s = int(args[3]) if len(args) > 3 else 0
    await ctx.conn.send(proto.set_current_ride_stats(dist, elev, spd, time_s))


COMMANDS: list[Command] = [
    Command(
        name="start_ride", usage="start_ride [arrow|map] [align]", handler=None,
        arg_completions={0: sorted(["arrow", "map"]), 1: sorted(["align"])},
    ),
    Command(
        name="s_start_ride", usage="s_start_ride [arrow|map] [align]", handler=None,
        arg_completions={0: sorted(["arrow", "map"]), 1: sorted(["align"])},
    ),
    Command(name="s_end_ride", usage="s_end_ride", handler=None),
    Command(name="end_ride", usage="end_ride", handler=cmd_end_ride),
    Command(
        name="app_status", usage="app_status <fg|bg>", handler=cmd_app_status, min_args=1,
        arg_completions={0: sorted(["bg", "background", "fg", "foreground"])},
    ),
    Command(
        name="moving_state", usage="moving_state <state>", handler=cmd_moving_state, min_args=1,
        arg_completions={0: _enum_names(MovingState)},
    ),
    Command(
        name="end_ride_button", usage="end_ride_button <on|off>", handler=cmd_end_ride_button, min_args=1,
        arg_completions={0: sorted(["off", "on"])},
    ),
    Command(
        name="ride_stats", usage="ride_stats <dist> [elev] [spd] [time]", handler=cmd_ride_stats, min_args=1,
    ),
]
