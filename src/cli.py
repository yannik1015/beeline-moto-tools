"""Interactive CLI for communicating with a Beeline Moto II."""

import asyncio
import shlex
import sys

from .scanner import find_beelines, scan_all
from .connection import BeelineConnection
from . import protocol as proto
from .config import load_config, save_last_device, clear_last_device


HELP_TEXT = """\
Beeline Moto II CLI — Commands:

  Connection:
    scan                       Scan for Beeline devices
    scan all                   Scan all BLE devices
    connect [address]          Connect to device (auto-selects if one found)
    disconnect                 Disconnect
    forget                     Clear saved device (disable auto-reconnect)
    battery                    Read battery level

  Device Info:
    firmware                   Get firmware version
    hardware                   Get hardware version
    device_id                  Get device unique identifier
    mac                        Get MAC address
    charge                     Get charge status

  Navigation:
    bearing <degrees>          Set compass bearing (0-360)
    gps_bearing <degrees>      Set GPS-derived bearing
    distance <meters>          Set distance
    speed <value>              Set speed (in display units)
    speed_limit <value>        Set speed limit
    screen <name|id>           Set screen (e.g. 'navigation', 'speedometer', 0)
    junction <type> [exit] [road]  Set junction indicator
    route_status <status>      Set route status (on_route, off_route_reroute_enabled, ...)
    distance_to_dest <meters>  Set distance to destination
    eta <HH:MM>                Set ETA (24h format)
    eta clear                  Clear ETA

  Ride:
    start_ride                 Start ride (current timestamp)
    end_ride                   End ride

  Misc:
    backlight <on|off>         Toggle backlight
    beep [count] [on] [off]    Play beeps
    phone_battery <0-100>      Set phone battery level
    reboot                     Reboot device

  Raw:
    raw <hex bytes>            Send raw bytes (e.g. 'raw 09 00 B4')
    log                        Show RX log

  help                         Show this help
  quit / exit                  Exit
"""


