# TUI Tab Completion & Command History — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add command/argument tab completion (ghost text) and persistent command history (up/down arrows) to the Beeline TUI.

**Architecture:** Custom `Suggester` subclass provides context-aware completions (commands + enum argument values). Custom `Input` subclass adds Tab-to-accept and up/down history navigation. History persists to `~/.beeline/history`.

**Tech Stack:** Textual `Suggester` API, Textual `Input` widget subclass. No new dependencies.

---

### Task 1: Command list and argument completion map

Extract the command names and per-command argument value lists into a data structure that both the suggester and tests can use.

**Files:**
- Create: `src/completions.py`
- Test: `tests/test_completions.py`

**Step 1: Write the failing test**

```python
# tests/test_completions.py
from src.completions import COMMANDS, ARG_COMPLETIONS


class TestCompletionData:
    def test_commands_is_nonempty_list_of_strings(self):
        assert isinstance(COMMANDS, list)
        assert len(COMMANDS) > 30
        assert all(isinstance(c, str) for c in COMMANDS)

    def test_commands_sorted(self):
        assert COMMANDS == sorted(COMMANDS)

    def test_common_commands_present(self):
        for cmd in ("scan", "connect", "disconnect", "bearing", "screen", "help", "quit"):
            assert cmd in COMMANDS

    def test_arg_completions_has_screen(self):
        completions = ARG_COMPLETIONS.get(("screen", 0))
        assert completions is not None
        assert "navigation" in completions

    def test_arg_completions_has_junction(self):
        completions = ARG_COMPLETIONS.get(("junction", 0))
        assert completions is not None
        assert "turn_left" in completions

    def test_arg_completions_has_backlight(self):
        completions = ARG_COMPLETIONS.get(("backlight", 0))
        assert set(completions) == {"on", "off"}

    def test_arg_completions_screen_v3_both_args(self):
        loops = ARG_COMPLETIONS.get(("screen_v3", 0))
        screens = ARG_COMPLETIONS.get(("screen_v3", 1))
        assert loops is not None and screens is not None
        assert "arrow_navigation" in loops
        assert "map_navigation" in screens
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_completions.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.completions'`

**Step 3: Write minimal implementation**

```python
# src/completions.py
"""Command names and argument value lists for TUI tab completion."""

from . import protocol as proto

# Sorted list of all TUI command names.
COMMANDS = sorted([
    "anticipation", "app_status", "backlight", "battery", "bearing", "beep",
    "charge", "connect", "destination", "destinations", "disconnect",
    "distance", "distance_to_dest", "device_id", "end_ride", "end_ride_button",
    "eta", "exit", "firmware", "forget", "gps_bearing", "hardware", "help",
    "junction", "led", "log", "mac", "moving_state", "nav_overlay",
    "notification", "phone_battery", "quit", "raw", "reboot", "ride_stats",
    "route_progress", "route_status", "scan", "screen", "screen_v3", "setting",
    "speed", "speed_limit", "start_ride", "time_remaining", "waypoint",
])


def _enum_names(enum_cls: type) -> list[str]:
    return sorted(m.name.lower() for m in enum_cls)


# Map of (command, arg_index) → sorted list of valid values.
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
    ("eta", 0): ["clear"],
    ("scan", 0): ["all"],
}
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_completions.py -v`
Expected: all PASS

**Step 5: Commit**

```bash
git add src/completions.py tests/test_completions.py
git commit -m "Add completion data for TUI command/argument tab completion"
```

---

### Task 2: CommandSuggester

Implement the custom `Suggester` subclass that provides ghost-text completions.

**Files:**
- Create: `src/suggester.py`
- Test: `tests/test_suggester.py`

**Step 1: Write the failing test**

