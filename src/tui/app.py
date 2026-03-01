"""Interactive TUI for communicating with a Beeline Moto II."""

import asyncio
import shlex
import time

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.reactive import reactive
from textual.widgets import Header, Input, ListView, RichLog, Static
from textual import work
from textual.worker import Worker

from ..ble.scanner import find_beelines, scan_all
from ..ble.connection import BeelineConnection
from ..ble import protocol as proto
from ..commands import COMMAND_MAP, CommandContext
from ..devices import DeviceManager
from .device_info_modal import DeviceInfoModal
from .devices_panel import DevicesPanel
from .suggester import CommandSuggester
from .history import CommandHistory


HELP_TEXT = """\
Device Info:
  battery                    Read battery level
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
  s_start_ride [arrow|map]   Start ride sequence (default: arrow)
  s_end_ride                 End ride with device confirmation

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
  quit / exit                Exit

Shortcuts:
  /                          Toggle device panel
  ?                          Toggle help
  "                          Cancel running sequence
  q                          Quit\
"""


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


DEFAULT_KEYHINTS = "[/] toggle devices / [?] toggle help / [q] quit"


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
    #statusbar {
        height: 1;
        padding: 0 1;
    }
    #status-battery {
        width: auto;
        color: $text-muted;
    }
    #status-hints {
        width: 1fr;
        text-align: right;
        color: $text-muted;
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
    _sequence_name: reactive[str] = reactive("")

    def __init__(self):
        super().__init__()
        self.conn: BeelineConnection | None = None
        self.history = CommandHistory()
        self.device_manager = DeviceManager()
        self._sequence_worker: Worker | None = None
        self._battery_timer = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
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
        with Horizontal(id="statusbar"):
            yield Static("", id="status-battery")
            yield Static(Text(DEFAULT_KEYHINTS), id="status-hints")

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

    def watch__sequence_name(self, name: str) -> None:
        try:
            hints = self.query_one("#status-hints", Static)
            if name:
                hints.update(Text(f'⟳ Running sequence: {name}  |  [\"] cancel  |  {DEFAULT_KEYHINTS}'))
            else:
                hints.update(Text(DEFAULT_KEYHINTS))
        except Exception:
            pass

    @property
    def _battery(self) -> tuple[int, str] | None:
        """Read battery state from the connection, if available."""
        if self.conn and self.conn.is_connected and self.conn.charge_status:
            pct, status = self.conn.charge_status
            return (pct, status.name)
        return None

    def _refresh_device_list(self) -> None:
        try:
            panel = self.query_one("#devices-panel", DevicesPanel)
            connected_addr = self.conn.address if self.conn and self.conn.is_connected else None
            panel.refresh_devices(self.device_manager.devices, connected_addr, self._battery)
        except Exception:
            pass

    async def action_quit_app(self) -> None:
        self._stop_battery_polling()
        if self.conn and self.conn.is_connected:
            await self.conn.disconnect()
        self.exit()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.value == "?":
            event.input.clear()
            self.help_visible = not self.help_visible
        elif event.value == "/":
            event.input.clear()
            self.devices_visible = not self.devices_visible
        elif event.value == '"':
            event.input.clear()
            self._cancel_sequence()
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
            self.devices_visible = True
            return
        self.log_system(f"Reconnecting to {default.name}...")
        try:
            conn = BeelineConnection(default.address, log_callback=self._connection_log)
            await conn.connect()
            self.conn = conn
            info = await conn.fetch_device_info()
            if info:
                default.device_info = info
                self.device_manager._save()
            self._refresh_device_list()
            self._start_battery_polling()
        except Exception as e:
            detail = str(e) or type(e).__name__
            self.log_error(f"Auto-reconnect failed: {detail}")
            self.devices_visible = True

    def _update_status_battery(self) -> None:
        """Update the device name and battery indicator in the status bar."""
        try:
            widget = self.query_one("#status-battery", Static)
            battery = self._battery
            if battery:
                pct, status = battery
                if status == "CHARGING":
                    icon = "\u26a1\ufe0f"
                elif pct > 50:
                    icon = "\U0001f50b"
                else:
                    icon = "\U0001faab"
                entry = self.device_manager._find(self.conn.address)
                name = entry.name if entry else self.conn.address
                widget.update(Text(f"{name}  {icon} {pct}%"))
            else:
                widget.update("")
        except Exception:
            pass

    async def _poll_battery(self) -> None:
        """Fetch charge status from the device and refresh the UI."""
        if not self.conn or not self.conn.is_connected:
            return
        try:
            await self.conn.fetch_charge_status()
            self._refresh_device_list()
            self._update_status_battery()
        except Exception:
            pass

    def _start_battery_polling(self) -> None:
        """Start polling battery every 60 seconds."""
        self._stop_battery_polling()
        self._battery_timer = self.set_interval(60, self._poll_battery)
        # Also poll immediately
        self.run_worker(self._poll_battery(), exclusive=False)

    def _stop_battery_polling(self) -> None:
        """Stop battery polling and refresh the UI."""
        if self._battery_timer is not None:
            self._battery_timer.stop()
            self._battery_timer = None
        self._update_status_battery()

    def _cancel_sequence(self) -> None:
        """Cancel the currently running sequence, if any."""
        if self._sequence_worker and self._sequence_worker.is_running:
            self._sequence_worker.cancel()
        else:
            self.log_info("No sequence running.")

    @work(thread=False)
    async def _run_start_ride_sequence(self, screen: proto.Screen) -> None:
        """Full start-ride sequence."""
        conn = self.conn
        self._sequence_name = "start_ride"
        try:
            await conn.send(proto.set_phone_app_status(proto.PhoneAppStatus.FOREGROUND_OR_RIDING))
            await conn.send(proto.set_screen(screen))
            await asyncio.sleep(0.5)
            await conn.send(proto.set_ride_status(int(time.time())))
            await conn.send(proto.set_moving_state(proto.MovingState.MOVING))
            self.log_info("Ride started.")
        except asyncio.CancelledError:
            self.log_info("Sequence cancelled.")
        except Exception as e:
            self.log_error(f"Start ride failed: {e}")
        finally:
            self._sequence_name = ""
            self._sequence_worker = None

    @work(thread=False)
    async def _run_end_ride_sequence(self) -> None:
        """Full end-ride sequence with device confirmation."""
        conn = self.conn
        self._sequence_name = "end_ride"
        try:
            await conn.send(proto.set_end_ride_button(True))
            await conn.send(proto.set_screen(proto.Screen.END_RIDE_CONFIRMATION))
            self.log_info("Waiting for button press on device...")

            await conn.wait_for_rx(
                lambda d: len(d) >= 2 and d[0] == proto.RxNotification.USER_TRIGGERED_EVENT and d[1] == proto.UserEvent.END_RIDE,
                timeout=30.0,
            )

            self.log_info("Device confirmed — ending ride.")
            await conn.send(proto.end_ride_status())
            await conn.send(proto.set_screen(proto.Screen.RIDE_SUMMARY))
            await conn.send(proto.set_phone_app_status(proto.PhoneAppStatus.BACKGROUND))
            await conn.send(proto.set_end_ride_button(False))
            self.log_info("Ride ended.")
        except asyncio.TimeoutError:
            self.log_error("Timed out waiting for device confirmation.")
            try:
                await conn.send(proto.set_end_ride_button(False))
            except Exception:
                pass
        except asyncio.CancelledError:
            self.log_info("Sequence cancelled.")
            try:
                await conn.send(proto.set_end_ride_button(False))
            except Exception:
                pass
        except Exception as e:
            self.log_error(f"Sequence error: {e}")
        finally:
            self._sequence_name = ""
            self._sequence_worker = None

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
                self._stop_battery_polling()
                await self.conn.disconnect()
                self.conn = None
            else:
                self.log_error("Already connected to another device. Disconnect first.")
                return
        else:
            conn = BeelineConnection(event.address, log_callback=self._connection_log)
            try:
                await conn.connect()
            except Exception as e:
                detail = str(e) or type(e).__name__
                self.log_error(f"Connection failed: {detail}")
                return
            self.conn = conn
            self.device_manager.mark_known(event.address)
            if not self.device_manager.get_default():
                self.device_manager.toggle_default(event.address)
            info = await conn.fetch_device_info()
            if info:
                entry = self.device_manager._find(event.address)
                if entry:
                    entry.device_info = info
                    self.device_manager._save()
            self._start_battery_polling()
        self._refresh_device_list()

    async def on_devices_panel_forget_requested(self, event: DevicesPanel.ForgetRequested) -> None:
        if self.conn and self.conn.is_connected and self.conn.address == event.address:
            self._stop_battery_polling()
            await self.conn.disconnect()
            self.conn = None
        self.device_manager.forget(event.address)
        self.log_info(f"Forgot device {event.address}")
        self._refresh_device_list()

    def on_devices_panel_default_requested(self, event: DevicesPanel.DefaultRequested) -> None:
        entry = self.device_manager._find(event.address)
        if not entry or not entry.is_beeline:
            return
        self.device_manager.toggle_default(event.address)
        self._refresh_device_list()

    def on_devices_panel_info_requested(self, event: DevicesPanel.InfoRequested) -> None:
        entry = self.device_manager._find(event.address)
        if not entry:
            return
        is_connected = (
            self.conn is not None
            and self.conn.is_connected
            and self.conn.address == event.address
        )
        self.push_screen(DeviceInfoModal(entry, is_connected))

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

        cmd_obj = COMMAND_MAP.get(cmd)
        if not cmd_obj:
            self.log_error(f"Unknown command: {cmd}. Type 'help' or '?' for options.")
            return

        try:
            if cmd_obj.min_args and len(args) < cmd_obj.min_args:
                self.log_info(f"Usage: {cmd_obj.usage}")
                return

            if cmd_obj.needs_connection and (not self.conn or not self.conn.is_connected):
                self.log_error("Not connected.")
                return

            if cmd_obj.handler:
                ctx = CommandContext(
                    conn=self.conn,
                    log_info=self.log_info,
                    log_error=self.log_error,
                )
                await cmd_obj.handler(ctx, args)
            else:
                await self._handle_special(cmd_obj.name, args)

        except Exception as e:
            self.log_error(f"Error: {e}")

    async def _handle_special(self, cmd: str, args: list[str]) -> None:
        if cmd == "help":
            self.help_visible = not self.help_visible

        elif cmd == "quit":
            if self.conn and self.conn.is_connected:
                await self.conn.disconnect()
            self.exit()

        elif cmd == "log":
            if not self.conn:
                self.log_error("Not connected.")
                return
            if not self.conn._rx_log:
                self.log_info("No RX messages logged.")
            else:
                for i, msg in enumerate(self.conn._rx_log):
                    self.log_info(f"  [{i}] {proto.decode_rx(msg)}")

        elif cmd in ("start_ride", "s_start_ride"):
            mode = args[0].lower() if args else "arrow"
            if mode == "map":
                screen = proto.Screen.NAVIGATION_MAP
            elif mode == "arrow":
                screen = proto.Screen.NAVIGATION
            else:
                self.log_error("Unknown mode. Use 'arrow' or 'map'.")
                return
            self._sequence_worker = self._run_start_ride_sequence(screen)

        elif cmd == "s_end_ride":
            self._sequence_worker = self._run_end_ride_sequence()


def run() -> None:
    app = BeelineApp()
    app.run()


if __name__ == "__main__":
    run()
