"""Command registry for the Beeline TUI.

Defines Command/CommandContext dataclasses, assembles REGISTRY from category
modules, and builds COMMAND_MAP for dispatch + completion helpers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..ble.connection import BeelineConnection


@dataclass
class CommandContext:
    """Thin context passed to command handlers — no BeelineApp dependency."""

    conn: BeelineConnection
    log_info: Callable[[str], None]
    log_error: Callable[[str], None]
    # async (junction, exit_number, road_ref) -> None: set by the app when a
    # navigation session is streaming; lets `junction` steer the live session
    # instead of sending one frame that the session would overwrite next tick.
    nav_junction_override: Callable | None = None


@dataclass
class Command:
    name: str
    usage: str
    handler: Callable | None = None
    min_args: int = 0
    needs_connection: bool = True
    aliases: list[str] = field(default_factory=list)
    arg_completions: dict[int, list[str]] = field(default_factory=dict)


# Import category modules to populate REGISTRY.
from .device import COMMANDS as _device
from .navigation import COMMANDS as _navigation
from .ride import COMMANDS as _ride
from .misc import COMMANDS as _misc
from .system import COMMANDS as _system

REGISTRY: list[Command] = _device + _navigation + _ride + _misc + _system

COMMAND_MAP: dict[str, Command] = {}
for _cmd in REGISTRY:
    COMMAND_MAP[_cmd.name] = _cmd
    for _alias in _cmd.aliases:
        COMMAND_MAP[_alias] = _cmd


def get_command_names() -> list[str]:
    """Sorted list of all command names and aliases."""
    names: set[str] = set()
    for cmd in REGISTRY:
        names.add(cmd.name)
        names.update(cmd.aliases)
    return sorted(names)


def get_arg_completions() -> dict[tuple[str, int], list[str]]:
    """Map of (command_or_alias, arg_index) -> sorted value list."""
    result: dict[tuple[str, int], list[str]] = {}
    for cmd in REGISTRY:
        for idx, values in cmd.arg_completions.items():
            result[(cmd.name, idx)] = values
            for alias in cmd.aliases:
                result[(alias, idx)] = values
    return result