```python
# tests/test_suggester.py
import pytest
from src.suggester import CommandSuggester


@pytest.fixture
def suggester():
    return CommandSuggester()


class TestCommandCompletion:
    @pytest.mark.asyncio
    async def test_empty_input(self, suggester):
        result = await suggester.get_suggestion("")
        # Empty input — suggest first command alphabetically
        assert result == "anticipation"

    @pytest.mark.asyncio
    async def test_prefix_match(self, suggester):
        result = await suggester.get_suggestion("bear")
        assert result == "bearing"

    @pytest.mark.asyncio
    async def test_exact_match_no_suggestion(self, suggester):
        # Exact command typed — no ghost text (user will type space next)
        result = await suggester.get_suggestion("bearing")
        assert result == "bearing"

    @pytest.mark.asyncio
    async def test_no_match(self, suggester):
        result = await suggester.get_suggestion("zzz")
        assert result is None

    @pytest.mark.asyncio
    async def test_case_insensitive(self, suggester):
        result = await suggester.get_suggestion("BEAR")
        assert result == "BEARING"


class TestArgumentCompletion:
    @pytest.mark.asyncio
    async def test_screen_arg(self, suggester):
        result = await suggester.get_suggestion("screen nav")
        assert result == "screen navigation"

    @pytest.mark.asyncio
    async def test_backlight_arg(self, suggester):
        result = await suggester.get_suggestion("backlight o")
        assert result == "backlight off"

    @pytest.mark.asyncio
    async def test_screen_v3_second_arg(self, suggester):
        result = await suggester.get_suggestion("screen_v3 idle arr")
        assert result == "screen_v3 idle arrow_navigation"

    @pytest.mark.asyncio
    async def test_no_completions_for_numeric_arg(self, suggester):
        result = await suggester.get_suggestion("bearing 1")
        assert result is None

    @pytest.mark.asyncio
    async def test_scan_all(self, suggester):
        result = await suggester.get_suggestion("scan a")
        assert result == "scan all"
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_suggester.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.suggester'`

**Step 3: Write minimal implementation**

```python
# src/suggester.py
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
                    # Preserve user's original casing for typed portion
                    return value + cmd[len(prefix):]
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
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_suggester.py -v`
Expected: all PASS

**Step 5: Commit**

```bash
git add src/suggester.py tests/test_suggester.py
git commit -m "Add CommandSuggester for ghost-text tab completion"
```

---

### Task 3: Command history (persistence layer)

Implement history load/save/append, separate from the UI widget.

**Files:**
- Create: `src/history.py`
- Test: `tests/test_history.py`

**Step 1: Write the failing test**

```python
# tests/test_history.py
from pathlib import Path

from src.history import CommandHistory


class TestCommandHistory:
    def test_empty_history(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        assert h.entries == []

    def test_append_and_read(self, tmp_path):
        path = tmp_path / "history"
        h = CommandHistory(path)
        h.append("scan")
        h.append("connect")
        assert h.entries == ["scan", "connect"]
        # Verify persistence
        h2 = CommandHistory(path)
        assert h2.entries == ["scan", "connect"]

    def test_skip_consecutive_duplicates(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        h.append("scan")
        h.append("scan")
        h.append("connect")
        h.append("scan")
        assert h.entries == ["scan", "connect", "scan"]

    def test_skip_blank(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        h.append("")
        h.append("  ")
        assert h.entries == []

    def test_cap_at_max(self, tmp_path):
        h = CommandHistory(tmp_path / "history", max_entries=5)
        for i in range(10):
            h.append(f"cmd{i}")
        assert len(h.entries) == 5
        assert h.entries[0] == "cmd5"
        assert h.entries[-1] == "cmd9"

    def test_creates_parent_dirs(self, tmp_path):
        path = tmp_path / "sub" / "dir" / "history"
        h = CommandHistory(path)
        h.append("test")
        assert path.exists()

    def test_navigate_up_down(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        h.append("first")
        h.append("second")
        h.append("third")

        assert h.navigate_up() == "third"
        assert h.navigate_up() == "second"
        assert h.navigate_up() == "first"
        assert h.navigate_up() == "first"  # stays at oldest

        assert h.navigate_down() == "second"
        assert h.navigate_down() == "third"
        assert h.navigate_down() is None  # past end = clear
        assert h.navigate_down() is None  # stays at end

    def test_reset_navigation(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        h.append("one")
        h.append("two")
        h.navigate_up()
        h.navigate_up()
        h.reset_navigation()
        assert h.navigate_up() == "two"
```

**Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_history.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.history'`

**Step 3: Write minimal implementation**

```python
# src/history.py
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
```

**Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_history.py -v`
Expected: all PASS

**Step 5: Commit**

```bash
git add src/history.py tests/test_history.py
git commit -m "Add persistent command history with up/down navigation"
```

---

### Task 4: CommandInput widget and wire into BeelineApp

Subclass `Input` to add Tab-accept and up/down history, then wire everything into the TUI.

**Files:**
- Modify: `src/cli.py`

**Step 1: Add imports at top of `src/cli.py`**

Add after the existing imports (line 18):

```python
from .suggester import CommandSuggester
from .history import CommandHistory
```

**Step 2: Add CommandInput class**

Add after the `parse_route_status` function (after line 187), before `class HelpScreen`:

```python
class CommandInput(Input):
    """Input widget with tab-accept and command history navigation."""

    def __init__(self, history: CommandHistory, **kwargs):
        super().__init__(**kwargs)
        self.history = history
        self._saved_value: str = ""

    def _on_key(self, event) -> None:
        if event.key == "tab" and self._suggestion:
            event.prevent_default()
            event.stop()
            self.value = self._suggestion
            self.cursor_position = len(self.value)
        elif event.key == "up":
            event.prevent_default()
            event.stop()
            if self.history._nav_index is None:
                self._saved_value = self.value
            entry = self.history.navigate_up()
            if entry is not None:
                self.value = entry
                self.cursor_position = len(self.value)
        elif event.key == "down":
            event.prevent_default()
            event.stop()
            entry = self.history.navigate_down()
            if entry is not None:
                self.value = entry
                self.cursor_position = len(self.value)
            else:
                self.value = self._saved_value
                self.cursor_position = len(self.value)
```

**Step 3: Update BeelineApp.__init__**

Change `__init__` (line 250) to create the history:

```python
def __init__(self):
    super().__init__()
    self.conn: BeelineConnection | None = None
    self.last_scan: dict = {}
    self.history = CommandHistory()
```

**Step 4: Update compose() to use CommandInput**

Replace line 261:
```python
yield Input(placeholder="Type a command...", id="command-input")
```
with:
```python
yield CommandInput(
    self.history,
    placeholder="Type a command...",
    id="command-input",
    suggester=CommandSuggester(),
)
```

**Step 5: Update on_mount() to focus CommandInput**

Change line 264:
```python
self.query_one(Input).focus()
```
to:
```python
self.query_one(CommandInput).focus()
```

**Step 6: Update on_input_submitted() to save history**

In `on_input_submitted` (line 335), add history append and reset after checking for empty input. Replace the method:

```python
async def on_input_submitted(self, event: Input.Submitted) -> None:
    line = event.value.strip()
    event.input.clear()
    if not line:
        return
    self.history.append(line)
    self.history.reset_navigation()
    await self._dispatch(line)
```

**Step 7: Verify the TUI runs**

Run: `python -m src.cli` (or however the app is launched)
- Type `bear` and see `ing` ghost text appear
- Press Tab or right arrow to accept
- Type `screen ` and see a screen name suggestion
- Run a few commands, then press Up/Down to navigate history
- Quit and relaunch — history should persist

**Step 8: Commit**

```bash
git add src/cli.py
git commit -m "Wire tab completion and command history into TUI"
```

---

### Task 5: Install pytest-asyncio (if needed)

The suggester tests use `@pytest.mark.asyncio`. Ensure `pytest-asyncio` is available.

**Step 1: Check if already installed**

Run: `pip show pytest-asyncio`

**Step 2: If not installed, add it**

Run: `pip install pytest-asyncio`

**Step 3: Run full test suite**

Run: `python -m pytest tests/ -v`
Expected: all PASS

---

### Task 6: Final verification

**Step 1: Run full test suite**

Run: `python -m pytest tests/ -v`
Expected: all PASS

**Step 2: Manual smoke test**

Run the TUI and verify:
1. Type `sc` → ghost text shows `an` (completing to `scan`)
2. Tab accepts the suggestion
3. Type `screen ` → ghost text suggests first screen name
4. Run `scan`, `connect`, `battery`
5. Press Up → shows `battery`, Up again → `connect`, Up → `scan`
6. Press Down → `connect`, Down → `battery`, Down → clears input
7. Quit and relaunch — Up shows `battery` (persisted)

**Step 3: Commit (if any fixups needed)**
