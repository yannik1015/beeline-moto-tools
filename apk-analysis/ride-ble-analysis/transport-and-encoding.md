# GATT Transport And Encoding
- Custom service `C5D70001-C45D-4F12-8693-7EF838E96446` (Transmission). `co.beeline.device.w`
- TX characteristic `C5D70002-C45D-4F12-8693-7EF838E96446`, RX `C5D70003-C45D-4F12-8693-7EF838E96446`. `co.beeline.device.c`
- Opcode byte is `co.beeline.device.u` ordinal (`toByte()`). `co.beeline.device.u`
- Encoding path: `i8.f.d0(p9.a)` -> `i8.f.T(byte[])` to write to TX. `i8.f`
- `i8.f.T(byte[])` enqueues each frame into a bounded `kv.j` queue (`kv.m.a(500, kv.d.DROP_OLDEST, …)`), so the path between `T` and the `n8.f` write loop enforces a 500-entry backlog and logs “BeelineDeviceConnection: Message dropped from queue” when entries are discarded. `i8/f.java:1374-1423`
- Send APIs: `a0.i(...)` single, `a0.m(...)` batch, `a0.l(...)` polyline batch. `co.beeline.device.a0`


# Update: BLE Write Scheduling / Retry (Beyond `i8.f`)
This section follows the actual BLE write path below `i8.f` and calls out scheduling, error handling, and any retry hints.

- **Write call chain (TX):** `i8.f.U(byte[], boolean)` → `n8.f.c(...)` → `o8.l.c(...)` → `hm.r0.B0(...)` → `hm.h.B0(...)` → `hm.s.p(...)` → `hm.k.c(...)` → `BluetoothGatt.writeCharacteristic(...)`. `i8/f.java`, `n8/f.java`, `o8/l.java`, `hm/r0.java`, `hm/h.java`, `hm/s.java`, `hm/k.java`
- **Write type:** `o8.l.c(...)` passes `v1.WithoutResponse` into `hm.r0.B0(...)`, so all TX writes are **Write Without Response**. `o8/l.java`
- **Scheduling/queueing:** `hm.h.B0(...)` does not call `BluetoothGatt` directly; it passes a lambda into `hm.s.p(...)`, which is a connection‑scoped task runner (created in `hm.s` with a `"/Tasks"` coroutine scope). Disconnect waits for outstanding tasks to complete before calling `BluetoothGatt.disconnect()` (logs “Waiting for connection tasks to complete”), implying BLE ops are serialized via this task scope. The exact `hm.s.p(...)` implementation was not decompiled in this dump, but it is the write gate used for TX and descriptor writes. `hm/h.java`, `hm/s.java`
- **Retry behavior:** No explicit retry/backoff is visible in the write path. Errors thrown by `hm.k.c(...)` propagate back through `hm.s.p(...)` and `hm.h.B0(...)` to `i8.f.U(...)`. `i8.f.U(...)` logs `"Device connection send failed"` and **swallows the exception by default** (`boolean` parameter defaults to `true` in `i8.f.V(...)`), only rethrowing when callers opt‑out. `i8/f.java`, `hm/h.java`, `hm/k.java`
- **Error mapping at the GATT boundary:** `hm.k.c(...)` maps API‑33 `writeCharacteristic(...)` status codes to `hm.b.EnumC0671b` (`NotConnected`, `MissingBluetoothConnectPermission`, `ProfileServiceNotBound`, `WriteNotAllowed`, `WriteRequestBusy`, `Unknown`). On pre‑33, it sets value/writeType and throws `Unknown` if `BluetoothGatt.writeCharacteristic(...)` returns false. `hm/k.java`, `hm/b.java`, `hm/d0.java`
