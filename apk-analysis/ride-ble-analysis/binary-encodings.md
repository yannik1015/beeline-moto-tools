# Update: Byte-Level Encodings For Navigation Snapshot Batches (x9.*)
The navigation snapshot handler `e9.c.h(...)` uses `x9.*` builders to produce command batches. Below are the exact payloads from the `s9.*` classes they instantiate.

### Arrow Navigation Batch (`x9.a`)
`x9.a.a(jb.d)` returns `[SetBearing, SetAnticipationBearing, SetDistanceToWaypoint, SetJunctionIndicator]`. `apk-analysis/decompiled/sources/x9/a.java`
- **SetBearing** `s9.h`:
  - Bytes: `[0x09][bearing_u16_BE]`
  - `bearing` is `su.b.e(double)` (round) then cast to `short`. `s9/h.java`, `su/d.java`, `t8/b.java`
- **SetAnticipationBearing** `s9.g`:
  - Bytes: `[0x19][bearing_u16_BE]` or `[0x19][0xFF 0xFF]` if null
  - Null uses `(short)-1`. `s9/g.java`
- **SetDistanceToWaypoint** `s9.k`:
  - Bytes: `[0x08][distance_i32_BE]`
  - `distance` rounded via `su.b.e(double)`. `s9/k.java`
- **SetJunctionIndicator** `s9.n`:
  - Bytes: `[0x1C][indicator_u16_BE][exit_u8][roadref_ascii?]`
  - `indicator` from `x9.b` (short, see `x9/b.java`), `exit` is optional 1 byte, `roadref` optional ASCII string (<=10 chars; validated by regex). `s9/n.java`, `x9/b.java`

### Route Snapshot Batch (`x9.h`)
`x9.h.a(ib.h, product, firmware)` returns `[SetRouteStatus, SetEndRideButton, SetDistanceToDestination, SetEta, SetTimeRemaining, SetSpeedLimit, SetRouteProgress, SetWaypointInfo]`. `apk-analysis/decompiled/sources/x9/h.java`


# Update: Byte-Level Encodings For Tracker Batches (ea.a)
`ea.a.a(trackerSnapshot, product, previousState)` returns a list with `SetRideStats` plus moving state and notification overlays. `apk-analysis/decompiled/sources/ea/a.java`

- **SetRideStats** `s9.p`:
  - Bytes: `[0x14][distance_i32_BE][elevation_i32_BE][avgSpeed_i32_BE][movingTime_u32_BE?]`
  - `distance` and `elevation` are rounded via `su.b.e(double)`.
  - `avgSpeed` uses `o9.a.a(speed)` → `round(speed * 100)`.
  - `movingTime` is only included when `z10` is true in `ea.a.c(...)` (typically on state transition); it is encoded as unsigned 32‑bit seconds. `s9/p.java`, `ea/a.java`
- **SetMovingState** `s9.o`:
  - Bytes: `[0x24][state_u8]` where `state` ordinal is `MOVING=0`, `AUTO_PAUSED=1`, `MANUALLY_PAUSED=2`. `s9/o.java`, `co/beeline/device/j.java`
- **Notification overlays** `t9.a`:
  - `RESUME_RIDE` or `STOP_RIDE` depending on transitions into/out of manual pause.
  - Bytes: `[0x1D][screen_u8][duration_u8]` with `duration = time * 10`. `t9/a.java`


# Encoding Primitives (shared)
- All multi‑byte numbers are big‑endian via `t8.b.b(Number, len)`. `t8/b.java`
- `su.b.e(double)` is `round(double)` with NaN guard and clamp to int range. `su/d.java`
- `o9.a.a(speed)` encodes speed in 0.01 units by `round(speed * 100)`. `o9/a.java`
