"""Miscellaneous commands."""

from __future__ import annotations

from ..ble import protocol as proto
from . import Command, CommandContext


async def cmd_backlight(ctx: CommandContext, args: list[str]) -> None:
    on = args[0].lower() in ("on", "1", "true", "yes")
    await ctx.conn.send(proto.set_backlight(on))


async def cmd_beep(ctx: CommandContext, args: list[str]) -> None:
    count = int(args[0]) if len(args) > 0 else 1
    on_dur = int(args[1]) if len(args) > 1 else 50
    off_dur = int(args[2]) if len(args) > 2 else 50
    await ctx.conn.send(proto.play_beeps(count, on_dur, off_dur))


async def cmd_led(ctx: CommandContext, args: list[str]) -> None:
    if len(args) < 4:
        ctx.log_info("Usage: led <effect> <r> <g> <b> [count] [transition]")
        return
    fx = int(args[0])
    r, g, b = int(args[1]), int(args[2]), int(args[3])
    count = int(args[4]) if len(args) > 4 else 1
    trans = int(args[5]) if len(args) > 5 else 0
    await ctx.conn.send(proto.set_led(fx, r, g, b, count, trans))


async def cmd_phone_battery(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_phone_battery_level(int(args[0])))


async def cmd_setting(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.set_setting(int(args[0]), int(args[1])))


async def cmd_reboot(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send(proto.reboot())


async def cmd_raw(ctx: CommandContext, args: list[str]) -> None:
    hex_str = "".join(args)
    data = bytes.fromhex(hex_str)
    ctx.log_info(f"Sending: {proto.format_command(data)}")
    await ctx.conn.send(data)


async def cmd_destination(ctx: CommandContext, args: list[str]) -> None:
    name = " ".join(args)
    packets = proto.set_destinations([(1, 1, name)])
    ctx.log_info(f"Sending destination: {name} ({len(packets)} packets)")
    await ctx.conn.send_framed(packets)


async def cmd_destinations(ctx: CommandContext, args: list[str]) -> None:
    dests = [(1, i + 1, name) for i, name in enumerate(args)]
    packets = proto.set_destinations(dests)
    ctx.log_info(f"Sending {len(dests)} destination(s) ({len(packets)} packets)")
    await ctx.conn.send_framed(packets)


COMMANDS: list[Command] = [
    Command(
        name="broadcasts",
        usage="broadcasts <on|off>",
        handler=None,
        min_args=1,
        needs_connection=False,
        arg_completions={0: sorted(["off", "on"])},
    ),
    Command(
        name="backlight", usage="backlight <on|off>", handler=cmd_backlight, min_args=1,
        arg_completions={0: sorted(["off", "on"])},
    ),
    Command(name="beep", usage="beep [count] [on] [off]", handler=cmd_beep),
    Command(name="led", usage="led <fx> <r> <g> <b>", handler=cmd_led),
    Command(name="phone_battery", usage="phone_battery <0-100>", handler=cmd_phone_battery, min_args=1),
    Command(
        name="geomagnetics",
        usage="geomagnetics <decl> <incl> <field>",
        handler=None,
        min_args=3,
    ),
    Command(
        name="geomagnetics_provider",
        usage="geomagnetics_provider <auto|manual|macos|helper>",
        handler=None,
        min_args=1,
        needs_connection=False,
        arg_completions={0: sorted(["auto", "helper", "macos", "manual"])},
    ),
    Command(
        name="geomagnetics_status",
        usage="geomagnetics_status",
        handler=None,
        needs_connection=False,
    ),
    Command(
        name="geomagnetics_location",
        usage="geomagnetics_location <lat> <lon> [alt_m]",
        handler=None,
        min_args=2,
        needs_connection=False,
    ),
    Command(name="setting", usage="setting <type> <value>", handler=cmd_setting, min_args=2),
    Command(name="reboot", usage="reboot", handler=cmd_reboot),
    Command(name="raw", usage="raw <hex bytes>", handler=cmd_raw, min_args=1),
    Command(name="log", usage="log", handler=None),
    Command(name="destination", usage="destination <name>", handler=cmd_destination, min_args=1),
    Command(name="destinations", usage="destinations <n1> [n2]...", handler=cmd_destinations, min_args=1),
]
