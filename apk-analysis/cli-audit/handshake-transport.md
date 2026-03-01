# Handshake & Transport Audit

This audit contrasts the Beeline CLI code in `src/` with the Android handshake/transport observations in `apk-analysis/ride-ble-analysis/handshake-and-lifecycle.md` and `.../transport-and-encoding.md`.

## 1. Metadata polling retries are absent

- **Expected (handshake document):** `i8.f` launches coroutines for `GET_FIRMWARE_VERSION`, `GET_HARDWARE_VERSION`, and `GET_DEVICE_UNIQUE_IDENTIFIER` that retry up to **5 times** with **250 ms delays** before treating the handshake as failed and tearing down the connection. Failure paths log and close the link rather than leaving the connection in an indeterminate state.
- **Observed (`src/ble/connection.py`):** `connect()` fires `send_and_wait(get_firmware_version())` once and the helper `fetch_device_info()` serially `send_and_wait()` for firmware, hardware, device ID, and MAC, but there is no retry loop, delay, or connection termination if a response never arrives.
- **Proposed fix:** Add a helper that retries the metadata commands up to five attempts, enforces the documented 250 ms pacing, and raises an exception or disconnects the BLE client if results remain missing. Use that helper from both `connect()` and `fetch_device_info()` so CLI behavior aligns with the established handshake lifecycle.
- **Confidence:** High – the document explicitly lists the retry counts/delay, and the current code path has no retry or failure handling beyond a single timeout.

## 2. Periodic phone/app state broadcasts are unimplemented

- **Expected:** The Android app continually pushes `SET_PHONE_APP_STATUS` every 15 seconds when riding/foregrounded, `SET_PHONE_BATTERY_LEVEL` every minute, and throttled `SET_GEO_MAGNETICS` updates (at most one per five-minute window when location samples exist) to keep the firmware apprised of the phone state.
- **Observed:** The CLI exposes direct commands to fetch values but never issues these SET_* messages on its own. There are no background tasks emitting `PhoneAppStatus`, `PhoneBatteryLevel`, or geomagnetic updates, so the device never sees the same connection-resilience traffic that the app sends automatically.
- **Proposed fix:** If the CLI is meant to mirror the app-level handshake, schedule these commands (either via async background tasks or explicit “keep-alive” flags) using the documented intervals. At minimum, expose a helper that can be reused for longer-lived sessions so the CLI can maintain parity with the documented lifecycle messages.
- **Confidence:** Medium – the document is clear about the expected transmissions, and their absence in CLI code is intentional but still a discrepancy for a deep-dive audit.

## 3. Transport resilience queueing/gating is missing

- **Expected (transport document):** `i8.f.T()` enqueues writes into a bounded `kv.j` queue (500 entries, drop-oldest policy) and logs when frames are discarded. The BLE writes are then serialized through `hm.s` task runners that wait for outstanding operations before disconnecting, mimicking a tight transport gate.
- **Observed:** `BeelineConnection.send()` logs and directly calls `BleakClient.write_gatt_char()` with `response=False`. There is no in-process queue, drop detection, or task runner guarding writes, and `disconnect()` simply stops notifications/disconnects without waiting for pending write futures.
- **Proposed fix:** Introduce a buffered write queue (e.g., `asyncio.Queue` with a 500-entry cap) that feeds a single writer coroutine, modeling the documented drop-oldest policy and logging. Track pending tasks so `disconnect()` can wait for the queue to flush before turning off notifications, ensuring CLI transport resilience matches the Android app's serialized write loop.
- **Confidence:** High – the Android description names specific queue sizes and gating constructs, and those constructs are wholly absent from the CLI implementation.
