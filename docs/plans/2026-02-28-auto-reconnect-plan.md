# Auto-Reconnect Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Remember the last connected Beeline device and auto-reconnect on CLI startup.

**Architecture:** New `src/config.py` module handles reading/writing `~/.beeline/config.json`. The CLI loads config on startup, attempts reconnect if a saved device exists, and saves device info after each successful connection. A `forget` command clears saved state.

**Tech Stack:** Python stdlib (`json`, `pathlib`), existing `bleak` scanner.

---

### Task 1: Create `src/config.py` with tests

**Files:**
- Create: `src/config.py`
- Create: `tests/test_config.py`

**Step 1: Write failing tests**

```python
"""Tests for config persistence."""

import json
from pathlib import Path

from src.config import load_config, save_last_device, clear_last_device


class TestLoadConfig:
    def test_missing_file(self, tmp_path):
        result = load_config(tmp_path / "config.json")
        assert result == {}

    def test_valid_file(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text(json.dumps({"last_device": {"address": "ABC", "name": "Dev"}}))
        result = load_config(cfg)
        assert result == {"last_device": {"address": "ABC", "name": "Dev"}}

    def test_corrupt_file(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text("not json")
        result = load_config(cfg)
        assert result == {}


class TestSaveLastDevice:
    def test_creates_dir_and_file(self, tmp_path):
        cfg = tmp_path / "subdir" / "config.json"
        save_last_device("ADDR-123", "My Device", cfg)
        data = json.loads(cfg.read_text())
        assert data["last_device"]["address"] == "ADDR-123"
        assert data["last_device"]["name"] == "My Device"

    def test_preserves_other_keys(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text(json.dumps({"other": "value"}))
        save_last_device("ADDR", "Dev", cfg)
        data = json.loads(cfg.read_text())
        assert data["other"] == "value"
        assert data["last_device"]["address"] == "ADDR"


class TestClearLastDevice:
    def test_removes_key(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text(json.dumps({"last_device": {"address": "X", "name": "Y"}, "other": 1}))
        clear_last_device(cfg)
        data = json.loads(cfg.read_text())
        assert "last_device" not in data
        assert data["other"] == 1

    def test_missing_file_noop(self, tmp_path):
        cfg = tmp_path / "config.json"
        clear_last_device(cfg)  # should not raise
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_config.py -v`
Expected: ImportError — `src.config` doesn't exist yet.

**Step 3: Implement `src/config.py`**

```python
"""Persistent config for the Beeline CLI."""

import json
from pathlib import Path

DEFAULT_CONFIG_PATH = Path.home() / ".beeline" / "config.json"


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> dict:
    """Load config from JSON file. Returns {} if missing or corrupt."""
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_last_device(address: str, name: str, path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Save last connected device to config."""
    path.parent.mkdir(parents=True, exist_ok=True)
    config = load_config(path)
    config["last_device"] = {"address": address, "name": name}
    path.write_text(json.dumps(config, indent=2) + "\n")


def clear_last_device(path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Remove saved device from config."""
    config = load_config(path)
    if "last_device" in config:
        del config["last_device"]
        path.write_text(json.dumps(config, indent=2) + "\n")
```

**Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_config.py -v`
Expected: All 7 tests PASS.

**Step 5: Commit**

```bash
gt create -am "feat: add config module for device persistence"
```

---

### Task 2: Auto-reconnect on startup

**Files:**
- Modify: `src/cli.py:3-9` (imports)
- Modify: `src/cli.py:95-100` (startup logic in `main()`)

**Step 1: Add imports to `src/cli.py`**

Add after existing imports (line 9):

```python
from .config import load_config, save_last_device, clear_last_device
```

**Step 2: Add auto-reconnect logic at start of `main()`**

Replace lines 95-100 of `src/cli.py` with:

```python
async def main() -> None:
    conn: BeelineConnection | None = None
    last_scan: dict[str, "BLEDevice"] = {}

    print("Beeline Moto II CLI")
    print("Type 'help' for commands, 'quit' to exit.\n")

    # Auto-reconnect to last device
    config = load_config()
    last_device = config.get("last_device")
    if last_device:
        addr = last_device["address"]
        name = last_device.get("name", addr)
        print(f"Reconnecting to {name}...")
        try:
            devices = await find_beelines(timeout=5.0)
            match = next((d for d in devices if d.address == addr), None)
            if match:
                conn = BeelineConnection(match)
                await conn.connect()
            else:
                print(f"Device not found. Starting normally.\n")
        except Exception as e:
            print(f"Auto-reconnect failed: {e}\n")
