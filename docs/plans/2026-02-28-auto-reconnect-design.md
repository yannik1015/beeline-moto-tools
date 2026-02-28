# Auto-Reconnect on Startup

## Overview

Remember the most recently connected Beeline device and automatically reconnect on CLI startup.

## Config File

Location: `~/.beeline/config.json`

```json
{"last_device": {"address": "716E51CA-...", "name": "Moto II D459"}}
```

## Behavior

1. **Startup:** If config has a `last_device`, scan for that address. If found, connect. Print progress (`Reconnecting to Moto II D459...`). On failure, drop to normal prompt.
2. **On connect:** Save device address + name to config after every successful connection.
3. **`forget` command:** Clears the saved device.
4. **`connect` with no args:** Check saved device before falling back to scan-and-auto-select.

## Implementation

**New module: `src/config.py`**
- `load_config() -> dict` — reads `~/.beeline/config.json`, returns `{}` if missing
- `save_last_device(address: str, name: str)` — writes/updates config
- `clear_last_device()` — removes `last_device` key from config

**Changes to `src/cli.py`:**
- Before REPL loop: load config, attempt reconnect if saved device exists
- After successful `connect`: call `save_last_device()`
- Add `forget` command handler
- Update help text
