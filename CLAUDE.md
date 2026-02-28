## Project Overview

CLI tool for communicating with a Beeline Moto II navigation device over BLE. The protocol was reverse-engineered from the Android app.

## Key Directories

- `src/` — Python source: CLI, TUI, BLE protocol, connection handling, scanner
- `tests/` — Test suite
- `apk-analysis/` — Reverse engineering workspace for the Beeline Android APK
  - `apk/` — Raw APK file (gitignored)
  - `decompiled/` — jadx output: `sources/` (Java) and `resources/` (XML, assets). Classes are obfuscated (single-letter package/class names).
  - `gatt-profile.md` — Documented BLE GATT services, characteristics, and wire protocol
  - `spinner-investigation.md` — Investigation notes on navigation spinner behaviour
  - `README.md` — How to set up jadx and decompile the APK
- `docs/plans/` — Implementation plans

## Git Workflow

Do not use Graphite. Commit directly to `main` using standard git commands.
