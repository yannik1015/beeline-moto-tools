"""Device info commands."""

from __future__ import annotations

from ..ble import protocol as proto
from . import Command, CommandContext


async def cmd_battery(ctx: CommandContext, args: list[str]) -> None:
    level = await ctx.conn.read_battery()
    if level is not None:
        ctx.log_info(f"Battery: {level}%")


async def cmd_firmware(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send_and_wait(proto.get_firmware_version())


async def cmd_hardware(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send_and_wait(proto.get_hardware_version())


async def cmd_device_id(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send_and_wait(proto.get_device_id())


async def cmd_mac(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send_and_wait(proto.get_mac_address())


async def cmd_charge(ctx: CommandContext, args: list[str]) -> None:
    await ctx.conn.send_and_wait(proto.get_charge_status())


COMMANDS: list[Command] = [
    Command(name="battery", usage="battery", handler=cmd_battery),
    Command(name="firmware", usage="firmware", handler=cmd_firmware),
    Command(name="hardware", usage="hardware", handler=cmd_hardware),
    Command(name="device_id", usage="device_id", handler=cmd_device_id),
    Command(name="mac", usage="mac", handler=cmd_mac),
    Command(name="charge", usage="charge", handler=cmd_charge),
]
