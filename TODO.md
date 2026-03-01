# TODO

## Next: Background lifecycle broadcasts
- Add background timers for `SET_PHONE_APP_STATUS` (every 15s during ride/foreground).
- Add background timers for `SET_PHONE_BATTERY_LEVEL` (every 60s).
- Investigate geo-magnetics: determine how to source samples; mirror APK throttling (at most once per 5 minutes when samples exist).
- Consider a CLI/TUI toggle to enable/disable background broadcasts.

## Later
- Navigation snapshot pipeline (route status/progress, ETA/time remaining, overlays, polyline batches).
- Capability matrix completeness (focus on v4.3 coverage).
- Compound notification/alert flows.
- Hidden interaction handling refinements.
- Calibration/time-sync commands.
- Transport retries/queueing (defer until reliability issues appear).
