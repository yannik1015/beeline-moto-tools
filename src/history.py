"""Persistent command history for the Beeline TUI."""

from pathlib import Path

DEFAULT_HISTORY_PATH = Path.home() / ".beeline" / "history"
MAX_HISTORY = 500


class CommandHistory:
    """Manages a persistent list of commands with up/down navigation."""

    def __init__(self, path: Path = DEFAULT_HISTORY_PATH, max_entries: int = MAX_HISTORY):
        self.path = path
        self.max_entries = max_entries
        self.entries: list[str] = []
        self._nav_index: int | None = None
        self._load()

    def _load(self) -> None:
        try:
            text = self.path.read_text()
            self.entries = [line for line in text.splitlines() if line.strip()]
        except FileNotFoundError:
            self.entries = []

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("\n".join(self.entries) + "\n" if self.entries else "")

    def append(self, command: str) -> None:
        command = command.strip()
        if not command:
            return
        if self.entries and self.entries[-1] == command:
            return
        self.entries.append(command)
        if len(self.entries) > self.max_entries:
            self.entries = self.entries[-self.max_entries:]
        self._save()
        self._nav_index = None

    def navigate_up(self) -> str | None:
        if not self.entries:
            return None
        if self._nav_index is None:
            self._nav_index = len(self.entries) - 1
        elif self._nav_index > 0:
            self._nav_index -= 1
        return self.entries[self._nav_index]

    def navigate_down(self) -> str | None:
        if self._nav_index is None:
            return None
        self._nav_index += 1
        if self._nav_index >= len(self.entries):
            self._nav_index = None
            return None
        return self.entries[self._nav_index]

    def reset_navigation(self) -> None:
        self._nav_index = None
