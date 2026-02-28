# Beeline Moto II Reverse Engineering — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Reverse engineer the Beeline Moto II BLE protocol and build a Python tool to connect to and communicate with the device.

**Architecture:** Two-phase approach — first decompile the Android APK to discover the BLE protocol (UUIDs, packet format, serialization), then build a Python CLI tool using `bleak` to connect and send commands. The protocol layer is separated from BLE transport so encoding/decoding can be tested without a device.

**Tech Stack:** Python 3.9+, bleak (BLE), jadx (APK decompilation), asyncio

---

## Phase 1: Protocol Discovery via APK Decompilation

### Task 1: Project Setup

**Files:**
- Create: `requirements.txt`
- Create: `apk-analysis/README.md`
- Create: `.gitignore`

**Step 1: Initialize git repo**

```bash
cd /Users/kieron/beeline-scratch
git init
```

**Step 2: Create .gitignore**

```
__pycache__/
*.pyc
.venv/
apk-analysis/apk/
apk-analysis/decompiled/
*.apk
.DS_Store
```

Note: We gitignore the APK and decompiled output (large, copyrighted) but track our analysis notes.

**Step 3: Create requirements.txt**

```
bleak>=0.21.0
```

**Step 4: Create Python virtual environment**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Step 5: Create apk-analysis/README.md**

```markdown
# APK Analysis

Notes from decompiling the Beeline Android app.

## Setup

1. Install jadx: `brew install jadx`
2. Download Beeline APK from APKMirror (search "Beeline - Smart Navigation")
3. Place APK in `apk-analysis/apk/` (gitignored)
4. Decompile: `jadx -d apk-analysis/decompiled apk-analysis/apk/beeline.apk`
```

**Step 6: Commit**

```bash
git add .gitignore requirements.txt apk-analysis/README.md
git commit -m "chore: initial project setup"
```

---

### Task 2: Install jadx and Download APK

**Step 1: Install jadx**

```bash
brew install jadx
```

Verify: `jadx --version` should print version 1.5.x.

**Step 2: Download the Beeline APK**

Go to APKMirror or APKPure and search for "Beeline - Smart Navigation" by Relish Technologies. Download the latest APK (not the app bundle/XAPK — we need the universal APK).

Save to: `apk-analysis/apk/beeline.apk`

If only XAPK is available, download and unzip it — the base APK will be inside.

**Step 3: Decompile**

```bash
mkdir -p apk-analysis/decompiled
jadx -d apk-analysis/decompiled apk-analysis/apk/beeline.apk
```

This takes 1-2 minutes. Output goes to `apk-analysis/decompiled/` (gitignored).

**Step 4: Verify decompilation**

```bash
ls apk-analysis/decompiled/sources/
```

Expected: Java/Kotlin package directories. Look for packages like `co.beeline`, `com.ridebeeline`, or similar.

---

### Task 3: Find BLE Service and Characteristic UUIDs

This is the critical discovery task. We're searching the decompiled source for BLE UUID constants.

**Step 1: Find the app's base package**

```bash
find apk-analysis/decompiled/sources -type d -maxdepth 4 | head -30
```

Look for the Beeline package (likely `co/beeline` or `com/ridebeeline`).

**Step 2: Search for UUID string constants**

```bash
# 128-bit custom UUIDs (the navigation protocol)
grep -r "UUID.fromString\|fromString(" apk-analysis/decompiled/sources/ --include="*.java" | grep -v "00001800\|00001801\|00002a" | head -50

# Also search for raw UUID strings
grep -rE "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}" apk-analysis/decompiled/sources/ --include="*.java" | head -50
```

**Step 3: Search for BluetoothGatt API calls**

```bash
# Find files that interact with BLE characteristics
grep -rl "BluetoothGattCharacteristic\|writeCharacteristic\|readCharacteristic\|setCharacteristicNotification" apk-analysis/decompiled/sources/ --include="*.java" | head -20
```

**Step 4: Read the BLE-related files**

Read each file found in Steps 2-3. Focus on:
- UUID constant definitions
- Which characteristics are read vs written vs subscribed to notifications
- How data is encoded before writing (look for `setValue`, byte array construction, `ByteBuffer`, protobuf `toByteArray()`)
- Any handshake/auth sequence in the connection flow

**Step 5: Search for protobuf or other serialization**