def parse_screen(arg: str) -> proto.Screen:
    """Parse screen name or ID."""
    try:
        return proto.Screen(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.Screen[name]
    except KeyError:
        names = [s.name.lower() for s in proto.Screen]
        raise ValueError(f"Unknown screen '{arg}'. Options: {', '.join(names)}")


def parse_junction(arg: str) -> proto.Junction:
    """Parse junction type name."""
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.Junction[name]
    except KeyError:
        names = [j.name.lower() for j in proto.Junction]
        raise ValueError(f"Unknown junction '{arg}'. Options: {', '.join(names)}")


def parse_route_status(arg: str) -> proto.RouteStatus:
    """Parse route status name."""
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.RouteStatus[name]
    except KeyError:
        names = [s.name.lower() for s in proto.RouteStatus]
        raise ValueError(f"Unknown route status '{arg}'. Options: {', '.join(names)}")


async def main() -> None:
    conn: BeelineConnection | None = None
    last_scan: dict[str, "BLEDevice"] = {}  # address -> BLEDevice from last scan

    print("Beeline Moto II CLI")
    print("Type 'help' for commands, 'quit' to exit.\n")

    # Auto-reconnect to last device
    config = load_config()
    last_device = config.get("last_device")
    if last_device:
        addr = last_device["address"]
        name = last_device.get("name", addr)
        print(f"Reconnecting to {name}...")
        try:
            devices = await find_beelines(timeout=5.0)
            match = next((d for d in devices if d.address == addr), None)
            if match:
                conn = BeelineConnection(match)
                await conn.connect()
            else:
                print(f"Device not found. Starting normally.\n")
        except Exception as e:
            print(f"Auto-reconnect failed: {e}\n")

    while True:
        try:
            line = await asyncio.get_event_loop().run_in_executor(
                None, lambda: input("beeline> ")
            )
        except (EOFError, KeyboardInterrupt):
            print()
            break

        line = line.strip()
        if not line:
            continue

        try:
            parts = shlex.split(line)
        except ValueError:
            parts = line.split()

        cmd = parts[0].lower()
        args = parts[1:]

        try:
            # Connection commands
            if cmd == "help":
                print(HELP_TEXT)

            elif cmd in ("quit", "exit"):
                break

            elif cmd == "scan":
                if args and args[0].lower() == "all":
                    devices = await scan_all()
                else:
                    devices = await find_beelines()
                last_scan = {d.address: d for d in devices}

            elif cmd == "connect":
                if conn and conn.is_connected:
                    print("Already connected. Disconnect first.")
                    continue
                if args:
                    addr = last_scan.get(args[0], args[0])
                else:
                    # Try saved device first
                    config = load_config()
                    saved = config.get("last_device")
                    if saved:
                        print(f"Connecting to saved device: {saved.get('name', saved['address'])}...")
                        devices = await find_beelines(timeout=5.0)
                        match = next((d for d in devices if d.address == saved["address"]), None)
                        if match:
                            addr = match
                        else:
                            print("Saved device not found. Scanning...")
                            if not devices:
                                print("No Beeline devices found.")
                                continue
                            if len(devices) == 1:
                                addr = devices[0]
                                print(f"Auto-selecting: {devices[0].name} [{devices[0].address}]")
                            else:
                                print("Multiple devices found. Specify address:")
                                for i, d in enumerate(devices):
                                    print(f"  {i}: {d.name} [{d.address}]")
                                continue
                    else:
                        devices = await find_beelines()
                        if not devices:
                            print("No Beeline devices found.")
                            continue
                        if len(devices) == 1:
                            addr = devices[0]
                            print(f"Auto-selecting: {devices[0].name} [{devices[0].address}]")
                        else:
                            print("Multiple devices found. Specify address:")
                            for i, d in enumerate(devices):
                                print(f"  {i}: {d.name} [{d.address}]")
                            continue
                conn = BeelineConnection(addr)
                await conn.connect()
                # Save for auto-reconnect
                if hasattr(addr, "address"):
                    save_last_device(addr.address, addr.name or addr.address)
                else:
                    save_last_device(str(addr), str(addr))

            elif cmd == "disconnect":
                if conn:
                    await conn.disconnect()
                    conn = None
                else:
                    print("Not connected.")

            elif cmd == "forget":
                clear_last_device()
                print("Saved device cleared.")

            elif cmd == "battery":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                level = await conn.read_battery()
                if level is not None:
                    print(f"Battery: {level}%")

            # Device info
            elif cmd == "firmware":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send_and_wait(proto.get_firmware_version())

            elif cmd == "hardware":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send_and_wait(proto.get_hardware_version())

            elif cmd == "device_id":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send_and_wait(proto.get_device_id())

            elif cmd == "mac":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send_and_wait(proto.get_mac_address())

            elif cmd == "charge":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send_and_wait(proto.get_charge_status())

            # Navigation
            elif cmd == "bearing":
                if not args:
                    print("Usage: bearing <degrees>")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.set_bearing(float(args[0])))

            elif cmd == "gps_bearing":
                if not args:
                    print("Usage: gps_bearing <degrees>")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.set_gps_bearing(float(args[0])))

            elif cmd == "distance":
                if not args:
                    print("Usage: distance <meters>")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.set_distance(float(args[0])))

            elif cmd == "speed":
                if not args:
                    print("Usage: speed <value>")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.set_speed(float(args[0])))

            elif cmd == "speed_limit":
                if not args:
                    print("Usage: speed_limit <value>")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.set_speed_limit(float(args[0])))

            elif cmd == "screen":
                if not args:
                    print("Usage: screen <name|id>")
                    print(f"  Options: {', '.join(s.name.lower() for s in proto.Screen)}")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                screen = parse_screen(args[0])
                await conn.send(proto.set_screen(screen))

            elif cmd == "junction":
                if not args:
                    print("Usage: junction <type> [exit_number] [road_ref]")
                    print("  Common types: turn_left, turn_right, straight, roundabout_clockwise")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                junc = parse_junction(args[0])
                exit_num = int(args[1]) if len(args) > 1 else 0
                road = args[2] if len(args) > 2 else ""
                await conn.send(proto.set_junction_indicator(junc, exit_num, road))

            elif cmd == "route_status":
                if not args:
                    print("Usage: route_status <status>")
                    print(f"  Options: {', '.join(s.name.lower() for s in proto.RouteStatus)}")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                status = parse_route_status(args[0])
                await conn.send(proto.set_route_status(status))

            elif cmd == "distance_to_dest":
                if not args:
                    print("Usage: distance_to_dest <meters>")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.set_distance_to_destination(float(args[0])))

            elif cmd == "eta":
                if not args:
                    print("Usage: eta <HH:MM> or 'eta clear'")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                if args[0].lower() == "clear":
                    await conn.send(proto.clear_eta())
                else:
                    h, m = args[0].split(":")
                    await conn.send(proto.set_eta(int(h), int(m)))

            # Ride
            elif cmd == "start_ride":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                import time
                await conn.send(proto.set_phone_app_status(proto.PhoneAppStatus.FOREGROUND_OR_RIDING))
                await conn.send(proto.set_ride_status(int(time.time())))
                await conn.send(proto.set_screen(proto.Screen.NAVIGATION))

            elif cmd == "end_ride":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.set_ride_status(0))
                await conn.send(proto.set_screen(proto.Screen.CLOCK))
                await conn.send(proto.set_phone_app_status(proto.PhoneAppStatus.BACKGROUND))

            # Misc
            elif cmd == "backlight":
                if not args:
                    print("Usage: backlight <on|off>")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                on = args[0].lower() in ("on", "1", "true", "yes")
                await conn.send(proto.set_backlight(on))

            elif cmd == "beep":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                count = int(args[0]) if len(args) > 0 else 1
                on_dur = int(args[1]) if len(args) > 1 else 50
                off_dur = int(args[2]) if len(args) > 2 else 50
                await conn.send(proto.play_beeps(count, on_dur, off_dur))

            elif cmd == "phone_battery":
                if not args:
                    print("Usage: phone_battery <0-100>")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.set_phone_battery_level(int(args[0])))

            elif cmd == "reboot":
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                await conn.send(proto.reboot())

            # Raw
            elif cmd == "raw":
                if not args:
                    print("Usage: raw <hex bytes> (e.g. 'raw 09 00 B4')")
                    continue
                if not conn or not conn.is_connected:
                    print("Not connected.")
                    continue
                hex_str = "".join(args)
                data = bytes.fromhex(hex_str)
                print(f"  Sending: {proto.format_command(data)}")
                await conn.send(data)

            elif cmd == "log":
                if not conn:
                    print("Not connected.")
                    continue
                if not conn._rx_log:
                    print("No RX messages logged.")
                else:
                    for i, msg in enumerate(conn._rx_log):
                        print(f"  [{i}] {proto.decode_rx(msg)}")

            else:
                print(f"Unknown command: {cmd}. Type 'help' for options.")

        except Exception as e:
            print(f"Error: {e}")

    # Cleanup
    if conn and conn.is_connected:
        await conn.disconnect()


def run() -> None:
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run()
