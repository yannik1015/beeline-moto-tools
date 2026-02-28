from src.completions import COMMANDS, ARG_COMPLETIONS


class TestCompletionData:
    def test_commands_is_nonempty_list_of_strings(self):
        assert isinstance(COMMANDS, list)
        assert len(COMMANDS) > 30
        assert all(isinstance(c, str) for c in COMMANDS)

    def test_commands_sorted(self):
        assert COMMANDS == sorted(COMMANDS)

    def test_common_commands_present(self):
        for cmd in ("scan", "connect", "disconnect", "bearing", "screen", "help", "quit"):
            assert cmd in COMMANDS

    def test_arg_completions_has_screen(self):
        completions = ARG_COMPLETIONS.get(("screen", 0))
        assert completions is not None
        assert "navigation" in completions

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