```bash
# Protobuf
grep -rl "GeneratedMessageLite\|protobuf\|\.proto\|parseFrom\|toByteArray\|writeTo" apk-analysis/decompiled/sources/ --include="*.java" | head -20

# CBOR
grep -rl "cbor\|CBOR" apk-analysis/decompiled/sources/ --include="*.java" | head -20

# Flatbuffers
grep -rl "flatbuf\|FlatBuffer" apk-analysis/decompiled/sources/ --include="*.java" | head -20
```

**Step 6: Document findings**

Create `apk-analysis/gatt-profile.md` with all discovered UUIDs and their purpose:

```markdown
# Beeline Moto II GATT Profile

## Services

| UUID | Name | Notes |
|------|------|-------|
| `00001805-...` | Current Time Service | Standard SIG service |
| `????????-...` | Navigation Service | Custom, proprietary |
| ... | ... | ... |

## Characteristics

| UUID | Service | Properties | Purpose |
|------|---------|------------|---------|
| ... | ... | R/W/N | ... |

## Packet Format

[Document the encoding format discovered]
```

**Step 7: Commit analysis notes**

```bash
git add apk-analysis/gatt-profile.md
git commit -m "docs: document GATT profile from APK analysis"
```

---

### Task 4: Analyze Message Encoding

Based on Task 3 findings, dig deeper into how navigation data is encoded.

**Step 1: Trace the data flow**

Starting from the characteristic write calls found in Task 3, trace backwards to find:
- Where navigation data originates (GPS position, route instructions)
- How it's transformed into bytes
- Any message framing (length prefix, message type byte, checksum)

**Step 2: Document each message type**

For each characteristic write pattern found, document:

```markdown
## Message Type: [name]

**Characteristic:** `uuid-here` (Write/WriteNoResponse)
**Direction:** Phone → Device

**Format:**
| Offset | Size | Type | Field | Notes |
|--------|------|------|-------|-------|
| 0 | 1 | uint8 | Message type | 0x01 = bearing, 0x02 = turn, etc. |
| 1 | 2 | int16 | Bearing | Degrees * 10, big-endian |
| ... | ... | ... | ... | ... |
```

**Step 3: Document device → phone notifications**

Same format for any notification characteristics (data flowing from device to phone).

**Step 4: Update gatt-profile.md with complete packet format**

**Step 5: Commit**

```bash
git add apk-analysis/gatt-profile.md
git commit -m "docs: document message encoding format"
```

---

## Phase 2: BLE Connection Tool

> **Note:** The exact protocol.py implementation depends on Phase 1 discoveries. Tasks 5-8 build the BLE infrastructure. Task 9 implements the protocol layer based on what we found.

### Task 5: BLE Scanner

**Files:**
- Create: `src/__init__.py`
- Create: `src/scanner.py`
- Create: `tests/__init__.py`
- Create: `tests/test_scanner.py`

**Step 1: Write the test**

```python
# tests/test_scanner.py
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from src.scanner import find_beeline


@pytest.mark.asyncio
async def test_find_beeline_by_name():
    """Should return a device whose name contains 'Beeline'."""
    mock_device = MagicMock()
    mock_device.name = "Beeline Moto"
    mock_device.address = "AA:BB:CC:DD:EE:FF"

    other_device = MagicMock()
    other_device.name = "Some Other Device"
    other_device.address = "11:22:33:44:55:66"

    with patch("src.scanner.BleakScanner.discover", new_callable=AsyncMock) as mock_discover:
        mock_discover.return_value = [other_device, mock_device]
        result = await find_beeline()
        assert result is not None
        assert result.address == "AA:BB:CC:DD:EE:FF"


@pytest.mark.asyncio
async def test_find_beeline_not_found():
    """Should return None when no Beeline device is found."""
    mock_device = MagicMock()
    mock_device.name = "Some Other Device"
    mock_device.address = "11:22:33:44:55:66"

    with patch("src.scanner.BleakScanner.discover", new_callable=AsyncMock) as mock_discover:
        mock_discover.return_value = [mock_device]
        result = await find_beeline()
        assert result is None
```

**Step 2: Run test to verify it fails**

```bash
source .venv/bin/activate
pip install pytest pytest-asyncio
python -m pytest tests/test_scanner.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'src.scanner'`

**Step 3: Write the implementation**

```python
# src/__init__.py
# (empty)
```

```python
# src/scanner.py
import asyncio
from bleak import BleakScanner


async def find_beeline(timeout: float = 10.0):
    """Scan for a Beeline device. Returns the first matching BLEDevice or None."""
    devices = await BleakScanner.discover(timeout=timeout)
    for device in devices:
        if device.name and "beeline" in device.name.lower():
            return device
    return None


async def scan_all(timeout: float = 10.0):
    """Scan and print all visible BLE devices. Useful for debugging."""
    devices = await BleakScanner.discover(timeout=timeout)
    for device in sorted(devices, key=lambda d: d.name or ""):
        print(f"  {device.address}  {device.name or '(unknown)'}")
    return devices


if __name__ == "__main__":
    print("Scanning for BLE devices...")
    asyncio.run(scan_all())
```

