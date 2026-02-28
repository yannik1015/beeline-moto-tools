# Beeline Moto II BLE Protocol

Reverse engineered from APK v4.2.7134 (decompiled with jadx).

## GATT Services

| UUID | Name | Notes |
|------|------|-------|
| `C5D70001-C45D-4F12-8693-7EF838E96446` | Transmission Service | Custom navigation protocol |
| `0000180A-0000-1000-8000-00805F9B34FB` | Device Information | Standard SIG |
| `0000180F-0000-1000-8000-00805F9B34FB` | Battery Service | Standard SIG |
| `00001805-0000-1000-8000-00805F9B34FB` | Current Time Service | Standard SIG |
| `00001530-1212-EFDE-1523-785FEABCD123` | Legacy DFU | Nordic firmware update |
| `0000FE59-0000-1000-8000-00805F9B34FB` | Secure DFU | Nordic firmware update |

Source: `co.beeline.device.w`

## GATT Characteristics

| UUID | Name | Direction | Notes |
|------|------|-----------|-------|
| `C5D70002-C45D-4F12-8693-7EF838E96446` | TX | Phone → Device | Write commands here |
| `C5D70003-C45D-4F12-8693-7EF838E96446` | RX | Device → Phone | Subscribe for notifications |
| `00002A19-0000-1000-8000-00805F9B34FB` | Battery Level | Read | Standard battery characteristic |

Source: `co.beeline.device.c`

## Wire Protocol Overview

There are **two command categories** with different wire formats:

### 1. Simple Commands (most commands)

Sent as raw bytes directly to the TX characteristic. **No header byte.**

```
BLE write: [command_byte] [payload_bytes...]
```

The command byte is the enum ordinal from `co.beeline.device.u`. All numeric payloads use **big-endian** byte order.

Source: `i8/f.java` — `d0()` extracts bytes, `T()` writes to BLE via channel.

### 2. Protobuf Commands (SET_POLYLINE, SET_DESTINATIONS)

These embed protobuf-encoded data with an inner framing layer. Each BLE write is:

```
BLE write: [command_byte] [r9_header_byte] [proto_chunk_bytes...]
```

The r9 header byte format: `(message_type << 4) | transmission_type`

For large payloads, the protobuf data is chunked across multiple BLE writes. Each chunk gets the command byte prepended:

```
BLE write 1: [cmd] [header(msg_type, PartialStart)]    [chunk1...]
BLE write 2: [cmd] [header(msg_type, PartialContinue)] [chunk2...]
BLE write N: [cmd] [header(msg_type, PartialComplete)]  [chunkN...]
```

Chunk payload size = 19 bytes (BLE MTU 23 - 3 ATT overhead - 1 header byte).

Source: `r9/a.java`, `q9/e.java`, `z9/i.java`

### Transmission Types (lower nibble of r9 header)

| Value | Name | Meaning |
|-------|------|---------|
| 0 | Single | Complete message in one packet |
| 1 | PartialStart | First chunk of multi-packet |
| 2 | PartialContinue | Middle chunk |
| 3 | PartialComplete | Final chunk |
| 4 | Packed | (TBD) |

### Message Types (upper nibble of r9 header)

| ID | Name | Protobuf Class | Description |
|----|------|----------------|-------------|
| 0 | Map | `co.beeline.proto.Map` | Map viewport/tile request |
| 1 | Feature | `co.beeline.proto.Feature` | Polyline/geometry data |
| 2 | Command | `co.beeline.proto.Command` | Control commands (END_OF_TRANSMISSION) |
| 3 | ElevationOverview | `co.beeline.proto.Elevations` | Elevation profile data |
| 4 | ClimbOverview | `co.beeline.proto.Elevations` | Climb profile data |
| 5 | Destination | `co.beeline.proto.DestinationList` | Destination list |

## Command IDs

Byte value = enum ordinal from `co.beeline.device.u`:

