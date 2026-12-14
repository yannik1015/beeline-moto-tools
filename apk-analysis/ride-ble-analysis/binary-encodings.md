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
  - Live on an original Beeline Moto ("Moto 1", fw 4.3.773): only the legacy indicator family renders a glyph — NO_JUNCTION `0x0000`, ROUNDABOUT_CLOCKWISE/ANTI_CLOCKWISE `0x0100/0x0101`, FORK_LEFT/RIGHT `0x0200/0x0201`, KEEP_LEFT/RIGHT `0x0300/0x0301`. Extended-family values `0x1000+` (TURN_*, STRAIGHT, MERGE_*, ROUNDABOUT_LHS/RHS_*, U_TURN_*, ...) are accepted but show nothing; turns are conveyed by the bearing arrow instead. Consistent with the APK's per-model minimum firmware for the command being lower on classic models (`c2c.e` in 4.2.9196: fw >= 2.5 vs 2.9).

### Route Snapshot Batch (`x9.h`)
`x9.h.a(ib.h, product, firmware)` emits `[SetRouteStatus, SetEndRideButton, SetDistanceToDestination, SetEta, SetTimeRemaining, SetSpeedLimit, SetRouteProgress, SetWaypointInfo]` in that order. `apk-analysis/decompiled/sources/x9/h.java`
- **SetRouteStatus** `s9.r`:
  - Bytes: `[0x1B][status_u8]` where `status` is the ordinal of `x9.d`. `s9.r` remaps the off-route states before encoding: `OFF_ROUTE_REROUTE_DISABLED` becomes `OFF_ROUTE_REROUTE_ENABLED` unless the firmware feature `fa.c.f33710a.h()` is enabled, while `OFF_ROUTE_REROUTE_CANCELLED` is downgraded to `OFF_ROUTE_REROUTE_ENABLED` unless the product reports `getSupportsPolylineInterface()`, so the rest of the enum values pass through untouched. `s9/r.java`, `x9/d.java`, `fa/c.java`
- **SetEndRideButton** `s9.l`:
  - Bytes: `[0x20][show_u8]` where `show` comes from `hVar.k()`. `s9/l.java`, `x9/h.java`
- **SetDistanceToDestination** `s9.j`:
  - Bytes: `[0x1E][distance_i32_BE]` plus `[elevation_i32_BE]` when `firmware.g(fa.c.f33710a.q())` is true. Distance and elevation (from `hVar.d()` and the optional `hVar.h()`) are rounded with `su.b.e` before the four-byte big-endian encoding via `t8.b.b`. `s9/j.java`, `x9/h.java`, `su/d.java`, `t8/b.java`, `fa/c.java`
- **SetEta** `s9.m`/fallback `s9.a`:
  - `x9.h.b` converts the ETA timestamp `hVar.b().J()` into a local `uv.q` time (`uv.c0.d` + `uv.b0`). When the resulting hour/minute values both fit in a byte, `s9.m` writes `[0x21][hour][minute]`; otherwise the safe fallback `s9.a` writes `[0x21][0][0xFF]`. `s9/m.java`, `s9/a.java`, `x9/h.java`, `uv/q.java`
- **SetTimeRemaining** `s9.u`/fallback `s9.c`:
  - `x9.h.f` also reads `pVar.J()` and uses `yu.c.v`/`yu.c.x` to compute `jV` (hours) and `jX % 60` (minutes). If both values are <=255, `s9.u` writes `[0x22][hours][minutes]`; otherwise the fallback `s9.c` emits `[0x22][0][0xFF]`. `s9/u.java`, `s9/c.java`, `x9/h.java`
- **SetSpeedLimit** `s9.t`:
  - Bytes: `[0x25][speed_i32_BE]` with `speed` coming from `o9.a.a(((p) hVar).H())` when the snapshot is a route payload or `0` for generic snapshots. The integer is produced by `round(speed * 100)` and encoded big-endian with `t8.b.b`. `s9/t.java`, `o9/a.java`, `x9/h.java`, `t8/b.java`
- **SetRouteProgress** `s9.q`:
  - Progress/elevation are derived from the builder’s `x9.h.c` call: route snapshots with real routes use `pVar.k()` and `pVar.z()`, while generic snapshots take the `ib.a` fallback values. The encoded payload depends on firmware flags in `fa.c.f33710a`: when `firmware.g(...q())` is true, the packet is `[0x1A][route_progress_2bytes][elevation_progress_2bytes]` with both 12-bit values `floor(value * 4095)` (rounded by `su.b.e`) and emitted via `t8.b.b`; when `firmware.g(...c())`, it is `[0x1A][byte floor(routeProgress * 100)]`; older firmware receives `[0x13][byte floor(routeProgress * 9)][0x0A]`, so the route-progress builder itself falls back to `SetWaypointInfo` to show ten pips. `s9/q.java`, `fa/c.java`, `su/d.java`, `t8/b.java`, `x9/h.java`
- **SetWaypointInfo** `s9.w` (conditional):
  - `x9.h.g` appends this command only when `product.supportsWaypointScreen(firmwareVersion)` or when the product uses compass pips (`getSupportsPipsInCompassMode()`) and the snapshot is an `ib.a`. When the screen is supported, `s9.w` sends `[0x13][current][total]` (bytes truncated from `hVar.c()`/`hVar.j()`); otherwise it emits `[0x13][min(current,10)][min(current,10)+min(total-current,10)]` to describe the window of visible pips. `s9/w.java`, `x9/h.java`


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