**Step 4: Run test to verify it passes**

```bash
python -m pytest tests/test_scanner.py -v
```

Expected: 2 passed.

**Step 5: Manual test (requires Beeline powered on nearby)**

```bash
python -m src.scanner
```

Should list nearby BLE devices. If Beeline is on, it should appear.

**Step 6: Commit**

```bash
git add src/__init__.py src/scanner.py tests/__init__.py tests/test_scanner.py
git commit -m "feat: BLE scanner to discover Beeline device"
```

---

### Task 6: BLE Connection Manager

**Files:**
- Create: `src/connection.py`
- Create: `tests/test_connection.py`

**Step 1: Write the test**

```python
# tests/test_connection.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from src.connection import BeelineConnection


@pytest.mark.asyncio
async def test_connect_discovers_services():
    """Should connect and enumerate services on the device."""
    mock_client = AsyncMock()
    mock_client.is_connected = True

    mock_service = MagicMock()
    mock_service.uuid = "00001805-0000-1000-8000-00805f9b34fb"
    mock_service.description = "Current Time Service"
    mock_char = MagicMock()
    mock_char.uuid = "00002a2b-0000-1000-8000-00805f9b34fb"
    mock_char.properties = ["read", "notify"]
    mock_service.characteristics = [mock_char]
    mock_client.services = [mock_service]

    with patch("src.connection.BleakClient", return_value=mock_client):
        conn = BeelineConnection("AA:BB:CC:DD:EE:FF")
        await conn.connect()
        services = conn.list_services()
        assert len(services) == 1
        assert services[0]["uuid"] == "00001805-0000-1000-8000-00805f9b34fb"


@pytest.mark.asyncio
async def test_disconnect():
    """Should disconnect cleanly."""
    mock_client = AsyncMock()
    mock_client.is_connected = True
    mock_client.services = []

    with patch("src.connection.BleakClient", return_value=mock_client):
        conn = BeelineConnection("AA:BB:CC:DD:EE:FF")
        await conn.connect()
        await conn.disconnect()
        mock_client.disconnect.assert_awaited_once()
```

**Step 2: Run test to verify it fails**

```bash
python -m pytest tests/test_connection.py -v
```

Expected: FAIL — `ModuleNotFoundError`

**Step 3: Write the implementation**

```python
# src/connection.py
from bleak import BleakClient


class BeelineConnection:
    def __init__(self, address: str):
        self.address = address
        self._client = BleakClient(address)

    async def connect(self):
        """Connect to the Beeline and discover services."""
        await self._client.connect()
        print(f"Connected to {self.address}")

    async def disconnect(self):
        """Disconnect from the Beeline."""
        await self._client.disconnect()
        print("Disconnected")

    @property
    def is_connected(self) -> bool:
        return self._client.is_connected

    def list_services(self) -> list[dict]:
        """Return all GATT services and their characteristics."""
        result = []
        for service in self._client.services:
            chars = []
            for char in service.characteristics:
                chars.append({
                    "uuid": char.uuid,
                    "properties": char.properties,
                })
            result.append({
                "uuid": service.uuid,
                "description": getattr(service, "description", ""),
                "characteristics": chars,
            })
        return result

    def print_services(self):
        """Pretty-print all services and characteristics."""
        for service in self.list_services():
            print(f"\nService: {service['uuid']}  ({service['description']})")
            for char in service["characteristics"]:
                props = ", ".join(char["properties"])
                print(f"  Char: {char['uuid']}  [{props}]")

    async def read_characteristic(self, uuid: str) -> bytes:
        """Read a characteristic value."""
        return await self._client.read_gatt_char(uuid)

    async def write_characteristic(self, uuid: str, data: bytes, response: bool = True):
        """Write data to a characteristic."""
        await self._client.write_gatt_char(uuid, data, response=response)

    async def subscribe(self, uuid: str, callback):
        """Subscribe to notifications on a characteristic.

        callback signature: callback(sender: BleakGATTCharacteristic, data: bytearray)
        """
        await self._client.start_notify(uuid, callback)
        print(f"Subscribed to notifications on {uuid}")

    async def unsubscribe(self, uuid: str):
        """Unsubscribe from notifications."""
        await self._client.stop_notify(uuid)
```

