"""System commands (help, quit, exit)."""

from __future__ import annotations

from . import Command


COMMANDS: list[Command] = [
    Command(name="help", usage="help", handler=None, needs_connection=False),
    Command(name="quit", usage="quit", handler=None, needs_connection=False, aliases=["exit"]),
]