| ID | Name | Description |
|----|------|-------------|
| 0 | RESERVED | |
| 1 | GET_FIRMWARE_VERSION | |
| 2 | GET_HARDWARE_VERSION | |
| 3 | GET_DEVICE_UNIQUE_IDENTIFIER | |
| 4 | GET_CHARGE_STATUS | |
| 5 | REBOOT | |
| 6 | SET_GEO_MAGNETICS | Magnetometer calibration data |
| 7 | SET_SETTING | Device settings |
| 8 | SET_DISTANCE | Distance value (meters) |
| 9 | SET_BEARING | Bearing/heading (degrees) |
| 10 | SET_SPEED | Current speed |
| 11 | SET_BACKLIGHT | Screen brightness on/off |
| 12 | SET_PHONE_BATTERY_LEVEL | Phone battery % |
| 13 | SET_SCREEN | Active screen selection |
| 14 | SET_NAVIGATION_OVERLAY | Navigation overlay state |
| 15 | FORCE_CALIBRATION | |
| 16 | GET_CALIBRATION_OFFSET | |
| 17 | SET_CALIBRATION_OFFSET | |
| 18 | SET_GPS_BEARING | GPS-derived bearing |
| 19 | SET_WAYPOINT_INFO | Waypoint details |
| 20 | SET_CURRENT_RIDE_STATS | Current ride statistics |
| 21 | SET_TOTAL_STATS | Lifetime statistics |
| 22 | SET_RIDE_STATUS | Ride state (start/end) |
| 23 | GET_GYRO_CALIBRATION_STATUS | |
| 24 | GET_MAC_ADDRESS | |
| 25 | SET_ANTICIPATION_BEARING | Look-ahead bearing |
| 26 | SET_ROUTE_PROGRESS | Progress along route |
| 27 | SET_ROUTE_STATUS | Route state |
| 28 | SET_JUNCTION_INDICATOR | Turn direction at junction |
| 29 | SET_NOTIFICATION_SCREEN | Notification display |
| 30 | SET_DISTANCE_TO_DESTINATION | Distance remaining |
| 31 | SET_POLYLINE | Route polyline data (uses protobuf framing) |
| 32 | SET_END_RIDE_BUTTON | Show/hide end ride button |
| 33 | SET_ETA | Estimated time of arrival |
| 34 | SET_TIME_REMAINING | Time remaining |
| 35 | PLAY_BEEPS | Trigger audio alert |
| 36 | SET_MOVING_STATE | Moving/stationary state |
| 37 | SET_SPEED_LIMIT | Road speed limit |
| 38 | SET_LED | LED control |
| 39 | GET_RIDE_MEAN_PWM | |
| 40 | SET_PHONE_APP_STATUS | App connection status |
| 41 | SET_ELEVATION_DATA | Elevation data |
| 42 | SET_CLIMB_STATE | Current climb info |
| 43 | SET_DESTINATIONS | Destination list (uses protobuf framing) |

## Detailed Payload Formats

All multi-byte integers are **big-endian** (network byte order). Source: `t8/b.java`.

### SET_BEARING (0x09) — `s9/h.java`

```
[0x09] [int16_BE: bearing_degrees]
```

- bearing: rounded from double → short, big-endian 2 bytes
- Example: 180° → `09 00 B4`

### SET_DISTANCE (0x08) — `s9/k.java`

```
[0x08] [int32_BE: distance_meters]
```

- distance: rounded from double → int32, big-endian 4 bytes
- Example: 1500m → `08 00 00 05 DC`

### SET_SPEED (0x0A) — `s9/s.java`

```
[0x0A] [int32_BE: speed_value]
```

- speed_value = `(int)(speed_float * 100.0)` — fixed-point, 2 decimal places
- Conversion in `o9/a.java`: multiply by 100, clamp to int32 range, round
- Example: 45.5 km/h → `0A 00 00 11 C6` (4550 = 0x11C6)

### SET_SPEED_LIMIT (0x25) — `s9/t.java`

Same encoding as SET_SPEED (value * 100 as int32).

### SET_BACKLIGHT (0x0B) — `w9/b.java`

```
[0x0B] [bool: 0x00=off, 0x01=on]
```

### SET_SCREEN (0x0D)

