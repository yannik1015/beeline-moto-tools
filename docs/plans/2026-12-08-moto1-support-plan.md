# Moto 1 (classic-generation devices) support — plan

## Goal

Make the CLI work with the original Beeline Moto ("Moto 1") and the other
classic-generation models (Moto Metal, Moto Triumph, Moto Louis, Velo), not
just the Moto II. Moto 1 support was verified against Beeline Android APK
**v4.2.9196** (class `w11`, the model enum prior art documents as
`co.beeline.device.q`).

## Findings driving the design

1. The command set is shared (ids 0–43), but the app gates which commands a
   model actually accepts via per-model capability flags. For MOTO (id=2,
   legacy DFU prefix `MotoUp`):
   `supportsPolylineInterface=false`, `supportsMovingState=false`,
   `hasLed=false`, `supportsPipsInCompassMode=false`,
   `supportsAutoBrightness=false`, `hasOdometer=false`,
   `elevationGraphSupportedVersion=null`.
   So SET_POLYLINE, SET_MOVING_STATE, SET_LED, SET_ELEVATION_DATA,
   SET_CLIMB_STATE and SET_DESTINATIONS are Moto II / Velo 2 (and Bosch)
   features. Classic Moto screens are driven by the SET_SCREEN **V2** variant
   (single byte) — already implemented as `set_screen()`.
2. Each model carries a constant `prn` int (MOTO=`261134552`,
   VELO=`267425984`, VELO2=`68444216`, MOTO2=`17063996`,
   MOTO_LOUIS=`261134556`, BOSCH=`226779260`) — a likely fingerprint for
   device identification, pending confirmation against a live
   HARDWARE_VERSION capture.
3. The model capability matrix re-extracted from 4.2.9196 (`w11`) matches
   `apk-analysis/ride-ble-analysis/device-capabilities-and-flags.md` exactly
   (MOTO2 waypoint screen gate 4.1.0, elevation graph gate null; VELO also
   has `supportsPolylineInterface=false`). Notable for Moto 1: classic Motos
   have `supportsAlerts=false` but `supportsPipsInCompassMode=true`.
4. Street names in SET_JUNCTION_INDICATOR are plain UTF-8 (no custom charset)
   validated by the app against `[A-Za-z0-9\s.,-:/\\()½¼¾]*` and truncated to
   10 **characters**. Upstream `set_junction_indicator` truncated by char but
   then encoded to up to 20 bytes, and did not filter the charset.

## Changes

- `src/ble/models.py` (new): `FirmwareVersion` (parse/compare, gates compare
  major/minor only), `BeelineModel` enum (firmware model ids), 
  `ModelCapabilities` dataclass + matrix for all 8 models, firmware gate
  helpers (`supports_waypoint_screen`, `supports_elevation_graph`, …), and
  `command_availability(model, firmware, command)` returning a human-readable
  denial reason or `None`.
- `src/ble/protocol.py`: `_sanitize_road_ref()` (charset filter + 10-char cap
  + UTF-8 byte safety) used by `set_junction_indicator`.
- `src/ble/connection.py`: store detected `firmware_version`; `send()` logs a
  non-fatal warning when a command is unavailable on the connected model
  (warn-only so exploration/debugging stays possible).
- `src/commands/device.py`: new `model` command printing detected model,
  firmware and capability summary.
- Tests: `tests/test_models.py`, junction-sanitizer cases in
  `tests/test_protocol.py`.
- Docs: README feature note + supported devices; capability doc erratum.

## Non-goals / open items (need live Moto 1 capture)

> **Update 2026-12-08 — first live run on a real Moto 1 (fw 4.3.773,
> `BeelineMoto F48E`):** the whole navigation command subset above rendered
> and the device acknowledged ride start/end (`0B 01` RIDE_START, screen
> change to RIDE_SUMMARY). `GET_HARDWARE_VERSION` returns `product=2` =
> model id, so model auto-identification uses the hardware payload
> (primary) and advertised name (fallback). `GET_DEVICE_UNIQUE_IDENTIFIER`
> returns FFFFFFFF on this device.

- Confirm the `prn` int is exposed by GET_HARDWARE_VERSION so
  model→PRN auto-identification can be trusted.
- Confirm which SET_SCREEN variants Moto 1 firmware rejects in practice.
- Command gating is intentionally warn-only; hard-blocking would break
  experimentation on unknown firmware.
