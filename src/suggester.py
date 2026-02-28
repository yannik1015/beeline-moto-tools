"""Custom Textual Suggester for Beeline TUI commands."""

from textual.suggester import Suggester

from .completions import COMMANDS, ARG_COMPLETIONS


class CommandSuggester(Suggester):
    """Suggests command names and argument values based on prefix matching."""

    def __init__(self):
        super().__init__(use_cache=False, case_sensitive=False)

    async def get_suggestion(self, value: str) -> str | None:
        lower = value.lower()
        parts = lower.split()

        if not parts or (len(parts) == 1 and not value.endswith(" ")):
            # Completing a command name
            prefix = lower
            for cmd in COMMANDS:
                if cmd.startswith(prefix):
                    suffix = cmd[len(prefix):]
                    # Match the user's casing style
                    if value.isupper():
                        suffix = suffix.upper()
                    return value + suffix
            return None

        # Completing an argument
        cmd = parts[0]
        # Determine which argument we're completing
        # parts[1:] are the args typed so far
        # If value ends with space, user is starting a new arg
        if value.endswith(" "):
            arg_index = len(parts) - 1
            arg_prefix = ""
        else:
            arg_index = len(parts) - 2
            arg_prefix = parts[-1]

        candidates = ARG_COMPLETIONS.get((cmd, arg_index))
        if not candidates:
            return None

        for candidate in candidates:
            if candidate.startswith(arg_prefix):
                # Build full suggestion preserving what was typed
                prefix_text = value[:len(value) - len(arg_prefix)] if arg_prefix else value
                return prefix_text + candidate
        return None