**Step 4: Run test to verify it passes**

```bash
python -m pytest tests/test_connection.py -v
```

Expected: 2 passed.

**Step 5: Commit**

```bash
git add src/connection.py tests/test_connection.py
git commit -m "feat: BLE connection manager"
```

---

### Task 7: Interactive CLI

**Files:**
- Create: `src/cli.py`

This is an interactive exploration tool — no automated tests (it requires a live device). We test it manually.

**Step 1: Write the CLI**

```python
# src/cli.py
import asyncio
import sys
from src.scanner import find_beeline, scan_all
from src.connection import BeelineConnection


def notification_handler(sender, data: bytearray):
    """Default handler that prints incoming notifications as hex."""
    print(f"\n  << NOTIFY [{sender.uuid}]: {data.hex(' ')}")
    # Also print as raw bytes for debugging
    print(f"     raw: {list(data)}")


async def main():
    print("Beeline Moto II Explorer")
    print("=" * 40)

    # Scan
    print("\nScanning for BLE devices...")
    device = await find_beeline()
    if not device:
        print("No Beeline found. All visible devices:")
        await scan_all()
        return

    print(f"Found: {device.name} ({device.address})")

    # Connect
    conn = BeelineConnection(device.address)
    await conn.connect()

    # Show services
    print("\nGATT Services:")
    conn.print_services()

    # Interactive loop
    print("\nCommands:")
    print("  services          - list services again")
    print("  read <uuid>       - read a characteristic")
    print("  write <uuid> <hex> - write hex bytes to characteristic")
    print("  sub <uuid>        - subscribe to notifications")
    print("  unsub <uuid>      - unsubscribe from notifications")
    print("  quit              - disconnect and exit")
    print()

    try:
        while True:
            try:
                line = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: input("beeline> ")
                )
            except EOFError:
                break

            parts = line.strip().split()
            if not parts:
                continue

            cmd = parts[0].lower()

            if cmd == "quit":
                break
            elif cmd == "services":
                conn.print_services()
            elif cmd == "read" and len(parts) == 2:
                try:
                    data = await conn.read_characteristic(parts[1])
                    print(f"  {data.hex(' ')}")
                    print(f"  raw: {list(data)}")
                except Exception as e:
                    print(f"  Error: {e}")
            elif cmd == "write" and len(parts) >= 3:
                try:
                    uuid = parts[1]
                    hex_str = "".join(parts[2:])
                    data = bytes.fromhex(hex_str)
                    await conn.write_characteristic(uuid, data, response=False)
                    print(f"  Wrote {len(data)} bytes")
                except Exception as e:
                    print(f"  Error: {e}")
            elif cmd == "sub" and len(parts) == 2:
                try:
                    await conn.subscribe(parts[1], notification_handler)
                except Exception as e:
                    print(f"  Error: {e}")
            elif cmd == "unsub" and len(parts) == 2:
                try:
                    await conn.unsubscribe(parts[1])
                    print(f"  Unsubscribed from {parts[1]}")
                except Exception as e:
                    print(f"  Error: {e}")
            else:
                print("  Unknown command. Type 'quit' to exit.")

    finally:
        await conn.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
```

**Step 2: Manual test**

Power on the Beeline, then:

```bash
source .venv/bin/activate
python -m src.cli
```

This should:
1. Find the Beeline
2. Connect and list all GATT services
3. Drop into an interactive prompt where you can read/write/subscribe

**Step 3: Commit**

```bash
git add src/cli.py
git commit -m "feat: interactive BLE exploration CLI"
```

---

### Task 8: GATT Discovery Script

A quick script that connects, dumps the complete GATT profile, and saves it. Useful for getting a snapshot without the interactive CLI.

**Files:**
- Create: `src/dump_gatt.py`

**Step 1: Write the script**