```

**Step 3: Run manually to verify**

Run: `python beeline.py`
Expected: With no config file yet, should start normally (no reconnect attempt).

**Step 4: Commit**

```bash
gt create -am "feat: auto-reconnect to last device on startup"
```

---

### Task 3: Save device on connect + add `forget` command

**Files:**
- Modify: `src/cli.py:138-158` (connect handler)
- Modify: `src/cli.py:12-58` (HELP_TEXT)
- Insert new elif block for `forget` command

**Step 1: Save device after successful connect**

After line 158 (`await conn.connect()`), add:

```python
                # Save for auto-reconnect
                if hasattr(addr, "address"):
                    save_last_device(addr.address, addr.name or addr.address)
                else:
                    save_last_device(str(addr), str(addr))
```

**Step 2: Add `forget` command handler**

Add after the `disconnect` elif block (after line 165):

```python
            elif cmd == "forget":
                clear_last_device()
                print("Saved device cleared.")
```

**Step 3: Update HELP_TEXT**

Add under the Connection section:

```
    forget                     Clear saved device (disable auto-reconnect)
```

**Step 4: Test manually**

1. Run `python beeline.py`, connect to a device — verify `~/.beeline/config.json` is created with address/name.
2. Restart CLI — verify it auto-reconnects.
3. Run `forget` — verify config is cleared.
4. Restart CLI — verify no reconnect attempt.

**Step 5: Commit**

```bash
gt create -am "feat: save device on connect, add forget command"
```

---

### Task 4: Use saved device as default for `connect` with no args

**Files:**
- Modify: `src/cli.py:142-156` (connect handler, no-args branch)

**Step 1: Update connect no-args logic**

Replace the current no-args branch (lines 144-156) with:

```python
                else:
                    # Try saved device first
                    config = load_config()
                    saved = config.get("last_device")
                    if saved:
                        print(f"Connecting to saved device: {saved.get('name', saved['address'])}...")
                        devices = await find_beelines(timeout=5.0)
                        match = next((d for d in devices if d.address == saved["address"]), None)
                        if match:
                            addr = match
                        else:
                            print("Saved device not found. Scanning...")
                            if not devices:
                                print("No Beeline devices found.")
                                continue
                            if len(devices) == 1:
                                addr = devices[0]
                                print(f"Auto-selecting: {devices[0].name} [{devices[0].address}]")
                            else:
                                print("Multiple devices found. Specify address:")
                                for i, d in enumerate(devices):
                                    print(f"  {i}: {d.name} [{d.address}]")
                                continue
                    else:
                        devices = await find_beelines()
                        if not devices:
                            print("No Beeline devices found.")
                            continue
                        if len(devices) == 1:
                            addr = devices[0]
                            print(f"Auto-selecting: {devices[0].name} [{devices[0].address}]")
                        else:
                            print("Multiple devices found. Specify address:")
                            for i, d in enumerate(devices):
                                print(f"  {i}: {d.name} [{d.address}]")
                            continue
```

**Step 2: Test manually**

1. Connect to a device (saves to config).
2. Disconnect.
3. Type `connect` with no args — should reconnect to saved device without full 10s scan.

**Step 3: Commit**

```bash
gt create -am "feat: use saved device as default for connect command"
```