Three firmware versions exist:

**V2 Simple** — `u9/b.java`:
```
[0x0D] [screen_ordinal: byte]
```

**V2 Navigation** — `u9/a.java`:
```
[0x0D] [0x00 (NAVIGATION)] [nav_overlay: byte]
```

**V3 (with loop type)** — `v9/b.java`:
```
[0x0D] [loop_type: byte] [screen: byte]
```

### Screen Enum (da.c) — value = ordinal

| ID | Name |
|----|------|
| 0 | NAVIGATION |
| 1 | SPEEDOMETER |
| 2 | CLOCK |
| 3 | BACKLIGHT |
| 4 | BATTERY_INFO |
| 5 | RIDE_SUMMARY |
| 6 | END_RIDE_CONFIRMATION |
| 7 | WHERE_TO |
| 8 | PAIRING_DETAILS |
| 9 | UNPAIR_CONFIRMATION |
| 10 | CLOCK_DISCONNECTED |
| 11 | COMPASS_NORTH_DISCONNECTED |
| 12 | BATTERY_INFO_DISCONNECTED |
| 13 | UNPAIR_DISCONNECTED |
| 14 | UNPAIR_CONFIRMATION_DISCONNECTED |
| 15 | BATTERY_INFO_AWAITING_DESTINATION |
| 16 | HW_TEST |
| 17 | HW_TEST_COMPLETE |
| 18 | CALIBRATION |
| 19 | CURRENT_STATS |
| 20 | SETTINGS_CALIBRATE |
| 21 | SETTINGS_UNPAIR |
| 22 | SETTINGS_ABOUT |
| 23 | SETTINGS_EXIT |
| 24 | SETTINGS_FIRMWARE_VERSION |
| 25 | SETTINGS_ENTRY |
| 26 | SETTINGS_ENTRY_RIDING |
| 27 | SETTINGS_ENTRY_IDLE |
| 28 | SETTINGS_ENTRY_DISCONNECTED |
| 29 | NAVIGATION_ALIGNMENT |
| 30 | REROUTING_ERROR |
| 31 | RIDE_STATS_DISTANCE |
| 32 | RIDE_STATS_TIME |
| 33 | SETTINGS_REG_INFO |
| 34 | BRIGHTNESS |
| 35 | NAVIGATION_MAP |
| 36 | RETURN_TO_LAST_SCREEN |
| 37 | RIDE_BRIGHTNESS_ADJUST |
| 38 | RIDE_JOURNEY_INFO |
| 39 | RIDE_MANUAL_PAUSE |
| 40 | UNKNOWN |

### SET_NAVIGATION_OVERLAY (0x0E) — `v9/a.java`

```
[0x0E] [nav_screen: byte] [duration: byte]
```

- nav_screen: da.a enum ordinal (0=DISTANCE, 1=NONE, 2=NEXT_WAYPOINT, 3=PREVIOUS_WAYPOINT, 4=REROUTING)
- duration: display duration in units of 10ms (multiply by 10 for actual ms)

### SET_SETTING (0x07) — `w9/o.java`

```
[0x07] [setting_type: byte] [value: byte]
```

### SET_JUNCTION_INDICATOR (0x1C) — `s9/n.java`

```
[0x1C] [int16_BE: junction_value] [exit_number: byte] [road_ref: UTF-8 string, max 10 chars]
```

- junction_value: x9.b enum `.getValue()` as big-endian short (NOT ordinal — uses custom values)
- exit_number: byte, 0 if no exit
- road_ref: optional UTF-8 string (only ASCII subset allowed: `[A-Za-z0-9\s.,-:/\\()½¼¾]*`), empty array if null/invalid

### Junction Indicator Values (x9.b)

