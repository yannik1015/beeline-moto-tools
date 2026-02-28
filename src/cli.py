"""Interactive TUI for communicating with a Beeline Moto II."""

import shlex
import textwrap

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.reactive import reactive
from textual.widgets import Header, Input, ListView, RichLog, Static
from textual import work

from .scanner import find_beelines, scan_all
from .connection import BeelineConnection
from . import protocol as proto
from .config import load_config, save_last_device, clear_last_device
from .devices import DeviceManager
from .devices_panel import DevicesPanel
from .suggester import CommandSuggester
from .history import CommandHistory


HELP_TEXT = """\
Connection:
  scan                       Scan for Beeline devices
  scan all                   Scan all BLE devices
  connect [address]          Connect to device
  disconnect                 Disconnect
  forget                     Clear saved device
  battery                    Read battery level

Device Info:
  firmware                   Get firmware version
  hardware                   Get hardware version
  device_id                  Get device identifier
  mac                        Get MAC address
  charge                     Get charge status

Navigation:
  bearing <degrees>          Set compass bearing (0-360)
  gps_bearing <degrees>      Set GPS-derived bearing
  anticipation <degrees>     Set look-ahead bearing
  distance <meters>          Set distance
  speed <value>              Set speed
  speed_limit <value>        Set speed limit
  screen <name|id>           Set screen (V2)
  screen_v3 <loop> <screen>  Set screen (V3 loop+screen)
  nav_overlay <type> [dur]   Set navigation overlay
  junction <type> [exit]     Set junction indicator
  route_status <status>      Set route status
  route_progress <0-100>     Set route progress percent
  distance_to_dest <meters>  Set distance to destination
  waypoint <current> <total> Set waypoint info
  eta <HH:MM>               Set ETA (24h format)
  eta clear                  Clear ETA
  time_remaining <HH:MM>     Set time remaining
  notification <type> [dur]  Show notification screen

Protobuf:
  destination <name>         Send a test destination
  destinations <n1> [n2]...  Send multiple destinations

Ride:
  start_ride [arrow|map]     Start ride (default: arrow)
  end_ride                   End ride
  app_status <fg|bg>         Set phone app status
  moving_state <state>       Set moving state
  end_ride_button <on|off>   Show/hide end ride button
  ride_stats <dist> [elev] [spd] [time]  Set ride statistics

Misc:
  backlight <on|off>         Toggle backlight
  beep [count] [on] [off]    Play beeps
  led <fx> <r> <g> <b>       Set LED effect + color
  phone_battery <0-100>      Set phone battery level
  setting <type> <value>     Set device setting
  reboot                     Reboot device

Raw:
  raw <hex bytes>            Send raw bytes
  log                        Show RX log

  help / ?                   Show this help
  quit / exit                Exit\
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


def parse_screen_loop(arg: str) -> proto.ScreenLoop:
    """Parse screen loop name or ID."""
    try:
        return proto.ScreenLoop(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.ScreenLoop[name]
    except KeyError:
        names = [s.name.lower() for s in proto.ScreenLoop]
        raise ValueError(f"Unknown screen loop '{arg}'. Options: {', '.join(names)}")


def parse_loop_screen(arg: str) -> proto.LoopScreen:
    """Parse loop screen name or ID."""
    try:
        return proto.LoopScreen(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.LoopScreen[name]
    except KeyError:
        names = [s.name.lower() for s in proto.LoopScreen]
        raise ValueError(f"Unknown loop screen '{arg}'. Options: {', '.join(names)}")


def parse_nav_overlay(arg: str) -> proto.NavOverlay:
    """Parse navigation overlay name or ID."""
    try:
        return proto.NavOverlay(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.NavOverlay[name]
    except KeyError:
        names = [s.name.lower() for s in proto.NavOverlay]
        raise ValueError(f"Unknown overlay '{arg}'. Options: {', '.join(names)}")


def parse_notification(arg: str) -> proto.NotificationType:
    """Parse notification type name or ID."""
    try:
        return proto.NotificationType(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.NotificationType[name]
    except KeyError:
        names = [s.name.lower() for s in proto.NotificationType]
        raise ValueError(f"Unknown notification '{arg}'. Options: {', '.join(names)}")


def parse_moving_state(arg: str) -> proto.MovingState:
    """Parse moving state name or ID."""
    try:
        return proto.MovingState(int(arg))
    except (ValueError, KeyError):
        pass
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.MovingState[name]
    except KeyError:
        names = [s.name.lower() for s in proto.MovingState]
        raise ValueError(f"Unknown moving state '{arg}'. Options: {', '.join(names)}")


def parse_route_status(arg: str) -> proto.RouteStatus:
    """Parse route status name."""
    name = arg.upper().replace("-", "_").replace(" ", "_")
    try:
        return proto.RouteStatus[name]
    except KeyError:
        names = [s.name.lower() for s in proto.RouteStatus]
        raise ValueError(f"Unknown route status '{arg}'. Options: {', '.join(names)}")


class CommandInput(Input):
    """Input widget with tab-accept and command history navigation."""

    def __init__(self, history: CommandHistory, **kwargs):
        super().__init__(**kwargs)
        self.history = history
        self._saved_value: str = ""

    def _on_key(self, event) -> None:
        if event.key == "tab" and self._suggestion:
            event.prevent_default()
            event.stop()
            self.value = self._suggestion
            self.cursor_position = len(self.value)
        elif event.key == "up":
            event.prevent_default()
            event.stop()
            if self.history._nav_index is None:
                self._saved_value = self.value
            entry = self.history.navigate_up()
            if entry is not None:
                self.value = entry
                self.cursor_position = len(self.value)
        elif event.key == "down":
            event.prevent_default()
            event.stop()
            entry = self.history.navigate_down()
            if entry is not None:
                self.value = entry
                self.cursor_position = len(self.value)
            else:
                self.value = self._saved_value
                self.cursor_position = len(self.value)


class BeelineApp(App):
    """Beeline Moto II TUI."""

    TITLE = "Beeline Moto II"

    BINDINGS = [
        Binding("question_mark", "show_help", "Help", priority=True, show=False),
        Binding("slash", "toggle_devices", "Devices", priority=True, show=False),
        Binding("q", "quit_app", "Quit", priority=True, show=False),
    ]

    CSS = """
    RichLog {
        height: 1fr;
    }
    #input-bar {
        height: auto;
        dock: bottom;
    }
    #prompt {
        width: auto;
        height: 3;
        padding: 0 1;
        content-align: left middle;
        color: $accent;
    }
    #command-input {
        width: 1fr;
    }
    #keyhints {
        text-align: right;
        color: $text-muted;
        height: 1;
        padding: 0 1;
    }
    #main-area {
        height: 1fr;
    }
    #help-panel {
        width: 62;
        display: none;
        border-left: tall $surface-lighten-2;
        padding: 1 2;
        background: $surface;
    }
    """

    help_visible: reactive[bool] = reactive(False)
    devices_visible: reactive[bool] = reactive(False)

    def __init__(self):
        super().__init__()
        self.conn: BeelineConnection | None = None
        self.last_scan: dict = {}
        self.history = CommandHistory()
        self.device_manager = DeviceManager()

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static(
            Text("[/] toggle devices / [?] toggle help / [q] quit"),
            id="keyhints",
        )
        with Horizontal(id="main-area"):
            yield DevicesPanel(id="devices-panel")
            yield RichLog(id="log", highlight=True, markup=True)
            with VerticalScroll(id="help-panel"):
                yield Static(Text(HELP_TEXT), id="help-text")
        with Horizontal(id="input-bar"):
            yield Static("beeline>", id="prompt")
            yield CommandInput(
                self.history,
                placeholder="Type a command...",
                id="command-input",
                suggester=CommandSuggester(),
            )

    def on_mount(self) -> None:
        self.query_one(CommandInput).focus()
        self.auto_reconnect()

    def action_show_help(self) -> None:
        self.help_visible = not self.help_visible

    def watch_help_visible(self, value: bool) -> None:
        try:
            panel = self.query_one("#help-panel")
            panel.display = value
        except Exception:
            pass

    def action_toggle_devices(self) -> None:
        self.devices_visible = not self.devices_visible

    def watch_devices_visible(self, value: bool) -> None:
        try:
            panel = self.query_one("#devices-panel", DevicesPanel)
            panel.display = value
            if value:
                self._refresh_device_list()
                panel.query_one("#device-list", ListView).focus()
            else:
                self.query_one(CommandInput).focus()
        except Exception:
            pass

    def _refresh_device_list(self) -> None:
        try:
            panel = self.query_one("#devices-panel", DevicesPanel)
            connected_addr = self.conn.address if self.conn and self.conn.is_connected else None
            panel.refresh_devices(self.device_manager.devices, connected_addr)
        except Exception:
            pass

    async def action_quit_app(self) -> None:
        if self.conn and self.conn.is_connected:
            await self.conn.disconnect()
        self.exit()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.value == "?":
            event.input.clear()
            self.help_visible = not self.help_visible
        elif event.value == "q":
            event.input.clear()
            self.run_worker(self.action_quit_app())

    # --- Log helpers ---

    def log_tx(self, msg: str) -> None:
        self.query_one("#log", RichLog).write(Text(f"  → TX: {msg}", style="cyan"))

    def log_rx(self, msg: str) -> None:
        self.query_one("#log", RichLog).write(Text(f"  ← RX: {msg}", style="green"))

    def log_info(self, msg: str) -> None:
        self.query_one("#log", RichLog).write(Text(msg, style="yellow"))

    def log_system(self, msg: str) -> None:
        self.query_one("#log", RichLog).write(Text(msg, style="dim"))

    def log_error(self, msg: str) -> None:
        self.query_one("#log", RichLog).write(Text(msg, style="red"))

    # --- Callbacks for connection/scanner ---

    def _scanner_log(self, msg: str) -> None:
        self.log_system(msg)

    def _connection_log(self, msg: str, level: str = "info") -> None:
        if level == "tx":
            self.log_tx(msg)
        elif level == "rx":
            self.log_rx(msg)
        elif level == "error":
            self.log_error(msg)
        else:
            self.log_system(msg)

    # --- Auto-reconnect ---

    @work(thread=False)
    async def auto_reconnect(self) -> None:
        default = self.device_manager.get_default()
        if not default:
            return
        self.log_system(f"Reconnecting to {default.name}...")
        try:
            conn = BeelineConnection(default.address, log_callback=self._connection_log)
            await conn.connect()
            self.conn = conn
            self._refresh_device_list()
        except Exception as e:
            self.log_error(f"Auto-reconnect failed: {e}")

    # --- Device panel handlers ---

    @work(thread=False)
    async def on_devices_panel_scan_requested(self, event: DevicesPanel.ScanRequested) -> None:
        panel = self.query_one("#devices-panel", DevicesPanel)
        panel.set_scanning(True)
        try:
            self.device_manager.clear_scanned()
            if event.scan_all:
                results = await scan_all(log=self._scanner_log)
                for device, is_bee in results:
                    self.device_manager.add_from_scan(
                        device.address, device.name or device.address, is_beeline=is_bee,
                    )
            else:
                devices = await find_beelines(log=self._scanner_log)
                for d in devices:
                    self.device_manager.add_from_scan(
                        d.address, d.name or d.address, is_beeline=True,
                    )
        finally:
            panel.set_scanning(False)
            self._refresh_device_list()

    @work(thread=False)
    async def on_devices_panel_connect_requested(self, event: DevicesPanel.ConnectRequested) -> None:
        entry = self.device_manager._find(event.address)
        if not entry or not entry.is_beeline:
            return
        if self.conn and self.conn.is_connected:
            if self.conn.address == event.address:
                await self.conn.disconnect()
                self.conn = None
            else:
                self.log_error("Already connected to another device. Disconnect first.")
                return
        else:
            self.conn = BeelineConnection(event.address, log_callback=self._connection_log)
            await self.conn.connect()
            self.device_manager.mark_known(event.address)
        self._refresh_device_list()

    def on_devices_panel_forget_requested(self, event: DevicesPanel.ForgetRequested) -> None:
        self.device_manager.forget(event.address)
        self.log_info(f"Forgot device {event.address}")
        self._refresh_device_list()

    def on_devices_panel_default_requested(self, event: DevicesPanel.DefaultRequested) -> None:
        entry = self.device_manager._find(event.address)
        if not entry or not entry.is_beeline:
            return
        self.device_manager.toggle_default(event.address)
        self._refresh_device_list()

    # --- Command dispatch ---

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        line = event.value.strip()
        event.input.clear()
        if not line:
            return
        self.history.append(line)
        self.history.reset_navigation()
        await self._dispatch(line)

    async def _dispatch(self, line: str) -> None:
        self.log_info(f"beeline> {line}")

        try:
            parts = shlex.split(line)
        except ValueError:
            parts = line.split()

        cmd = parts[0].lower()
        args = parts[1:]

        try:
            if cmd in ("help", "?"):
                self.help_visible = not self.help_visible

            elif cmd in ("quit", "exit"):
                if self.conn and self.conn.is_connected:
                    await self.conn.disconnect()
                self.exit()

            elif cmd == "scan":
                if args and args[0].lower() == "all":
                    results = await scan_all(log=self._scanner_log)
                    devices = [d for d, _ in results]
                else:
                    devices = await find_beelines(log=self._scanner_log)
                self.last_scan = {d.address: d for d in devices}

            elif cmd == "connect":
                if self.conn and self.conn.is_connected:
                    self.log_error("Already connected. Disconnect first.")
                    return
                if args:
                    addr = self.last_scan.get(args[0], args[0])
                else:
                    config = load_config()
                    saved = config.get("last_device")
                    if saved:
                        self.log_system(
                            f"Connecting to saved device: {saved.get('name', saved['address'])}..."
                        )
                        devices = await find_beelines(timeout=5.0, log=self._scanner_log)
                        match = next(
                            (d for d in devices if d.address == saved["address"]), None
                        )
                        if match:
                            addr = match
                        else:
                            self.log_system("Saved device not found. Scanning...")
                            if not devices:
                                self.log_error("No Beeline devices found.")
                                return
                            if len(devices) == 1:
                                addr = devices[0]
                                self.log_info(
                                    f"Auto-selecting: {devices[0].name} [{devices[0].address}]"
                                )
                            else:
                                self.log_info("Multiple devices found. Specify address:")
                                for i, d in enumerate(devices):
                                    self.log_info(f"  {i}: {d.name} [{d.address}]")
                                return
                    else:
                        devices = await find_beelines(log=self._scanner_log)
                        if not devices:
                            self.log_error("No Beeline devices found.")
                            return
                        if len(devices) == 1:
                            addr = devices[0]
                            self.log_info(
                                f"Auto-selecting: {devices[0].name} [{devices[0].address}]"
                            )
                        else:
                            self.log_info("Multiple devices found. Specify address:")
                            for i, d in enumerate(devices):
                                self.log_info(f"  {i}: {d.name} [{d.address}]")
                            return
                self.conn = BeelineConnection(addr, log_callback=self._connection_log)
                await self.conn.connect()
                if hasattr(addr, "address"):
                    save_last_device(addr.address, addr.name or addr.address)
                else:
                    save_last_device(str(addr), str(addr))

            elif cmd == "disconnect":
                if self.conn:
                    await self.conn.disconnect()
                    self.conn = None
                else:
                    self.log_error("Not connected.")

            elif cmd == "forget":
                clear_last_device()
                self.log_info("Saved device cleared.")

            elif cmd == "battery":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                level = await self.conn.read_battery()
                if level is not None:
                    self.log_info(f"Battery: {level}%")

            elif cmd == "firmware":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send_and_wait(proto.get_firmware_version())

            elif cmd == "hardware":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send_and_wait(proto.get_hardware_version())

            elif cmd == "device_id":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send_and_wait(proto.get_device_id())

            elif cmd == "mac":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send_and_wait(proto.get_mac_address())

            elif cmd == "charge":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send_and_wait(proto.get_charge_status())

            elif cmd == "bearing":
                if not args:
                    self.log_info("Usage: bearing <degrees>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_bearing(float(args[0])))

            elif cmd == "gps_bearing":
                if not args:
                    self.log_info("Usage: gps_bearing <degrees>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_gps_bearing(float(args[0])))

            elif cmd == "anticipation":
                if not args:
                    self.log_info("Usage: anticipation <degrees>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_anticipation_bearing(float(args[0])))

            elif cmd == "distance":
                if not args:
                    self.log_info("Usage: distance <meters>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_distance(float(args[0])))

            elif cmd == "speed":
                if not args:
                    self.log_info("Usage: speed <value>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_speed(float(args[0])))

            elif cmd == "speed_limit":
                if not args:
                    self.log_info("Usage: speed_limit <value>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_speed_limit(float(args[0])))

            elif cmd == "screen":
                if not args:
                    self.log_info("Usage: screen <name|id>")
                    opts = ", ".join(s.name.lower() for s in proto.Screen)
                    for line in textwrap.wrap(f"  Options: {opts}", width=72, subsequent_indent="    "):
                        self.log_info(line)
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                screen = parse_screen(args[0])
                await self.conn.send(proto.set_screen(screen))

            elif cmd == "screen_v3":
                if len(args) < 2:
                    self.log_info("Usage: screen_v3 <loop> <screen>")
                    loops = ", ".join(s.name.lower() for s in proto.ScreenLoop)
                    screens = ", ".join(s.name.lower() for s in proto.LoopScreen)
                    self.log_info(f"  Loops: {loops}")
                    self.log_info(f"  Screens: {screens}")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                loop = parse_screen_loop(args[0])
                scr = parse_loop_screen(args[1])
                await self.conn.send(proto.set_screen_v3(loop, scr))

            elif cmd == "nav_overlay":
                if not args:
                    self.log_info("Usage: nav_overlay <type> [duration_10ms]")
                    opts = ", ".join(s.name.lower() for s in proto.NavOverlay)
                    self.log_info(f"  Options: {opts}")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                overlay = parse_nav_overlay(args[0])
                dur = int(args[1]) if len(args) > 1 else 0
                await self.conn.send(proto.set_navigation_overlay(overlay, dur))

            elif cmd == "junction":
                if not args:
                    self.log_info("Usage: junction <type> [exit_number] [road_ref]")
                    self.log_info(
                        "  Common types: turn_left, turn_right, straight, roundabout_clockwise"
                    )
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                junc = parse_junction(args[0])
                exit_num = int(args[1]) if len(args) > 1 else 0
                road = args[2] if len(args) > 2 else ""
                await self.conn.send(proto.set_junction_indicator(junc, exit_num, road))

            elif cmd == "route_status":
                if not args:
                    self.log_info("Usage: route_status <status>")
                    opts = ", ".join(s.name.lower() for s in proto.RouteStatus)
                    for line in textwrap.wrap(f"  Options: {opts}", width=72, subsequent_indent="    "):
                        self.log_info(line)
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                status = parse_route_status(args[0])
                await self.conn.send(proto.set_route_status(status))

            elif cmd == "route_progress":
                if not args:
                    self.log_info("Usage: route_progress <0-100>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_route_progress(float(args[0]) / 100.0))

            elif cmd == "distance_to_dest":
                if not args:
                    self.log_info("Usage: distance_to_dest <meters>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_distance_to_destination(float(args[0])))

            elif cmd == "eta":
                if not args:
                    self.log_info("Usage: eta <HH:MM> or 'eta clear'")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                if args[0].lower() == "clear":
                    await self.conn.send(proto.clear_eta())
                else:
                    h, m = args[0].split(":")
                    await self.conn.send(proto.set_eta(int(h), int(m)))

            elif cmd == "time_remaining":
                if not args:
                    self.log_info("Usage: time_remaining <HH:MM>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                h, m = args[0].split(":")
                await self.conn.send(proto.set_time_remaining(int(h), int(m)))

            elif cmd == "waypoint":
                if len(args) < 2:
                    self.log_info("Usage: waypoint <current> <total>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_waypoint_info(int(args[0]), int(args[1])))

            elif cmd == "notification":
                if not args:
                    self.log_info("Usage: notification <type> [duration_secs]")
                    opts = ", ".join(s.name.lower() for s in proto.NotificationType)
                    self.log_info(f"  Options: {opts}")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                notif = parse_notification(args[0])
                dur = float(args[1]) if len(args) > 1 else 3.0
                await self.conn.send(proto.set_notification_screen(notif, dur))

            elif cmd == "destination":
                if not args:
                    self.log_info("Usage: destination <name>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                name = " ".join(args)
                packets = proto.set_destinations([(1, 1, name)])
                self.log_info(f"Sending destination: {name} ({len(packets)} packets)")
                await self.conn.send_framed(packets)

            elif cmd == "destinations":
                if not args:
                    self.log_info("Usage: destinations <name1> [name2] ...")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                dests = [(1, i + 1, name) for i, name in enumerate(args)]
                packets = proto.set_destinations(dests)
                self.log_info(
                    f"Sending {len(dests)} destination(s) ({len(packets)} packets)"
                )
                await self.conn.send_framed(packets)

            elif cmd == "start_ride":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                mode = args[0].lower() if args else "arrow"
                if mode == "map":
                    screen = proto.Screen.NAVIGATION_MAP
                elif mode == "arrow":
                    screen = proto.Screen.NAVIGATION
                else:
                    self.log_error("Unknown mode. Use 'arrow' or 'map'.")
                    return
                await self.conn.send(
                    proto.set_phone_app_status(proto.PhoneAppStatus.FOREGROUND_OR_RIDING)
                )
                # Match APK test tool: screen first (V2 2-byte), then ride status
                await self.conn.send(proto.set_screen(screen))
                await self.conn.send(proto.set_ride_status(1))
                # Send initial nav data to clear the device spinner
                await self.conn.send(
                    proto.set_navigation_overlay(proto.NavOverlay.DISTANCE)
                )
                await self.conn.send(proto.set_route_status(proto.RouteStatus.ON_ROUTE))
                await self.conn.send(proto.set_gps_bearing(0))
                await self.conn.send(proto.set_bearing(0))
                await self.conn.send(proto.set_distance(0))

            elif cmd == "end_ride":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.end_ride_status())
                await self.conn.send(
                    proto.set_phone_app_status(proto.PhoneAppStatus.BACKGROUND)
                )

            elif cmd == "app_status":
                if not args:
                    self.log_info("Usage: app_status <foreground|background>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                s = args[0].lower()
                if s in ("fg", "foreground", "riding"):
                    status = proto.PhoneAppStatus.FOREGROUND_OR_RIDING
                elif s in ("bg", "background"):
                    status = proto.PhoneAppStatus.BACKGROUND
                else:
                    self.log_error("Use 'foreground'/'fg' or 'background'/'bg'.")
                    return
                await self.conn.send(proto.set_phone_app_status(status))

            elif cmd == "moving_state":
                if not args:
                    self.log_info("Usage: moving_state <stationary|moving>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                state = parse_moving_state(args[0])
                await self.conn.send(proto.set_moving_state(state))

            elif cmd == "end_ride_button":
                if not args:
                    self.log_info("Usage: end_ride_button <on|off>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                visible = args[0].lower() in ("on", "1", "true", "yes", "show")
                await self.conn.send(proto.set_end_ride_button(visible))

            elif cmd == "ride_stats":
                if not args:
                    self.log_info("Usage: ride_stats <distance_m> [elevation_m] [avg_speed] [moving_time_s]")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                dist = int(args[0])
                elev = int(args[1]) if len(args) > 1 else 0
                spd = int(float(args[2]) * 100) if len(args) > 2 else 0
                time_s = int(args[3]) if len(args) > 3 else 0
                await self.conn.send(proto.set_current_ride_stats(dist, elev, spd, time_s))

            elif cmd == "backlight":
                if not args:
                    self.log_info("Usage: backlight <on|off>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                on = args[0].lower() in ("on", "1", "true", "yes")
                await self.conn.send(proto.set_backlight(on))

            elif cmd == "beep":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                count = int(args[0]) if len(args) > 0 else 1
                on_dur = int(args[1]) if len(args) > 1 else 50
                off_dur = int(args[2]) if len(args) > 2 else 50
                await self.conn.send(proto.play_beeps(count, on_dur, off_dur))

            elif cmd == "phone_battery":
                if not args:
                    self.log_info("Usage: phone_battery <0-100>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_phone_battery_level(int(args[0])))

            elif cmd == "led":
                if len(args) < 4:
                    self.log_info("Usage: led <effect> <r> <g> <b> [count] [transition]")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                fx = int(args[0])
                r, g, b = int(args[1]), int(args[2]), int(args[3])
                count = int(args[4]) if len(args) > 4 else 1
                trans = int(args[5]) if len(args) > 5 else 0
                await self.conn.send(proto.set_led(fx, r, g, b, count, trans))

            elif cmd == "setting":
                if len(args) < 2:
                    self.log_info("Usage: setting <type> <value>")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.set_setting(int(args[0]), int(args[1])))

            elif cmd == "reboot":
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                await self.conn.send(proto.reboot())

            elif cmd == "raw":
                if not args:
                    self.log_info("Usage: raw <hex bytes> (e.g. 'raw 09 00 B4')")
                    return
                if not self.conn or not self.conn.is_connected:
                    self.log_error("Not connected.")
                    return
                hex_str = "".join(args)
                data = bytes.fromhex(hex_str)
                self.log_info(f"Sending: {proto.format_command(data)}")
                await self.conn.send(data)

            elif cmd == "log":
                if not self.conn:
                    self.log_error("Not connected.")
                    return
                if not self.conn._rx_log:
                    self.log_info("No RX messages logged.")
                else:
                    for i, msg in enumerate(self.conn._rx_log):
                        self.log_info(f"  [{i}] {proto.decode_rx(msg)}")

            else:
                self.log_error(f"Unknown command: {cmd}. Type 'help' or '?' for options.")

        except Exception as e:
            self.log_error(f"Error: {e}")


def run() -> None:
    app = BeelineApp()
    app.run()


if __name__ == "__main__":
    run()