```python
# src/dump_gatt.py
"""Connect to the Beeline and dump the full GATT profile to a markdown file."""
import asyncio
import sys
from datetime import datetime
from src.scanner import find_beeline
from src.connection import BeelineConnection


async def main():
    print("Scanning for Beeline...")
    device = await find_beeline()
    if not device:
        print("No Beeline found.")
        sys.exit(1)

    print(f"Found: {device.name} ({device.address})")
    conn = BeelineConnection(device.address)
    await conn.connect()

    services = conn.list_services()

    # Build markdown output
    lines = [
        f"# Beeline GATT Dump",
        f"",
        f"**Device:** {device.name}",
        f"**Address:** {device.address}",
        f"**Date:** {datetime.now().isoformat()}",
        f"",
    ]

    for svc in services:
        lines.append(f"## Service: `{svc['uuid']}`")
        if svc.get("description"):
            lines.append(f"**Description:** {svc['description']}")
        lines.append("")

        if svc["characteristics"]:
            lines.append("| Characteristic UUID | Properties |")
            lines.append("|---|---|")
            for char in svc["characteristics"]:
                props = ", ".join(char["properties"])
                lines.append(f"| `{char['uuid']}` | {props} |")
            lines.append("")

    output = "\n".join(lines)
    print(output)

    # Save to file
    outfile = "apk-analysis/gatt-dump.md"
    with open(outfile, "w") as f:
        f.write(output)
    print(f"\nSaved to {outfile}")

    await conn.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
```

**Step 2: Manual test (requires Beeline powered on)**

```bash
python -m src.dump_gatt
```

**Step 3: Commit**

```bash
git add src/dump_gatt.py
git commit -m "feat: GATT profile dump script"
```

---

### Task 9: Protocol Layer (After Phase 1 Findings)

> **This task is a template.** The exact implementation depends on what we discover from APK decompilation in Tasks 3-4. Once we know the packet format, fill in the encoding/decoding logic.

**Files:**
- Create: `src/protocol.py`
- Create: `tests/test_protocol.py`

**Step 1: Write tests based on discovered packet format**

Example (assuming we discover a simple byte-packed format):

```python
# tests/test_protocol.py
import pytest
from src.protocol import encode_bearing, decode_notification

# These tests will be written once we know the actual format.
# Template:

def test_encode_bearing():
    """Encode a bearing message to send to the device."""
    data = encode_bearing(bearing_degrees=180, distance_meters=500)
    # Assert against expected byte sequence from APK analysis
    assert isinstance(data, bytes)
    assert len(data) > 0

def test_decode_notification():
    """Decode a notification from the device."""
    # Use actual captured bytes from GATT exploration
    raw = bytes([0x01, 0x02, ...])  # Fill in with real data
    result = decode_notification(raw)
    assert "type" in result
```

**Step 2: Implement encoding/decoding based on APK findings**

```python
# src/protocol.py
"""
Beeline Moto II BLE protocol encoding/decoding.

Packet format: [TBD - fill in from APK analysis]
"""

# UUIDs discovered from APK analysis (fill in)
NAV_SERVICE_UUID = "????????-????-????-????-????????????"
NAV_WRITE_CHAR_UUID = "????????-????-????-????-????????????"
NAV_NOTIFY_CHAR_UUID = "????????-????-????-????-????????????"


def encode_bearing(bearing_degrees: float, distance_meters: float) -> bytes:
    """Encode a bearing/distance update for the compass mode."""
    # TBD: implement based on APK analysis
    raise NotImplementedError("Fill in from APK analysis")


def decode_notification(data: bytes) -> dict:
    """Decode a notification from the device."""
    # TBD: implement based on APK analysis
    raise NotImplementedError("Fill in from APK analysis")
```

**Step 3: Iterate**

This is the exploration loop:
1. Read APK code to understand encoding
2. Write test with expected bytes
3. Implement encoder
4. Send to device via CLI, observe response
5. Refine

**Step 4: Commit when stable**

```bash
git add src/protocol.py tests/test_protocol.py
git commit -m "feat: protocol encoding/decoding for [message type]"
```

---

## Execution Order Summary

| Task | Description | Depends On | Can Parallel? |
|------|-------------|------------|---------------|
| 1 | Project setup | — | — |
| 2 | Install jadx, download & decompile APK | 1 | — |
| 3 | Find BLE UUIDs in decompiled source | 2 | — |
| 4 | Analyze message encoding | 3 | — |
| 5 | BLE scanner | 1 | Yes (with 2-4) |
| 6 | BLE connection manager | 5 | Yes (with 3-4) |
| 7 | Interactive CLI | 6 | Yes (with 3-4) |
| 8 | GATT dump script | 6 | Yes (with 7) |
| 9 | Protocol layer | 4, 7 | — |

Tasks 2-4 (APK analysis) and Tasks 5-8 (BLE tool) can run in parallel. Task 9 requires both to be done.

## User Actions Required

During this plan, the user needs to:
1. **Task 2:** Manually download the Beeline APK from APKMirror (we can't automate APK downloads)
2. **Tasks 7, 8:** Have the Beeline Moto II powered on and nearby for BLE testing
3. **Optional:** Run nRF Connect on iPhone to cross-reference GATT profile with our findings
