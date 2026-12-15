"""Tests for TUI app behavior (mount state, one-shot start-ride flow)."""

import asyncio

from src.ble import protocol as proto
from src.ble.models import BeelineModel, FirmwareVersion
from src.tui.app import BeelineApp
from src.types import Junction


class _FakeConn:
    """Minimal connection stand-in: Moto 1 with fw 4.3, confirms V3 arrow screen."""

    address = "AA:BB:CC:DD:EE:FF"
    model = BeelineModel.MOTO
    firmware_version = FirmwareVersion(4, 3, 773)
    charge_status = None
    is_connected = True

    def __init__(self):
        self.sent: list[bytes] = []

    async def send(self, data: bytes) -> None:
        self.sent.append(data)

    def on_rx(self, callback) -> None:
        pass

    async def wait_for_rx(self, predicate, timeout: float = 30.0):
        frame = bytes([0x04, 0x03, 0x04, 0x05])  # SCREEN_CHANGE: ARROW loop+screen
        if predicate(frame):
            return frame
        await asyncio.sleep(timeout)
        raise TimeoutError


class _NoAutoConnectApp(BeelineApp):
    """Suppresses BLE auto-reconnect so tests never touch real radios."""

    def auto_reconnect(self) -> None:
        # Sync on purpose: the real handler's @work decorator makes the call
        # site in on_mount fire-and-forget; a plain async override would drop
        # it and leave the coroutine unawaited (RuntimeWarning).
        return


class TestTuiMount:
    def test_nav_state_initialized_on_mount(self):
        # Regression: duplicate on_mount definitions once left _nav_session
        # undefined, so every navigation command crashed with AttributeError.
        async def run() -> None:
            app = _NoAutoConnectApp()
            async with app.run_test() as pilot:
                await pilot.pause()
                assert app._nav_session is None
                assert app._nav_destination is None

        asyncio.run(run())


class TestStartRideArrowFlow:
    def test_start_ride_arrow_sends_live_verified_sequence(self):
        # Success criterion: one command renders arrow navigation on a V3
        # device (screen frame, moving state, and junction frames from the
        # navigation session), without crashing.
        async def run() -> None:
            app = _NoAutoConnectApp()
            async with app.run_test() as pilot:
                app.conn = _FakeConn()
                await app._dispatch("nav_position 52.5 13.4 8 90")
                await app._dispatch("nav_destination 52.51 13.41")
                await app._dispatch("start_ride arrow")
                await pilot.pause(3.0)
                sent = app.conn.sent
                assert bytes([0x0D, 0x04, 0x05]) in sent  # V3 ARROW screen
                assert bytes([0x24, 0x00]) in sent  # SET_MOVING_STATE MOVING
                ride_status = next(
                    f for f in sent if f[0] == proto.Command.SET_RIDE_STATUS
                )
                assert int.from_bytes(ride_status[1:5], "big") > 1_000_000_000
                assert any(
                    f[0] == proto.Command.SET_JUNCTION_INDICATOR for f in sent
                )
                assert app._nav_session is not None and app._nav_session.active
                await app._stop_nav_session()

        asyncio.run(run())


class TestHelpMatchesCompletions:
    """The in-app guide must not drift from the registry completions."""

    def test_every_command_appears_in_help_with_registered_usage(self):
        import re

        from src.commands import COMMAND_MAP
        from src.tui.app import HELP_TEXT

        help_args: dict[str, list[str]] = {}
        for line in HELP_TEXT.splitlines():
            m = re.match(r"^  ([a-z_][a-z0-9_]*)(.*)$", line)
            if m:
                help_args.setdefault(m.group(1), []).append(m.group(2).strip())

        missing = [
            name
            for name, cmd in COMMAND_MAP.items()
            if cmd.name == name and name not in help_args  # aliases covered by primary
        ]
        assert not missing, f"commands missing from help text: {missing}"

        for name, args_variants in help_args.items():
            cmd = COMMAND_MAP.get(name)
            if not cmd:
                continue
            registered = cmd.usage.split(name, 1)[-1].strip()
            assert any(
                args.startswith(registered) for args in args_variants
            ), f"help for '{name}': {args_variants!r} vs usage {cmd.usage!r}"


class TestJunctionGuidance:
    """`junction` never auto-starts a ride: idle -> guidance, in-ride ->
    the arrow streams even when the host has no real position source."""

    def test_idle_junction_prints_guidance_and_sends_nothing(self):
        async def run() -> None:
            app = _NoAutoConnectApp()
            async with app.run_test() as pilot:
                app.conn = _FakeConn()
                messages: list[str] = []
                app.log_info = messages.append
                await app._dispatch("junction left")
                await pilot.pause(0.5)
                assert app.conn.sent == []  # device could not render it anyway
                assert app._nav_session is None
                assert not app._ride_active
                assert any("start_ride arrow" in m for m in messages)

        asyncio.run(run())

    def test_ride_without_session_does_not_bootstrap_one(self):
        # `junction` must never start a session (no frame stream bootstrapped
        # behind the user's back) — guidance only, even mid-ride.
        async def run() -> None:
            app = _NoAutoConnectApp()
            async with app.run_test() as pilot:
                app.conn = _FakeConn()
                await app._dispatch("start_ride arrow")  # no position/destination
                await pilot.pause(2.0)
                assert app._nav_session is None
                app.conn.sent.clear()
                await app._dispatch("junction left")
                await pilot.pause(0.5)
                assert app.conn.sent == []
                assert app._nav_session is None

        asyncio.run(run())

    def test_ride_then_junction_steers_session(self):
        # A ride with a known position/destination streams a session;
        # `junction` then steers that live session instead of re-arming screens.
        async def run() -> None:
            app = _NoAutoConnectApp()
            async with app.run_test() as pilot:
                app.conn = _FakeConn()
                await app._dispatch("nav_position 52.5 13.4 8 90")
                await app._dispatch("nav_destination 52.51 13.41")
                await app._dispatch("start_ride arrow")
                await pilot.pause(3.0)
                assert app._nav_session is not None and app._nav_session.active
                app.conn.sent.clear()
                await app._dispatch("junction right 2 A100")
                await pilot.pause(0.5)
                turn_right = proto.set_junction_indicator(
                    Junction.TURN_RIGHT, 2, "A100"
                )
                assert turn_right in app.conn.sent
                # Screen was NOT re-armed — the live session steered.
                assert bytes([0x0D, 0x04, 0x05]) not in app.conn.sent
                await app._stop_nav_session()

        asyncio.run(run())

    def test_moto1_note_only_for_extended_family(self):
        # _FakeConn is a Moto 1: extended-family indicators get the "no glyph"
        # warning (L26), legacy-family ones (roundabout/keep) do not.
        async def run() -> None:
            app = _NoAutoConnectApp()
            async with app.run_test() as pilot:
                app.conn = _FakeConn()
                await app._dispatch("nav_position 52.5 13.4 8 90")
                await app._dispatch("nav_destination 52.51 13.41")
                await app._dispatch("start_ride arrow")
                await pilot.pause(3.0)
                assert app._nav_session is not None and app._nav_session.active
                messages: list[str] = []
                app.log_info = messages.append
                await app._dispatch("junction left")  # TURN_LEFT: extended
                await pilot.pause(0.5)
                assert any("legacy junction family" in m for m in messages)
                messages.clear()
                await app._dispatch("junction roundabout clockwise")  # legacy
                await pilot.pause(0.5)
                assert all("legacy junction family" not in m for m in messages)
                await app._stop_nav_session()

        asyncio.run(run())
