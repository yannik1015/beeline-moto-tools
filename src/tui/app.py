"""Interactive TUI for communicating with a Beeline Moto II."""

import asyncio
import shlex
import time
import threading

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
from ..ble.models import (
    renders_junction_indicator,
    supports_12bit_route_progress,
    supports_v3_screens,
)
from ..commands import COMMAND_MAP, CommandContext
from ..devices import DeviceManager
from ..types import (
    ChargeStatus,
    Junction,
    LoopScreen,
    MovingState,
    PhoneAppStatus,
    RxNotification,
    Screen,
    ScreenLoop,
    UserEvent,
    battery_indicator,
)
from ..system.host_battery import get_host_battery_level
from ..system.geomagnetics import (
    GeomagneticsSample,
    ManualGeomagneticsProvider,
    FallbackGeomagneticsProvider,
    MacOSWMMGeomagneticsProvider,
    HelperWMMGeomagneticsProvider,
    build_default_geomagnetics_provider,
    compute_wmm_sample,
)
from ..navigation import (
    FallbackPositionSource,
    LocationProviderPositionSource,
    ManualPositionSource,
    NavigationSession,
    Position,
    PositionSource,
)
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
  model [status|auto|<name>] Show/set device model

Navigation:
  bearing <degrees>          Set compass bearing (0-360)
  gps_bearing <degrees>      Set GPS-derived bearing
  anticipation <degrees>     Set look-ahead bearing
  distance <meters>          Set distance
  speed <value>              Set speed
  speed_limit <value>        Set speed limit
  nav_destination <lat> <lon>  Set navigation destination
  nav_position <lat> <lon> [speed_mps] [heading_deg]  Set current nav position
  screen <name|id> [loop]    Set screen (auto-V3 on fw >= 4.3)
  screen_v3 <loop> <screen>  Set screen (V3 loop+screen)
  nav_overlay <type> [dur]   Set navigation overlay
  junction <type> [exit] [road]  Steer the running nav session's junction frame (classic models render only roundabout/fork/keep-lane glyphs)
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
  start_ride [arrow|map] [align]  Start ride (default: arrow)
  end_ride                   End ride
  app_status <fg|bg>         Set phone app status
  moving_state <state>       Set moving state
  end_ride_button <on|off>   Show/hide end ride button
  ride_stats <dist> [elev] [spd] [time]  Set ride statistics
  s_start_ride [arrow|map] [align]  Start ride sequence (default: arrow)
  s_end_ride                 End ride with device confirmation

Misc:
  backlight <on|off>         Toggle backlight
  beep [count] [on] [off]    Play beeps
  led <fx> <r> <g> <b>       Set LED effect + color
  phone_battery <0-100>      Set phone battery level
  geomagnetics <decl> <incl> <field>  Set geomagnetics sample
  geomagnetics_provider <auto|manual|macos|helper>  Select geomagnetics provider
  geomagnetics_status        Show geomagnetics status
  geomagnetics_location <lat> <lon> [alt_m]  Compute geomagnetics from lat/lon
  broadcasts <on|off>        Toggle background broadcasts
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


