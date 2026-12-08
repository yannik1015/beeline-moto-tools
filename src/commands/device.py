"""Device info commands."""

from __future__ import annotations

from ..ble import protocol as proto
from ..ble.models import ALL_MODELS, BeelineModel, supports_elevation_graph, supports_waypoint_screen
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


def _format_model_status(ctx: CommandContext) -> None:
    caps = ctx.conn.capabilities
    fw = ctx.conn.firmware_version
    if caps is None:
        ctx.log_info("Model: unknown (use `model <name>` to set, e.g. `model moto`)")
    else:
        fw_str = str(fw) if fw else "unknown"
        ctx.log_info(
            f"Model: {caps.title} (id={caps.model.value}) firmware={fw_str} "
            f"dfu_prefix={caps.legacy_dfu_prefix or '-'}"
        )
        yes_no = lambda b: "yes" if b else "no"  # noqa: E731
        ctx.log_info(
            "  polyline={} moving_state={} led={} elevation_graph={} waypoint_screen={}".format(
                yes_no(caps.supports_polyline_interface),
                yes_no(caps.supports_moving_state),
                yes_no(caps.has_led),
                yes_no(supports_elevation_graph(caps.model, fw)),
                yes_no(supports_waypoint_screen(caps.model, fw)),
            )
        )
    if ctx.conn.model is None:
        names = ", ".join(m.name.lower() for m in BeelineModel)
        ctx.log_info(f"Known models: {names}")


async def cmd_model(ctx: CommandContext, args: list[str]) -> None:
    if not args or args[0] == "status":
        _format_model_status(ctx)
        return
    if args[0] == "auto":
        ctx.conn.set_model(None)
        ctx.log_info("Model detection reset to automatic.")
        return
    try:
        model = BeelineModel[args[0].upper()]
    except KeyError:
        ctx.log_error(f"Unknown model '{args[0]}' (try: {', '.join(m.name.lower() for m in BeelineModel)})")
        return
    ctx.conn.set_model(model)


COMMANDS: list[Command] = [
    Command(name="battery", usage="battery", handler=cmd_battery),
    Command(name="firmware", usage="firmware", handler=cmd_firmware),
    Command(name="hardware", usage="hardware", handler=cmd_hardware),
    Command(name="device_id", usage="device_id", handler=cmd_device_id),
    Command(name="mac", usage="mac", handler=cmd_mac),
    Command(name="charge", usage="charge", handler=cmd_charge),
    Command(
        name="model", usage="model [status|auto|<name>]", handler=cmd_model,
        needs_connection=False,
        arg_completions={1: ["status", "auto", *(m.name.lower() for m in BeelineModel)]},
    ),
]
