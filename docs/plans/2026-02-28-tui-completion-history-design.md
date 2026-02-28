# TUI Tab Completion & Command History

## Goal

Add command tab completion (with argument value suggestions) and persistent command history (up/down arrow) to the Beeline TUI.

## Approach

Use Textual's built-in `Suggester` API for ghost-text completions and a custom `Input` subclass for history navigation. No extra dependencies.

## Components

### CommandSuggester (Suggester subclass)

Context-aware prefix matching:

- **Command position:** suggests from the full command list (~41 commands)
- **Argument position:** suggests from that command's known enum/value set

Argument completion map:

| Command | Arg position | Completes from |
|---------|-------------|---------------|
| `screen` | 1 | `proto.Screen` |
| `screen_v3` | 1 | `proto.ScreenLoop` |
| `screen_v3` | 2 | `proto.LoopScreen` |
| `junction` | 1 | `proto.Junction` |
| `nav_overlay` | 1 | `proto.NavOverlay` |
| `notification` | 1 | `proto.NotificationType` |
| `moving_state` | 1 | `proto.MovingState` |
| `route_status` | 1 | `proto.RouteStatus` |
| `app_status` | 1 | `fg`, `bg` |
| `backlight` | 1 | `on`, `off` |
| `end_ride_button` | 1 | `on`, `off` |
| `start_ride` | 1 | `arrow`, `map` |
| `led` | 1 | LED effect names |
| `setting` | 1 | Setting type names |

Matching: prefix-based, case-insensitive. Returns first alphabetical match.

### CommandInput (Input subclass)

- **Tab** → accept current suggestion (alias for right-arrow accept behavior)
- **Up** → recall previous command from history
- **Down** → move forward in history, or clear input at end

History index resets on command submission.

### Persistent History

- File: `~/.config/beeline/history`
- Format: one command per line
- Loaded on app startup, appended after each command dispatch
- Skip consecutive duplicates
- Capped at 500 lines

### Changes to cli.py

- Replace `Input(...)` with `CommandInput(...)` in `compose()`
- Add `CommandSuggester` and `CommandInput` classes
- Append to history in `on_input_submitted`
- Load history in `on_mount`