class _NoopPositionSource:
    def get_position(self) -> Position | None:
        return None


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
    #status-screen {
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
        self._app_status_timer = None
        self._phone_battery_timer = None
        self._geomagnetics_timer = None
        self._last_battery_state: tuple[int, ChargeStatus] | None = None
        self._last_screen_state: tuple[int, int] | None = None
        self._tracker_snapshot_seen = False
        self._last_nav_loop: ScreenLoop | None = None
        self._background_broadcasts_enabled = True
        self._phone_battery_level: int | None = None
        self._phone_battery_source: str | None = None
        self._manual_geomagnetics_provider = ManualGeomagneticsProvider()
        self._geomagnetics_provider = build_default_geomagnetics_provider(
            self._manual_geomagnetics_provider,
            log=self.log_system,
        )
        self._last_geomagnetics_sent: float | None = None
        self._last_geomagnetics_sample_time: float | None = None
        self._last_geomagnetics_sample: GeomagneticsSample | None = None
        self._last_app_status_sent: PhoneAppStatus | None = None
        self._app_status_override: PhoneAppStatus | None = None
        self._ride_active = False
        self._logged_missing_phone_battery = False
        self._logged_missing_geomagnetics = False
        self._manual_nav_position_source = ManualPositionSource()
        self._refresh_nav_position_source()
        self._app_thread_id: int | None = None

    def on_mount(self) -> None:
        self._app_thread_id = threading.get_ident()
        self._nav_destination: Position | None = None
        self._nav_session: NavigationSession | None = None
        self.query_one(CommandInput).focus()
        self.auto_reconnect()
        try:
            self.log_system(f"Geomagnetics provider: {self._geomagnetics_provider.name}")
        except Exception:
            pass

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
            yield Static("", id="status-screen")
            yield Static(Text(DEFAULT_KEYHINTS), id="status-hints")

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
    def _battery(self) -> tuple[int, ChargeStatus] | None:
        """Read battery state from the connection, if available."""
        if self.conn and self.conn.is_connected and self.conn.charge_status:
            return self.conn.charge_status
        return None

    def _refresh_device_list(self) -> None:
        try:
            panel = self.query_one("#devices-panel", DevicesPanel)
            connected_addr = self.conn.address if self.conn and self.conn.is_connected else None
            panel.battery = self._battery
            panel.refresh_devices(self.device_manager.devices, connected_addr)
        except Exception:
            pass

    def _handle_device_rx(self, data: bytes) -> None:
        if not data:
            return
        if data[0] == RxNotification.POWER_STATUS:
            self._handle_battery_rx(data)
        elif (
            data[0] == RxNotification.USER_TRIGGERED_EVENT
            and len(data) >= 4
            and data[1] == UserEvent.SCREEN_CHANGE
        ):
            self._handle_screen_change_rx(data)

    def _handle_battery_rx(self, data: bytes) -> None:
        result = proto.parse_charge_status(data)
        if not result:
            return
        if self.conn:
            self.conn.charge_status = result
        if result == self._last_battery_state:
            return
        self._last_battery_state = result
        self._refresh_battery_ui()

    def _handle_screen_change_rx(self, data: bytes) -> None:
        """Track the device's current V3 loop/screen (SCREEN_CHANGE ... loop+screen)."""
        state = (data[2], data[3])
        if state == self._last_screen_state:
            return
        self._last_screen_state = state
        try:
            if self._app_thread_id == threading.get_ident():
                self._update_status_screen()
            else:
                self.call_from_thread(self._update_status_screen)
        except Exception:
            self._update_status_screen()

    def _refresh_battery_ui(self) -> None:
        try:
            if self._app_thread_id == threading.get_ident():
                self._refresh_device_list()
                self._update_status_battery()
            else:
                self.call_from_thread(self._refresh_device_list)
                self.call_from_thread(self._update_status_battery)
        except Exception:
            self._refresh_device_list()
            self._update_status_battery()

    async def action_quit_app(self) -> None:
        self._stop_battery_polling()
        self._stop_background_broadcasts()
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
            self._last_screen_state = None
            self._update_status_screen()
            conn = BeelineConnection(default.address, log_callback=self._connection_log)
            # Hook RX before connect(): the device pushes its current
            # SCREEN_CHANGE (loop+screen) as the very first notification.
            conn.on_rx(self._handle_device_rx)
            await conn.connect()
            self.conn = conn
            info = await conn.fetch_device_info()
            if info:
                default.device_info = info
                self.device_manager._save()
            self._refresh_device_list()
            self._start_battery_polling()
            self._refresh_background_broadcasts()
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
                entry = self.device_manager._find(self.conn.address)
                name = entry.name if entry else self.conn.address
                widget.update(Text(f"{name}  {battery_indicator(pct, status)}"))
            else:
                widget.update("")
        except Exception:
            pass

    def _update_status_screen(self) -> None:
        """Show the device's current loop/screen from the last SCREEN_CHANGE."""
        try:
            widget = self.query_one("#status-screen", Static)
            if not self._last_screen_state:
                widget.update("")
                return
            loop, screen = self._last_screen_state
            loop_name = proto._enum_name(ScreenLoop, loop)
            screen_name = proto._enum_name(LoopScreen, screen)
            widget.update(Text(f" loop={loop_name.lower()} screen={screen_name.lower()}"))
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

    def _effective_app_status(self) -> PhoneAppStatus:
        if self._app_status_override is not None:
            return self._app_status_override
        return PhoneAppStatus.FOREGROUND_OR_RIDING if self._ride_active else PhoneAppStatus.BACKGROUND

    def _set_background_broadcasts_enabled(self, enabled: bool) -> None:
        if self._background_broadcasts_enabled == enabled:
            return
        self._background_broadcasts_enabled = enabled
        state = "enabled" if enabled else "disabled"
        self.log_info(f"Background broadcasts {state}.")
        self._refresh_background_broadcasts()

    def _refresh_background_broadcasts(self) -> None:
        if not self._background_broadcasts_enabled or not self.conn or not self.conn.is_connected:
            self._stop_background_broadcasts()
            return
        self._refresh_app_status_broadcasts()
        self._start_phone_battery_broadcasts()
        self._start_geomagnetics_broadcasts()

    def _stop_background_broadcasts(self) -> None:
        self._stop_app_status_broadcasts()
        self._stop_phone_battery_broadcasts()
        self._stop_geomagnetics_broadcasts()

    def _refresh_app_status_broadcasts(self) -> None:
        if not self._background_broadcasts_enabled or not self.conn or not self.conn.is_connected:
            self._stop_app_status_broadcasts()
            return
        status = self._effective_app_status()
        if status == PhoneAppStatus.FOREGROUND_OR_RIDING:
            if self._app_status_timer is None:
                self._app_status_timer = self.set_interval(15, self._queue_send_app_status)
            self._queue_send_app_status()
        else:
            self._stop_app_status_broadcasts()
            if self._last_app_status_sent != PhoneAppStatus.BACKGROUND:
                self._queue_send_app_status(PhoneAppStatus.BACKGROUND)

    def _stop_app_status_broadcasts(self) -> None:
        if self._app_status_timer is not None:
            self._app_status_timer.stop()
            self._app_status_timer = None

    def _queue_send_app_status(self, status: PhoneAppStatus | None = None) -> None:
        self._send_app_status(status)

    @work(thread=False)
    async def _send_app_status(self, status: PhoneAppStatus | None = None) -> None:
        if not self.conn or not self.conn.is_connected:
            return
        if status is None:
            status = self._effective_app_status()
        try:
            await self.conn.send(proto.set_phone_app_status(status))
            self._last_app_status_sent = status
        except Exception:
            pass

    def _start_phone_battery_broadcasts(self) -> None:
        if self._phone_battery_timer is None:
            self._phone_battery_timer = self.set_interval(60, self._queue_send_phone_battery)
        self._queue_send_phone_battery()

    def _stop_phone_battery_broadcasts(self) -> None:
        if self._phone_battery_timer is not None:
            self._phone_battery_timer.stop()
            self._phone_battery_timer = None

    def _queue_send_phone_battery(self) -> None:
        self._send_phone_battery()

    @work(thread=False)
    async def _send_phone_battery(self) -> None:
        if not self.conn or not self.conn.is_connected:
            return
        if self._phone_battery_source != "manual":
            host_level = get_host_battery_level()
            if host_level is not None:
                self._phone_battery_level = host_level
                self._phone_battery_source = "host"
                self._logged_missing_phone_battery = False
        if self._phone_battery_level is None:
            if not self._logged_missing_phone_battery:
                self.log_info(
                    "Phone battery unavailable (host battery not detected); "
                    "set via phone_battery to enable broadcasts."
                )
                self._logged_missing_phone_battery = True
            return
        try:
            await self.conn.send(proto.set_phone_battery_level(self._phone_battery_level))
        except Exception:
            pass

    def _start_geomagnetics_broadcasts(self) -> None:
        if self._geomagnetics_timer is None:
            self._geomagnetics_timer = self.set_interval(60, self._queue_send_geomagnetics)
        self._queue_send_geomagnetics()

    def _stop_geomagnetics_broadcasts(self) -> None:
        if self._geomagnetics_timer is not None:
            self._geomagnetics_timer.stop()
            self._geomagnetics_timer = None

    def _queue_send_geomagnetics(self) -> None:
        self._send_geomagnetics()

    @work(thread=False)
    async def _send_geomagnetics(self) -> None:
        if not self.conn or not self.conn.is_connected:
            return
        sample = self._geomagnetics_provider.get_sample()
        if sample is None:
            if not self._logged_missing_geomagnetics:
                self.log_info("Geomagnetics sample missing; set via geomagnetics to enable broadcasts.")
                self._logged_missing_geomagnetics = True
            return
        now = time.monotonic()
        self._last_geomagnetics_sample_time = now
        self._last_geomagnetics_sample = sample
        if self._last_geomagnetics_sent is not None:
            if (now - self._last_geomagnetics_sent) < 300:
                return
        try:
            await self.conn.send(
                proto.set_geo_magnetics(
                    sample.declination,
                    sample.inclination,
                    sample.field_strength,
                )
            )
            self._last_geomagnetics_sent = now
        except Exception:
            pass

    def _set_phone_battery_level(self, level: int) -> None:
        level = max(0, min(100, level))
        self._phone_battery_level = level
        self._phone_battery_source = "manual"
        self._logged_missing_phone_battery = False

    def _set_ride_active(self, active: bool) -> None:
        if self._ride_active == active:
            return
        self._ride_active = active
        if active:
            self._app_status_override = None
        self._refresh_app_status_broadcasts()

    def _build_nav_position_source(self, provider: object) -> PositionSource:
        get_location = getattr(provider, "get_location", None)
        if callable(get_location):
            get_speed_heading = getattr(provider, "get_speed_heading", None)
            if not callable(get_speed_heading):
                get_speed_heading = None
            return LocationProviderPositionSource(get_location, get_speed_heading)
        return _NoopPositionSource()

    def _refresh_nav_position_source(self) -> None:
        nav_primary = self._build_nav_position_source(self._geomagnetics_provider)
        self._nav_position_source = FallbackPositionSource(
            manual=self._manual_nav_position_source,
            primary=nav_primary,
        )

    async def _start_nav_session_if_ready(
        self, initial_junction: Junction | None = None
    ) -> None:
        if self._nav_session and self._nav_session.active:
            return
        if not self.conn or not self.conn.is_connected:
            return
        if self._nav_destination is None:
            self.log_info("Nav destination not set; navigation snapshots disabled.")
            return
        v3_screens = bool(
            self.conn.model
            and supports_v3_screens(self.conn.model, self.conn.firmware_version)
        )
        self._nav_session = NavigationSession(
            destination=self._nav_destination,
            position_source=self._nav_position_source,
            send=self.conn.send,
            v3_screens=v3_screens,
            junction=initial_junction or Junction.TURN_LEFT,
            # fw >= 4.2 needs the 5-byte progress frame or the progress ring
            # stays a spinner (APK gate zj6.q) — see docs/assumptions.md L23.
            route_progress_wide=supports_12bit_route_progress(
                self.conn.firmware_version
            ),
        )
        await self._nav_session.start()
        if v3_screens:
            self.log_info("Navigation snapshot session started (V3 arrow-navigation frames).")
        else:
            self.log_info("Navigation snapshot session started.")

    async def _stop_nav_session(self) -> None:
        if self._nav_session and self._nav_session.active:
            await self._nav_session.stop()
            self.log_info("Navigation snapshot session stopped.")
        self._nav_session = None

    def _junction_glyph_note(self, junction: Junction) -> str:
        """Warn when the connected model's generation cannot render this
        junction's family: classic devices (Moto 1 family, Velo) show only
        the legacy roundabout/fork/keep-lane glyphs, never the extended
        TURN_*/MERGE_*/... family — on those models turns ride on the
        bearing arrow (docs/assumptions.md L24/L26)."""
        if (
            self.conn is not None
            and self.conn.model is not None
            and not renders_junction_indicator(self.conn.model, junction.value)
        ):
            return (
                f" Note: {self.conn.model.name} firmware only renders the "
                "legacy junction family (roundabout/fork/keep-left-right) — "
                "no glyph will appear for this indicator; the session's "
                "bearing arrow conveys the turn instead "
                "(docs/assumptions.md L26)."
            )
        return ""

    async def _steer_live_junction(
        self, junction: Junction, exit_number: int = 0, road_ref: str = ""
    ) -> None:
        """`junction <type>` while a navigation session streams: change the
        arrow it draws, immediately and on all subsequent ticks."""
        await self._nav_session.set_junction(junction, exit_number, road_ref)
        self.log_info(
            f"Junction {junction.name.lower()} is streaming on the "
            "arrow-navigation screen." + self._junction_glyph_note(junction)
        )
    async def _show_junction_on_display(
        self, junction: Junction, exit_number: int = 0, road_ref: str = ""
    ) -> None:
        """`junction <type>` when no navigation session is streaming.

        Starts nothing and sends nothing: a lone SET_JUNCTION_INDICATOR is
        ignored by an idle device (docs/assumptions.md L22), and on the
        Moto 1 the command has no visible effect at all (L24) — its arrow
        follows the session bearing (L25). `junction` must not bootstrap a
        session behind the user's back. Only guide.
        """
        if self._ride_active:
            self.log_info(
                "No navigation session is streaming — `junction` does not "
                "start one. Provide `nav_position` + `nav_destination` and "
                "run `start_ride arrow` again; then `junction <type>` "
                "streams the junction into the session."
                + self._junction_glyph_note(junction)
            )
        else:
            self.log_info(
                "No navigation running — junction frames only matter while "
                "a nav session streams to the arrow-navigation screen. Set "
                "`nav_position` + `nav_destination`, then `start_ride arrow`."
                + self._junction_glyph_note(junction)
            )

    def _set_geomagnetics_provider(self, mode: str) -> None:
        mode_l = mode.lower()
        if mode_l in ("auto", "default"):
            self._geomagnetics_provider = build_default_geomagnetics_provider(
                self._manual_geomagnetics_provider,
                log=self.log_system,
            )
            self._refresh_nav_position_source()
            self.log_info(f"Geomagnetics provider set to {self._geomagnetics_provider.name}.")
            return
        if mode_l in ("manual", "man"):
            self._geomagnetics_provider = self._manual_geomagnetics_provider
            self._refresh_nav_position_source()
            self.log_info("Geomagnetics provider set to manual.")
            return
        if mode_l in ("helper", "app"):
            try:
                primary = HelperWMMGeomagneticsProvider(log=self.log_system)
            except Exception as exc:
                self.log_error(f"Helper geomagnetics provider unavailable: {exc}")
                return
            self._geomagnetics_provider = FallbackGeomagneticsProvider(
                primary,
                self._manual_geomagnetics_provider,
            )
            self._refresh_nav_position_source()
            self.log_info(f"Geomagnetics provider set to {self._geomagnetics_provider.name}.")
            return
        if mode_l in ("macos", "mac"):
            try:
                primary = MacOSWMMGeomagneticsProvider(log=self.log_system)
            except Exception as exc:
                self.log_error(f"macOS geomagnetics provider unavailable: {exc}")
                return
            self._geomagnetics_provider = FallbackGeomagneticsProvider(
                primary,
                self._manual_geomagnetics_provider,
            )
            self._refresh_nav_position_source()
            self.log_info(f"Geomagnetics provider set to {self._geomagnetics_provider.name}.")
            return
        self.log_info("Usage: geomagnetics_provider <auto|manual|macos|helper>")

    def _format_age(self, timestamp: float | None) -> str:
        if timestamp is None:
            return "n/a"
        age = max(0.0, time.monotonic() - timestamp)
        if age < 60:
            return f"{age:.1f}s"
        if age < 3600:
            return f"{age / 60:.1f}m"
        return f"{age / 3600:.1f}h"

    def _cancel_sequence(self) -> None:
        """Cancel the currently running sequence, if any."""
        if self._sequence_worker and self._sequence_worker.is_running:
            self._sequence_worker.cancel()
        else:
            self.log_info("No sequence running.")

    def _note_tracker_snapshot_seen(self, source: str) -> None:
        if not self._tracker_snapshot_seen:
            self._tracker_snapshot_seen = True
            self.log_info(f"Tracker snapshot observed via {source}.")

    def _reset_tracker_snapshot(self) -> None:
        self._tracker_snapshot_seen = False

    def _set_last_nav_loop(self, loop: ScreenLoop | None) -> None:
        self._last_nav_loop = loop

    def _screen_change_matches(self, data: bytes, screen: Screen | None) -> bool:
        if len(data) < 2:
            return False
        if data[0] != RxNotification.USER_TRIGGERED_EVENT or data[1] != UserEvent.SCREEN_CHANGE:
            return False
        if screen is None:
            return True
        loop_map = {
            Screen.NAVIGATION: LoopScreen.ARROW_NAVIGATION,
            Screen.NAVIGATION_MAP: LoopScreen.MAP_NAVIGATION,
            Screen.NAVIGATION_ALIGNMENT: LoopScreen.ORIENTATION_ALIGNMENT,
            Screen.END_RIDE_CONFIRMATION: LoopScreen.CONFIRM_END_RIDE,
            Screen.RIDE_SUMMARY: LoopScreen.RIDE_SUMMARY,
        }
        if len(data) >= 4:
            expected = loop_map.get(screen)
            if expected is None:
                return True
            return data[3] == expected
        if len(data) >= 3:
            return data[2] == screen
        return True

    def _is_arrow_nav_short_up(self, data: bytes) -> bool:
        if len(data) < 2:
            return False
        if data[0] != RxNotification.USER_TRIGGERED_EVENT:
            return False
        if data[1] != UserEvent.BUTTON_PRESS_SHORT:
            return False
        if len(data) >= 5:
            return data[2] == ScreenLoop.ARROW_NAVIGATION and data[3] == LoopScreen.ARROW_NAVIGATION
        if len(data) >= 4:
            return data[2] == Screen.NAVIGATION and data[3] == Screen.NAVIGATION
        return False

    async def _wait_for_screen_change(self, screen: Screen | None, timeout: float = 2.0) -> None:
        """Best-effort display-ready gate based on SCREEN_CHANGE notifications."""
        if not self.conn:
            return
        try:
            await self.conn.wait_for_rx(
                lambda d: self._screen_change_matches(d, screen),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            if screen is None:
                self.log_info("No screen-change event observed (continuing).")
            else:
                self.log_info(f"No screen-change event for {screen.name} (continuing).")

    def _get_firmware_major_minor(self) -> tuple[int, int] | None:
        """Return (major, minor) from cached device info, if available."""
        if not self.conn:
            return None
        entry = self.device_manager._find(self.conn.address)
        if not entry or not entry.device_info or not entry.device_info.firmware_version:
            return None
        parts = entry.device_info.firmware_version.split(".")
        if len(parts) < 2:
            return None
        try:
            return int(parts[0]), int(parts[1])
        except ValueError:
            return None

    def _get_device_product_id(self) -> int | None:
        """Parse product id from cached hardware version if available."""
        if not self.conn:
            return None
        entry = self.device_manager._find(self.conn.address)
        if not entry or not entry.device_info or not entry.device_info.hardware_version:
            return None
        for part in entry.device_info.hardware_version.split():
            if part.startswith("product="):
                try:
                    return int(part.split("=", 1)[1])
                except ValueError:
                    return None
        return None

    def _get_device_capabilities(self, log_missing: bool = False) -> dict[str, bool | str] | None:
        """Return a minimal capability snapshot based on model+firmware."""
        fw = self._get_firmware_major_minor()
        product_id = self._get_device_product_id()
        if fw is None or product_id is None:
            if log_missing:
                self.log_info("Capabilities unavailable (device info missing).")
            return None
        major, minor = fw
        fw_ge_3_0 = (major, minor) >= (3, 0)
        model_caps = {
            # VELO, MOTO, MOTO_METAL, MOTO_TRIUMPH, MOTO_LOUIS
            1: {
                "model_group": "legacy",
                "supports_onboarding": False,
                "supports_moving_state": False,
                "supports_polyline_interface": False,
                "supports_end_ride_button_on_arrow_navigation_screen": True,
                "modern": False,
            },
            2: {
                "model_group": "legacy",
                "supports_onboarding": False,
                "supports_moving_state": False,
                "supports_polyline_interface": False,
                "supports_end_ride_button_on_arrow_navigation_screen": True,
                "modern": False,
            },
            3: {
                "model_group": "legacy",
                "supports_onboarding": False,
                "supports_moving_state": False,
                "supports_polyline_interface": False,
                "supports_end_ride_button_on_arrow_navigation_screen": True,
                "modern": False,
            },
            5: {
                "model_group": "legacy",
                "supports_onboarding": False,
                "supports_moving_state": False,
                "supports_polyline_interface": False,
                "supports_end_ride_button_on_arrow_navigation_screen": True,
                "modern": False,
            },
            8: {
                "model_group": "legacy",
                "supports_onboarding": False,
                "supports_moving_state": False,
                "supports_polyline_interface": False,
                "supports_end_ride_button_on_arrow_navigation_screen": True,
                "modern": False,
            },
            # VELO2, MOTO2, BOSCH
            6: {
                "model_group": "modern",
                "supports_onboarding": True,
                "supports_moving_state": True,
                "supports_polyline_interface": True,
                "supports_end_ride_button_on_arrow_navigation_screen": False,
                "modern": True,
            },
            9: {
                "model_group": "modern",
                "supports_onboarding": True,
                "supports_moving_state": True,
                "supports_polyline_interface": True,
                "supports_end_ride_button_on_arrow_navigation_screen": False,
                "modern": True,
            },
            100: {
                "model_group": "modern",
                "supports_onboarding": True,
                "supports_moving_state": True,
                "supports_polyline_interface": True,
                "supports_end_ride_button_on_arrow_navigation_screen": False,
                "modern": True,
            },
        }
        caps = model_caps.get(product_id)
        if not caps:
            return None
        model_group = caps["model_group"]
        supports_onboarding = caps["supports_onboarding"]
        supports_moving_state = caps["supports_moving_state"]
        supports_polyline_interface = caps["supports_polyline_interface"]
        supports_end_ride_button_on_arrow_navigation_screen = caps[
            "supports_end_ride_button_on_arrow_navigation_screen"
        ]
        hidden_interactions_handled_by_device = caps["modern"] and fw_ge_3_0
        supports_end_ride_notification = True if caps["modern"] else fw_ge_3_0
        return {
            "model_group": model_group,
            "hidden_interactions_handled_by_device": hidden_interactions_handled_by_device,
            "supports_end_ride_notification": supports_end_ride_notification,
            "supports_onboarding": supports_onboarding,
            "supports_moving_state": supports_moving_state,
            "supports_polyline_interface": supports_polyline_interface,
            "supports_end_ride_button_on_arrow_navigation_screen": (
                supports_end_ride_button_on_arrow_navigation_screen
            ),
        }

    async def _apply_firmware_delay_if_needed(self) -> None:
        """Apply the ride-start firmware delay gate for 4.2.x devices."""
        version = self._get_firmware_major_minor()
        if version == (4, 2):
            self.log_info("Applying 500ms firmware delay for 4.2.x.")
            await asyncio.sleep(0.5)

    async def _perform_start_ride_sequence(
        self,
        screen: Screen,
        align: bool = False,
        initial_junction: Junction | None = None,
    ) -> None:
        """Full start-ride sequence."""
        conn = self.conn
        self._sequence_name = "start_ride"
        try:
            self._set_ride_active(True)
            self._reset_tracker_snapshot()
            self._app_status_override = None
            caps = self._get_device_capabilities(log_missing=True)
            if caps:
                self.log_info(
                    "Capabilities: "
                    f"model_group={caps['model_group']} "
                    f"hidden_interactions_device={caps['hidden_interactions_handled_by_device']} "
                    f"end_ride_notification={caps['supports_end_ride_notification']} "
                    f"supports_onboarding={caps['supports_onboarding']} "
                    f"supports_moving_state={caps['supports_moving_state']} "
                    f"supports_polyline_interface={caps['supports_polyline_interface']} "
                    f"supports_end_ride_button_on_arrow_navigation_screen="
                    f"{caps['supports_end_ride_button_on_arrow_navigation_screen']}"
                )
            await conn.send(proto.set_phone_app_status(PhoneAppStatus.FOREGROUND_OR_RIDING))
            align_effective = align
            if align and caps and not caps["supports_onboarding"]:
                align_effective = False
                self.log_info("Alignment overlay not supported on this model; skipping.")
            if align_effective:
                if caps and caps["supports_polyline_interface"]:
                    await conn.send(
                        proto.set_screen_v3(ScreenLoop.ARROW_NAVIGATION, LoopScreen.ORIENTATION_ALIGNMENT)
                    )
                else:
                    await conn.send(proto.set_screen(Screen.NAVIGATION_ALIGNMENT))
                await self._wait_for_screen_change(Screen.NAVIGATION_ALIGNMENT)
            v3_screens = bool(
                conn.model and supports_v3_screens(conn.model, conn.firmware_version)
            )
            if v3_screens:
                # Live-verified Moto 1 (fw 4.3) order: tell the device a ride
                # started and the bike is moving before the arrow screen, so
                # its state machine reaches RIDING (docs/assumptions.md L11).
                await conn.send(proto.set_ride_status(int(time.time())))
                await conn.send(proto.set_moving_state(MovingState.MOVING))
                if screen == Screen.NAVIGATION_MAP and caps and caps["supports_polyline_interface"]:
                    loop = ScreenLoop.MAP_NAVIGATION
                    scr = LoopScreen.MAP_NAVIGATION
                else:
                    loop = ScreenLoop.ARROW_NAVIGATION
                    scr = LoopScreen.ARROW_NAVIGATION
                self._set_last_nav_loop(loop)
                await conn.send(proto.set_screen_v3(loop, scr))
                await self._wait_for_screen_change(None)
            else:
                await conn.send(proto.set_screen(screen))
                await self._wait_for_screen_change(screen)
                self._set_last_nav_loop(None)
            await self._apply_firmware_delay_if_needed()
            if not v3_screens:
                await conn.send(proto.set_ride_status(0))
                if caps is not None and not caps["supports_moving_state"]:
                    self.log_info("Moving state not supported on this model; skipping.")
                else:
                    await conn.send(proto.set_moving_state(MovingState.MOVING))
            await self._start_nav_session_if_ready(initial_junction=initial_junction)
            self.log_info("Ride started.")
        except asyncio.CancelledError:
            self.log_info("Sequence cancelled.")
            await self._stop_nav_session()
            self._set_ride_active(False)
        except Exception as e:
            self.log_error(f"Start ride failed: {e}")
            await self._stop_nav_session()
            self._set_ride_active(False)
        finally:
            self._sequence_name = ""
            self._sequence_worker = None

    @work(thread=False)
    async def _run_start_ride_sequence(
        self,
        screen: Screen,
        align: bool = False,
        initial_junction: Junction | None = None,
    ) -> None:
        await self._perform_start_ride_sequence(
            screen, align=align, initial_junction=initial_junction
        )

    @work(thread=False)
    async def _run_end_ride_sequence(self) -> None:
        """Full end-ride sequence with device confirmation."""
        conn = self.conn
        self._sequence_name = "end_ride"
        try:
            caps = self._get_device_capabilities(log_missing=True)
            if caps:
                self.log_info(
                    "Capabilities: "
                    f"model_group={caps['model_group']} "
                    f"hidden_interactions_device={caps['hidden_interactions_handled_by_device']} "
                    f"end_ride_notification={caps['supports_end_ride_notification']}"
                )
            if caps and not caps["supports_end_ride_notification"]:
                self.log_info("End-ride notifications unsupported; ending ride immediately.")
                await conn.send(proto.end_ride_status())
                await conn.send(proto.set_screen(Screen.RIDE_SUMMARY))
                await conn.send(proto.set_phone_app_status(PhoneAppStatus.BACKGROUND))
                await conn.send(proto.set_end_ride_button(False))
                self.log_info("Ride ended.")
                self._app_status_override = PhoneAppStatus.BACKGROUND
                self._set_ride_active(False)
                await self._stop_nav_session()
                return
            allow_arrow_short_up = bool(
                caps
                and caps["supports_end_ride_button_on_arrow_navigation_screen"]
                and self._tracker_snapshot_seen
            )
            if allow_arrow_short_up:
                self.log_info(
                    "End-ride shortcut enabled (arrow navigation short-UP with tracker snapshot)."
                )
            elif caps and caps["supports_end_ride_button_on_arrow_navigation_screen"]:
                self.log_info(
                    "End-ride shortcut disabled (no tracker snapshot observed)."
                )
            await conn.send(proto.set_end_ride_button(True))
            if caps and caps["supports_polyline_interface"]:
                await conn.send(proto.set_screen_v3(ScreenLoop.NONE, LoopScreen.CONFIRM_END_RIDE))
                await self._wait_for_screen_change(None)
            else:
                await conn.send(proto.set_screen(Screen.END_RIDE_CONFIRMATION))
                await self._wait_for_screen_change(Screen.END_RIDE_CONFIRMATION)
            self.log_info("Waiting for button press on device...")

            reason = {"value": "unknown"}

            def _confirm_predicate(d: bytes) -> bool:
                if len(d) >= 2 and d[0] == RxNotification.USER_TRIGGERED_EVENT and d[1] == UserEvent.END_RIDE:
                    reason["value"] = "end_ride_event"
                    return True
                if allow_arrow_short_up and self._is_arrow_nav_short_up(d):
                    reason["value"] = "arrow_short_up"
                    return True
                if self._screen_change_matches(d, Screen.END_RIDE_CONFIRMATION):
                    return False
                if len(d) >= 2 and d[0] == RxNotification.USER_TRIGGERED_EVENT and d[1] == UserEvent.SCREEN_CHANGE:
                    reason["value"] = "cancelled"
                    return True
                return False

            await conn.wait_for_rx(_confirm_predicate, timeout=30.0)
            if reason["value"] == "cancelled":
                self.log_info("End-ride cancelled by user.")
                await conn.send(proto.set_end_ride_button(False))
                return
            self.log_info(f"End-ride confirmed via {reason['value']}.")

            self.log_info("Device confirmed — ending ride.")
            await conn.send(proto.end_ride_status())
            await conn.send(proto.set_screen(Screen.RIDE_SUMMARY))
            await conn.send(proto.set_phone_app_status(PhoneAppStatus.BACKGROUND))
            await conn.send(proto.set_end_ride_button(False))
            self.log_info("Ride ended.")
            self._reset_tracker_snapshot()
            self._app_status_override = PhoneAppStatus.BACKGROUND
            self._set_ride_active(False)
            await self._stop_nav_session()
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
                self._stop_background_broadcasts()
                await self.conn.disconnect()
                self.conn = None
            else:
                self.log_error("Already connected to another device. Disconnect first.")
                return
        else:
            self._last_screen_state = None
            self._update_status_screen()
            conn = BeelineConnection(event.address, log_callback=self._connection_log)
            # Hook RX before connect(): the device pushes its current
            # SCREEN_CHANGE (loop+screen) as the very first notification.
            conn.on_rx(self._handle_device_rx)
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
            self._refresh_background_broadcasts()
        self._refresh_device_list()

    async def on_devices_panel_forget_requested(self, event: DevicesPanel.ForgetRequested) -> None:
        if self.conn and self.conn.is_connected and self.conn.address == event.address:
            self._stop_battery_polling()
            self._stop_background_broadcasts()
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
                    nav_junction_override=(
                        self._steer_live_junction
                        if self._nav_session and self._nav_session.active
                        else self._show_junction_on_display
                    ),
                )
                await cmd_obj.handler(ctx, args)
                if cmd_obj.name == "ride_stats":
                    self._note_tracker_snapshot_seen("ride_stats command")
                elif cmd_obj.name == "phone_battery":
                    self._set_phone_battery_level(int(args[0]))
                elif cmd_obj.name == "end_ride":
                    self._app_status_override = PhoneAppStatus.BACKGROUND
                    self._set_ride_active(False)
                    await self._stop_nav_session()
                elif cmd_obj.name == "app_status":
                    s = args[0].lower()
                    if s in ("fg", "foreground", "riding"):
                        self._app_status_override = PhoneAppStatus.FOREGROUND_OR_RIDING
                        self._refresh_app_status_broadcasts()
                    elif s in ("bg", "background"):
                        self._app_status_override = PhoneAppStatus.BACKGROUND
                        self._refresh_app_status_broadcasts()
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

        elif cmd == "broadcasts":
            arg = args[0].lower()
            if arg in ("on", "1", "true", "yes", "enable", "enabled"):
                self._set_background_broadcasts_enabled(True)
            elif arg in ("off", "0", "false", "no", "disable", "disabled"):
                self._set_background_broadcasts_enabled(False)
            else:
                self.log_info("Usage: broadcasts <on|off>")

        elif cmd == "log":
            if not self.conn:
                self.log_error("Not connected.")
                return
            if not self.conn._rx_log:
                self.log_info("No RX messages logged.")
            else:
                for i, msg in enumerate(self.conn._rx_log):
                    self.log_info(f"  [{i}] {proto.decode_rx(msg)}")

        elif cmd == "geomagnetics_provider":
            self._set_geomagnetics_provider(args[0])

        elif cmd == "geomagnetics_status":
            provider = self._geomagnetics_provider
            self.log_info(f"Geomagnetics provider: {provider.name}")
            if isinstance(provider, MacOSWMMGeomagneticsProvider):
                status = provider.authorization_status_label() or "unknown"
                self.log_info(f"CoreLocation authorization: {status}")
            elif isinstance(provider, FallbackGeomagneticsProvider):
                primary = getattr(provider, "_primary", None)
                if isinstance(primary, MacOSWMMGeomagneticsProvider):
                    status = primary.authorization_status_label() or "unknown"
                    self.log_info(f"CoreLocation authorization: {status}")
                elif isinstance(primary, HelperWMMGeomagneticsProvider):
                    loc_ts = getattr(primary, "last_location_time", None)
                    self.log_info(f"Helper last fix: age={self._format_age(loc_ts)}")
            elif isinstance(provider, HelperWMMGeomagneticsProvider):
                loc_ts = getattr(provider, "last_location_time", None)
                self.log_info(f"Helper last fix: age={self._format_age(loc_ts)}")
            sample_age = self._format_age(self._last_geomagnetics_sample_time)
            sent_age = self._format_age(self._last_geomagnetics_sent)
            if self._last_geomagnetics_sample:
                s = self._last_geomagnetics_sample
                self.log_info(
                    "Last sample: "
                    f"decl={s.declination:.3f} "
                    f"incl={s.inclination:.3f} "
                    f"field={s.field_strength:.1f} "
                    f"age={sample_age}"
                )
            else:
                self.log_info(f"Last sample: n/a (age={sample_age})")
            self.log_info(f"Last sent: age={sent_age}")

        elif cmd == "geomagnetics_location":
            try:
                lat = float(args[0])
                lon = float(args[1])
                alt_m = float(args[2]) if len(args) > 2 else 0.0
            except ValueError:
                self.log_info("Usage: geomagnetics_location <lat> <lon> [alt_m]")
                return
            self._manual_nav_position_source.set_position(Position(latitude=lat, longitude=lon))
            sample = compute_wmm_sample(lat, lon, alt_m)
            if sample is None:
                self.log_error("WMM model unavailable (install pywmm).")
                return
            if isinstance(self._geomagnetics_provider, FallbackGeomagneticsProvider):
                self._geomagnetics_provider.set_manual_sample(sample)
            elif isinstance(self._geomagnetics_provider, ManualGeomagneticsProvider):
                self._geomagnetics_provider.set_sample(sample)
            self._last_geomagnetics_sample_time = time.monotonic()
            self._last_geomagnetics_sample = sample
            self._logged_missing_geomagnetics = False
            if self.conn and self.conn.is_connected:
                await self.conn.send(
                    proto.set_geo_magnetics(
                        sample.declination,
                        sample.inclination,
                        sample.field_strength,
                    )
                )
                self._last_geomagnetics_sent = time.monotonic()
                self.log_info("Geomagnetics sample sent.")
            else:
                self.log_info("Geomagnetics sample set (will send when connected).")
            if self._ride_active:
                await self._start_nav_session_if_ready()

        elif cmd == "geomagnetics":
            if not self.conn or not self.conn.is_connected:
                self.log_error("Not connected.")
                return
            try:
                decl = float(args[0])
                incl = float(args[1])
                field = float(args[2])
            except ValueError:
                self.log_info("Usage: geomagnetics <decl> <incl> <field>")
                return
            sample = GeomagneticsSample(
                declination=decl,
                inclination=incl,
                field_strength=field,
            )
            if isinstance(self._geomagnetics_provider, FallbackGeomagneticsProvider):
                self._geomagnetics_provider.set_manual_sample(sample)
            elif isinstance(self._geomagnetics_provider, ManualGeomagneticsProvider):
                self._geomagnetics_provider.set_sample(sample)
            self._logged_missing_geomagnetics = False
            await self.conn.send(proto.set_geo_magnetics(decl, incl, field))
            self._last_geomagnetics_sent = time.monotonic()

        elif cmd in ("start_ride", "s_start_ride"):
            mode = "arrow"
            align = False
            for arg in args:
                arg_l = arg.lower()
                if arg_l in ("arrow", "map"):
                    mode = arg_l
                elif arg_l in ("align", "alignment"):
                    align = True
            caps = self._get_device_capabilities() if self.conn else None
            if mode == "map" and caps and not caps["supports_polyline_interface"]:
                self.log_info("Map navigation not supported on this model; using arrow mode.")
                mode = "arrow"
            if mode == "map":
                screen = Screen.NAVIGATION_MAP
            elif mode == "arrow":
                screen = Screen.NAVIGATION
            else:
                self.log_error("Unknown mode. Use 'arrow' or 'map'.")
                return
            self._sequence_worker = self._run_start_ride_sequence(screen, align=align)

        elif cmd == "s_end_ride":
            self._sequence_worker = self._run_end_ride_sequence()

        elif cmd == "nav_destination":
            try:
                lat = float(args[0])
                lon = float(args[1])
            except ValueError:
                self.log_info("Usage: nav_destination <lat> <lon>")
                return
            self._nav_destination = Position(latitude=lat, longitude=lon)
            self.log_info(f"Nav destination set: lat={lat:.6f} lon={lon:.6f}")
            if self._ride_active:
                await self._stop_nav_session()
                await self._start_nav_session_if_ready()

        elif cmd == "nav_position":
            try:
                lat = float(args[0])
                lon = float(args[1])
                speed = float(args[2]) if len(args) > 2 else None
                heading = float(args[3]) if len(args) > 3 else None
            except ValueError:
                self.log_info("Usage: nav_position <lat> <lon> [speed_mps] [heading_deg]")
                return
            pos = Position(latitude=lat, longitude=lon, speed=speed, heading=heading)
            self._manual_nav_position_source.set_position(pos)
            self.log_info(f"Nav position set: lat={lat:.6f} lon={lon:.6f}")
            if self._ride_active:
                await self._start_nav_session_if_ready()


def run() -> None:
    app = BeelineApp()
    app.run()


if __name__ == "__main__":
    run()
