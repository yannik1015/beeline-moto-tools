"""Tests for device model capabilities (Moto 1 / classic generation)."""

import pytest

from src.ble.models import (
    ALL_MODELS,
    BeelineModel,
    FirmwareVersion,
    command_availability,
    hidden_interactions_handled_by_device,
    renders_junction_indicator,
    supports_elevation_graph,
    supports_v3_screens,
    supports_waypoint_screen,
)
from src.ble.protocol import Command
from src.types import Junction


class TestFirmwareVersion:
    def test_parse(self):
        assert FirmwareVersion.parse("4.3.773") == FirmwareVersion(4, 3, 773)

    def test_parse_embedded(self):
        assert FirmwareVersion.parse("v1.2 product 3.0.1") == FirmwareVersion(3, 0, 1)

    def test_parse_invalid(self):
        assert FirmwareVersion.parse("nope") is None

    def test_gate_ignores_build(self):
        # app's fa.b.g compares major/minor only: 4.3.773 >= 4.3.0
        fw = FirmwareVersion(4, 3, 773)
        assert fw.at_least(FirmwareVersion(4, 3, 0))

    def test_gate_none_never_supported(self):
        assert not FirmwareVersion(9, 9, 9).at_least(None)


class TestModelMatrix:
    def test_all_eight_models(self):
        assert set(ALL_MODELS) == set(BeelineModel)

    @pytest.mark.parametrize("model", [
        BeelineModel.MOTO, BeelineModel.MOTO_METAL,
        BeelineModel.MOTO_TRIUMPH, BeelineModel.MOTO_LOUIS,
    ])
    def test_classic_moto_caps(self, model):
        caps = ALL_MODELS[model]
        assert not caps.supports_polyline_interface
        assert not caps.supports_moving_state
        assert not caps.has_led
        assert not caps.has_odometer
        assert caps.elevation_graph_firmware_gate is None

    def test_moto2_caps(self):
        caps = ALL_MODELS[BeelineModel.MOTO2]
        assert caps.supports_polyline_interface
        assert caps.has_led
        assert caps.supports_moving_state
        assert caps.is_road_rating_always_enabled
        assert caps.elevation_graph_firmware_gate is None

    def test_classic_pips_and_alerts(self):
        # w11 static init: classic Motos support pips in compass mode, not alerts
        for model in (BeelineModel.MOTO, BeelineModel.MOTO_METAL,
                      BeelineModel.MOTO_TRIUMPH, BeelineModel.MOTO_LOUIS):
            caps = ALL_MODELS[model]
            assert caps.supports_pips_in_compass_mode
            assert not caps.supports_alerts

    def test_velo_no_polyline(self):
        # original Velo predates the polyline interface
        assert not ALL_MODELS[BeelineModel.VELO].supports_polyline_interface

    def test_dfu_prefixes(self):
        assert ALL_MODELS[BeelineModel.MOTO].legacy_dfu_prefix == "MotoUp"
        assert ALL_MODELS[BeelineModel.VELO].legacy_dfu_prefix == "BeeUp"
        assert ALL_MODELS[BeelineModel.VELO2].legacy_dfu_prefix == "LiteUp"


class TestFirmwareGates:
    def test_waypoint_screen_moto_requires_42(self):
        assert not supports_waypoint_screen(BeelineModel.MOTO, FirmwareVersion(4, 1, 999))
        assert supports_waypoint_screen(BeelineModel.MOTO, FirmwareVersion(4, 2, 0))

    def test_waypoint_screen_moto2_requires_41(self):
        # APK 4.2.9196 and the apk-analysis doc agree: MOTO2 waypoint screen gate is 4.1.0
        assert supports_waypoint_screen(BeelineModel.MOTO2, FirmwareVersion(4, 1, 0))

    def test_screens_v3_moto_requires_43(self):
        # Live: Moto 1 fw 4.3.773 ignores legacy V2 SET_SCREEN ids and echoes
        # V3 pairs (SCREEN_CHANGE 04 03 01 02 = IDLE/BATTERY).
        assert supports_v3_screens(BeelineModel.MOTO, FirmwareVersion(4, 3, 773))
        assert not supports_v3_screens(BeelineModel.MOTO, FirmwareVersion(4, 2, 999))
        assert not supports_v3_screens(BeelineModel.MOTO, None)

    def test_screens_v3_moto2_gate_is_41(self):
        # Prior-art assumption: Moto II APK analyses show ShowScreenLoopV3 from 4.1.
        assert supports_v3_screens(BeelineModel.MOTO2, FirmwareVersion(4, 1, 0))

    def test_elevation_graph_never_on_classic_or_moto2(self):
        for model in (BeelineModel.MOTO, BeelineModel.MOTO2, BeelineModel.BOSCH):
            assert not supports_elevation_graph(model, FirmwareVersion(9, 9, 9))

    def test_elevation_graph_velo2_from_42(self):
        assert supports_elevation_graph(BeelineModel.VELO2, FirmwareVersion(4, 2, 0))
        assert not supports_elevation_graph(BeelineModel.VELO2, FirmwareVersion(4, 1, 0))

    def test_unknown_firmware_gates_closed(self):
        assert not supports_waypoint_screen(BeelineModel.MOTO2, None)

    def test_hidden_interactions(self):
        fw = FirmwareVersion(4, 3, 0)
        assert not hidden_interactions_handled_by_device(BeelineModel.MOTO, fw)
        assert hidden_interactions_handled_by_device(BeelineModel.MOTO2, fw)
        assert not hidden_interactions_handled_by_device(BeelineModel.MOTO2, FirmwareVersion(2, 9, 0))


