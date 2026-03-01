# CLI Audit

This directory collects ongoing comparisons between the Beeline CLI and the reverse-engineered app behavior.

## Reports

- `handshake-transport.md` — discrepancies in the BLE handshake lifecycle and transport resilience (retries, queueing, periodic SET_* broadcasts).
- `ride-flow.md` — differences between CLI ride start/end sequences and the documented Android ride-flow orchestration.
- `device-capabilities-notifications.md` — documents mismatches between the CLI and the device-capability & notification/alert chapters, highlighting gating gaps and missing compound alert flows.
