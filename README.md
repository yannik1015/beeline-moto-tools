# Beeline Moto CLI

A terminal interface for communicating with [Beeline](https://beeline.co/) navigation devices over Bluetooth Low Energy — the Moto II and the classic generation (original Moto, Moto Metal, Moto Triumph, Velo, Velo 2).

Built by reverse-engineering the Beeline Android app's BLE protocol. Useful for testing, debugging, and exploring the device's capabilities outside the official app.

## Disclaimer

This software is provided for informational purposes only. Not for commercial use. Do not attempt to use it to navigate and especially not while riding a motorcycle.
This software was only tested on a Moto 1 device.

## Features

- Scan for and connect to Beeline devices over BLE
- Send navigation commands: bearing, distance, junctions, speed, ETA, route progress
- Control rides: start/end rides in arrow or map mode, set ride statistics
- Query device info: battery, firmware version, hardware version, charge status
- Control device hardware: backlight, LEDs, audio beeps, screen selection
- Decode and display incoming device notifications (button presses, screen changes, orientation)
- Remembers last connected device for quick reconnection
- Interactive TUI with command history, colour-coded output, and inline help
- Device model awareness: detects the connected model and warns when a command is not supported by it (e.g. polyline/LED commands on the classic Moto). Use `model <name>` to override, `model status` to inspect capabilities.

## Setup

Requires Python 3 and a Bluetooth adapter.

```bash
pip install -r requirements.txt
python beeline.py
```

### macOS Location Helper (for geomagnetics)

If CoreLocation prompts are blocked in your terminal app, build and run the bundled helper app. It requests location permissions and streams fixes to the CLI.

```bash
tools/build_location_helper.sh
codesign --deep --force --sign - tools/LocationHelper.app
open tools/LocationHelper.app
```

Then in the TUI:

```
geomagnetics_provider helper
geomagnetics_status
```

If you don’t see a prompt, check System Settings → Privacy & Security → Location Services and enable `LocationHelper`.

## Usage

The CLI launches an interactive terminal UI. Type `help` or press `?` to see available commands. Press `q` to quit.

Typical workflow:

```
scan                        # Find nearby Beeline devices
connect <address>           # Connect to a device
battery                     # Check battery level
start_ride arrow            # Begin a ride in arrow navigation mode
bearing 180                 # Point south
junction turn_right 50      # Show right turn in 50m
end_ride                    # Finish the ride
```

## Protocol

Communication uses a custom GATT service. Commands are sent as byte sequences over a TX characteristic, and the device responds with notifications on an RX characteristic.

Protocol details are documented in `apk-analysis/gatt-profile.md`, derived from decompiling the official Android app.

## Tests

```bash
pytest tests/
```