| Value | Name |
|-------|------|
| 0x0000 | NO_JUNCTION |
| 0x0100 | ROUNDABOUT_CLOCKWISE |
| 0x0101 | ROUNDABOUT_ANTI_CLOCKWISE |
| 0x0200 | FORK_LEFT |
| 0x0201 | FORK_RIGHT |
| 0x0300 | KEEP_LEFT |
| 0x0301 | KEEP_RIGHT |
| 0x1000 | ARRIVE_STRAIGHT |
| 0x1001 | ARRIVE_LEFT |
| 0x1002 | ARRIVE_RIGHT |
| 0x1003 | DEPART_STRAIGHT |
| 0x1004 | DEPART_LEFT |
| 0x1005 | DEPART_RIGHT |
| 0x1006 | END_OF_ROAD_LEFT |
| 0x1007 | END_OF_ROAD_RIGHT |
| 0x1008 | FORK_STRAIGHT |
| 0x1009 | FORK_SLIGHT_LEFT |
| 0x100A | FORK_SLIGHT_RIGHT |
| 0x100B | TURN_LEFT |
| 0x100C | TURN_RIGHT |
| 0x100D | TURN_SHARP_LEFT |
| 0x100E | TURN_SHARP_RIGHT |
| 0x100F | TURN_SLIGHT_LEFT |
| 0x1010 | TURN_SLIGHT_RIGHT |
| 0x1011 | STRAIGHT |
| 0x1012 | MERGE_LEFT |
| 0x1013 | MERGE_RIGHT |
| 0x1014 | MERGE_SLIGHT_LEFT |
| 0x1015 | MERGE_SLIGHT_RIGHT |
| 0x1016 | OFF_RAMP_LEFT |
| 0x1017 | OFF_RAMP_RIGHT |
| 0x1018 | OFF_RAMP_SLIGHT_LEFT |
| 0x1019 | OFF_RAMP_SLIGHT_RIGHT |
| 0x101A | ROUNDABOUT_LHS_LEFT |
| 0x101B | ROUNDABOUT_LHS_RIGHT |
| 0x101C | ROUNDABOUT_LHS_SHARP_LEFT |
| 0x101D | ROUNDABOUT_LHS_SHARP_RIGHT |
| 0x101E | ROUNDABOUT_LHS_SLIGHT_LEFT |
| 0x101F | ROUNDABOUT_LHS_SLIGHT_RIGHT |
| 0x1020 | ROUNDABOUT_LHS_STRAIGHT |
| 0x1021 | ROUNDABOUT_RHS_LEFT |
| 0x1022 | ROUNDABOUT_RHS_RIGHT |
| 0x1023 | ROUNDABOUT_RHS_SHARP_LEFT |
| 0x1024 | ROUNDABOUT_RHS_SHARP_RIGHT |
| 0x1025 | ROUNDABOUT_RHS_SLIGHT_LEFT |
| 0x1026 | ROUNDABOUT_RHS_SLIGHT_RIGHT |
| 0x1027 | ROUNDABOUT_RHS_STRAIGHT |
| 0x1028 | U_TURN_LEFT |
| 0x1029 | U_TURN_RIGHT |
| 0x102A | DOG_LEG_LEFT_RIGHT |
| 0x102B | DOG_LEG_RIGHT_LEFT |

### SET_ROUTE_STATUS (0x1B) — `s9/r.java`

```
[0x1B] [status_ordinal: byte]
```

| ID | Name |
|----|------|
| 0 | ON_ROUTE |
| 1 | OFF_ROUTE_REROUTE_ENABLED |
| 2 | OFF_ROUTE_REROUTING |
| 3 | OFF_ROUTE_REROUTE_DISABLED |
| 4 | OFF_ROUTE_REROUTE_CANCELLED |
| 5 | OFF_ROUTE_REROUTE_FAILED_GENERIC |
| 6 | OFF_ROUTE_REROUTE_FAILED_NO_CONNECTION |
| 7 | OFF_ROUTE_REROUTE_FAILED_NO_ROUTES |

### SET_RIDE_STATUS (0x16) — `s9/x.java`

```
[0x16] [int32_BE: timestamp]
```

- Start ride: timestamp = Unix epoch seconds (cast to unsigned via `& 0xFFFFFFFF`)
- End ride: uses `s9/d.java` — likely sends 0 or a specific sentinel

### SET_DISTANCE_TO_DESTINATION (0x1E) — `s9/j.java`

