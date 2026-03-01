# Ride Flow Implementation Plan (CLI)

Goal: adjust the CLI ride start/end behavior to more closely mimic the app’s documented ride flow.

## Actionable Steps

1. Baseline current ride sequences
- Review `src/tui/app.py` `_run_start_ride_sequence` and `_run_end_ride_sequence`.
- Confirm current ordering and delays (screen, ride status, moving state, end-ride confirmation).

2. Introduce ride-flow orchestration helpers
- Add a small helper layer (module or methods) that owns sequencing and gating, leaving one-shot commands unchanged.
- Define entry points: `start_ride_sequence(...)` and `end_ride_sequence(...)`.

3. Implement display-ready gate (best-available proxy)
- Add `wait_for_display_ready(...)` in the sequence layer.
- If no explicit RX/ACK is available, log and continue after a best-effort wait.
- Replace the fixed sleep in start sequence with this gate.

4. Add firmware-specific delay gate
- Apply 500ms delay **only** for firmware `4.2.x` (major/minor range `[4.2.0, 4.3.0)`).
- Derive firmware version from cached device info; if missing, skip delay and log.

5. Add alignment overlay option
- Add an opt-in or first-run flag to show `NAVIGATION_ALIGNMENT` before navigation screen.
- Await confirmation or readiness before continuing.

6. Capability-gated end-ride behavior
- Implement minimal capability snapshot (even stubbed) to decide:
  - Show confirmation + wait for button, or
  - End ride immediately.

7. Add sequence logging
- Log each step and gate/timeout to aid debugging.

8. Add tests or dry-run option (optional)
- Unit test firmware gate and sequence ordering.
- Optional `--dry-run` to log without BLE writes.

## Immediate Start (this phase)
- Implement Step 4 (firmware-specific delay gate) in the start ride sequence.
- This is low-risk and aligns with app behavior while we wire a true display-ready gate.