class TestCommandAvailability:
    @pytest.mark.parametrize("command", [
        Command.SET_POLYLINE, Command.SET_MOVING_STATE, Command.SET_LED,
        Command.SET_ELEVATION_DATA, Command.SET_CLIMB_STATE, Command.SET_DESTINATIONS,
    ])
    def test_moto1_rejects_modern_commands(self, command):
        reason = command_availability(
            BeelineModel.MOTO, FirmwareVersion(4, 3, 0), command
        )
        assert reason is not None and "MOTO" in reason

    @pytest.mark.parametrize("command", [
        Command.SET_BEARING, Command.SET_JUNCTION_INDICATOR, Command.SET_DISTANCE,
        Command.SET_DISTANCE_TO_DESTINATION, Command.SET_ETA, Command.SET_SCREEN,
        Command.SET_ROUTE_STATUS, Command.SET_SPEED, Command.SET_SPEED_LIMIT,
    ])
    def test_moto1_allows_navigation_commands(self, command):
        assert command_availability(
            BeelineModel.MOTO, FirmwareVersion(4, 3, 0), command
        ) is None

    def test_moto2_allows_modern_commands(self):
        for command in (Command.SET_LED, Command.SET_POLYLINE, Command.SET_MOVING_STATE):
            assert command_availability(
                BeelineModel.MOTO2, FirmwareVersion(4, 3, 0), command
            ) is None

    def test_elevation_allowed_on_velo2_from_42(self):
        assert command_availability(
            BeelineModel.VELO2, FirmwareVersion(4, 2, 0), Command.SET_ELEVATION_DATA
        ) is None
        assert command_availability(
            BeelineModel.VELO2, FirmwareVersion(4, 1, 0), Command.SET_ELEVATION_DATA
        ) is not None

    def test_waypoint_info_gated_by_firmware(self):
        assert command_availability(
            BeelineModel.MOTO, FirmwareVersion(4, 1, 0), Command.SET_WAYPOINT_INFO
        ) is not None
        assert command_availability(
            BeelineModel.MOTO, FirmwareVersion(4, 2, 0), Command.SET_WAYPOINT_INFO
        ) is None


class TestJunctionIndicatorRendering:
    """Live-verified on Moto 1 fw 4.3.773 (docs/assumptions.md L26): only the
    legacy junction family (roundabout/fork/keep-lane) renders a glyph."""

    @pytest.mark.parametrize("model", [
        BeelineModel.MOTO, BeelineModel.MOTO_METAL, BeelineModel.MOTO_TRIUMPH,
        BeelineModel.MOTO_LOUIS, BeelineModel.VELO,
    ])
    @pytest.mark.parametrize("junction", [
        Junction.NO_JUNCTION, Junction.ROUNDABOUT_CLOCKWISE,
        Junction.ROUNDABOUT_ANTI_CLOCKWISE, Junction.FORK_LEFT,
        Junction.FORK_RIGHT, Junction.KEEP_LEFT, Junction.KEEP_RIGHT,
    ])
    def test_classic_models_render_legacy_family(self, model, junction):
        assert renders_junction_indicator(model, junction.value)

    @pytest.mark.parametrize("model", [
        BeelineModel.MOTO, BeelineModel.VELO,
    ])
    @pytest.mark.parametrize("junction", [
        Junction.TURN_LEFT, Junction.STRAIGHT, Junction.MERGE_RIGHT,
        Junction.ROUNDABOUT_RHS_RIGHT, Junction.U_TURN_LEFT,
    ])
    def test_classic_models_ignore_extended_family(self, model, junction):
        assert not renders_junction_indicator(model, junction.value)

    @pytest.mark.parametrize("junction", [
        Junction.TURN_LEFT, Junction.ROUNDABOUT_CLOCKWISE,
    ])
    def test_new_generation_models_render_both_families(self, junction):
        assert renders_junction_indicator(BeelineModel.MOTO2, junction.value)