```
[0x1E] [int32_BE: distance_meters]
```

On newer firmware, optionally appends:
```
[0x1E] [int32_BE: distance] [int32_BE: elevation]
```

### SET_ETA (0x21) — `s9/a.java`, `s9/m.java`

```
[0x21] [hour: byte] [minute: byte]
```

- Clear ETA: `21 00 FF` (hour=0, minute=255)
- Set ETA: `21 HH MM` (24-hour format)

### PLAY_BEEPS (0x23) — `q9/b.java`

```
[0x23] [count: byte] [on_duration: byte] [off_duration: byte]
```

### SET_PHONE_BATTERY_LEVEL (0x0C)

```
[0x0C] [level: byte]
```

- level: 0-100 percentage

## Protobuf Schemas (Reconstructed)

```protobuf
syntax = "proto3";

message Command {
  enum CommandType {
    UNKNOWN = 0;
    END_OF_TRANSMISSION = 1;
  }
  CommandType type = 1;
}

message Map {
  uint32 reference_id = 1;
  uint32 request_id = 2;
  uint32 scale = 3;
  sint32 offset_x = 4;
  sint32 offset_y = 5;
}

message Feature {
  int32 type = 1;
  repeated sint32 geometry = 2 [packed = true];  // delta-encoded coordinates
}

message DestinationList {
  repeated DestinationItem locations = 1;
}

message DestinationItem {
  uint32 type = 1;    // 0=None, 1=Location, 2=Route
  uint32 id = 2;
  string name = 3;
}

message Elevations {
  uint32 count = 1;
  bytes data = 2;
}
```

## Data Flow

### Simple Commands
1. Command class (e.g. `s9/h.java`) constructs `[cmd_byte, payload...]`
2. `i8/f.java d0()` extracts the byte array
3. `i8/f.java T()` writes raw bytes to BLE TX characteristic via buffered channel
4. Device responses come via notifications on RX characteristic

### Protobuf Commands (SET_POLYLINE, SET_DESTINATIONS)
1. Protobuf message is encoded (e.g. `DestinationList.encode()`)
2. Wrapped in `r9.a(messageType, protoBytes)`
3. `r9.a.C1062a.b()` adds header byte and chunks if payload > 19 bytes
4. Command byte is prepended to each framed chunk
5. Each `[cmd_byte, header, chunk...]` written to BLE TX characteristic
6. After all chunks, an END_OF_TRANSMISSION Command proto is sent

## Key Source Files

| File | Purpose |
|------|---------|
| `co/beeline/device/c.java` | Characteristic UUIDs (TX, RX, Battery) |
| `co/beeline/device/w.java` | Service UUIDs |
| `co/beeline/device/u.java` | Command IDs (44 commands) |
| `co/beeline/device/g.java` | Destination types (None, Location, Route) |
| `co/beeline/proto/*.java` | Protobuf message definitions |
| `r9/a.java` | Protobuf message framing + chunking |
| `r9/b.java` | Message type enum (Map, Feature, Command, etc.) |
| `z9/f.java` | Message constructors (builds proto messages) |
| `z9/i.java` | SET_POLYLINE encoder (feature geometry → framed chunks) |
| `q9/e.java` | SET_DESTINATIONS encoder |
| `i8/f.java` | BLE connection manager (sends commands to device) |
| `s9/*.java` | Simple command implementations (p9.g interface) |
| `w9/*.java` | Settings/config command implementations |
| `u9/*.java` | SET_SCREEN V2 implementations |
| `v9/*.java` | SET_SCREEN V3, SET_NAVIGATION_OVERLAY |
| `da/c.java` | Screen enum (41 values) |
| `da/a.java` | Navigation overlay enum (5 values) |
| `x9/b.java` | Junction indicator enum (51 values, custom short values) |
| `x9/d.java` | Route status enum (8 values) |
| `t8/b.java` | Big-endian byte encoding helper |
| `o9/a.java` | Speed conversion (float × 100 → int) |
| `su/b.java` | Double → int rounding with clamping |
