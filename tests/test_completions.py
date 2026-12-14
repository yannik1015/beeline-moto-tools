from src.tui.completions import COMMANDS, ARG_COMPLETIONS


class TestCompletionData:
    def test_commands_is_nonempty_list_of_strings(self):
        assert isinstance(COMMANDS, list)
        assert len(COMMANDS) > 30
        assert all(isinstance(c, str) for c in COMMANDS)

    def test_commands_sorted(self):
        assert COMMANDS == sorted(COMMANDS)

    def test_common_commands_present(self):
        for cmd in ("bearing", "screen", "help", "quit", "battery", "firmware"):
            assert cmd in COMMANDS

    def test_arg_completions_has_screen(self):
        completions = ARG_COMPLETIONS.get(("screen", 0))
        assert completions is not None
        assert "navigation" in completions

    def test_arg_completions_screen_includes_v3_names(self):
        # The completer must offer every name parse_screen() accepts.
        completions = ARG_COMPLETIONS.get(("screen", 0))
        assert completions is not None
        assert "home" in completions
        assert "start_ride" in completions
        # names present in both enums appear exactly once
        assert completions.count("speedometer") == 1
        assert completions == sorted(completions)

    def test_arg_completions_has_junction(self):
        completions = ARG_COMPLETIONS.get(("junction", 0))
        assert completions is not None
        assert "turn_left" in completions

    def test_arg_completions_has_backlight(self):
        completions = ARG_COMPLETIONS.get(("backlight", 0))
        assert set(completions) == {"on", "off"}

    def test_arg_completions_screen_v3_both_args(self):
        loops = ARG_COMPLETIONS.get(("screen_v3", 0))
        screens = ARG_COMPLETIONS.get(("screen_v3", 1))
        assert loops is not None and screens is not None
        assert "arrow_navigation" in loops
        assert "map_navigation" in screens

    def test_arg_completions_junction_lists_all_types_and_aliases(self):
        # The completer must offer every name parse_junction() accepts:
        # all 51 wire types plus natural aliases.
        from src.types import Junction

        completions = ARG_COMPLETIONS.get(("junction", 0))
        assert completions is not None
        enum_names = {j.name.lower() for j in Junction}
        assert len(enum_names) == 51
        assert enum_names <= set(completions)
        for alias in ("left", "right", "slight_left", "u_turn", "roundabout"):
            assert alias in completions
        assert completions == sorted(completions)
