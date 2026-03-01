from pathlib import Path

from src.tui.history import CommandHistory


class TestCommandHistory:
    def test_empty_history(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        assert h.entries == []

    def test_append_and_read(self, tmp_path):
        path = tmp_path / "history"
        h = CommandHistory(path)
        h.append("scan")
        h.append("connect")
        assert h.entries == ["scan", "connect"]
        # Verify persistence
        h2 = CommandHistory(path)
        assert h2.entries == ["scan", "connect"]

    def test_skip_consecutive_duplicates(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        h.append("scan")
        h.append("scan")
        h.append("connect")
        h.append("scan")
        assert h.entries == ["scan", "connect", "scan"]

    def test_skip_blank(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        h.append("")
        h.append("  ")
        assert h.entries == []

    def test_cap_at_max(self, tmp_path):
        h = CommandHistory(tmp_path / "history", max_entries=5)
        for i in range(10):
            h.append(f"cmd{i}")
        assert len(h.entries) == 5
        assert h.entries[0] == "cmd5"
        assert h.entries[-1] == "cmd9"

    def test_creates_parent_dirs(self, tmp_path):
        path = tmp_path / "sub" / "dir" / "history"
        h = CommandHistory(path)
        h.append("test")
        assert path.exists()

    def test_navigate_up_down(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        h.append("first")
        h.append("second")
        h.append("third")

        assert h.navigate_up() == "third"
        assert h.navigate_up() == "second"
        assert h.navigate_up() == "first"
        assert h.navigate_up() == "first"  # stays at oldest

        assert h.navigate_down() == "second"
        assert h.navigate_down() == "third"
        assert h.navigate_down() is None  # past end = clear
        assert h.navigate_down() is None  # stays at end

    def test_reset_navigation(self, tmp_path):
        h = CommandHistory(tmp_path / "history")
        h.append("one")
        h.append("two")
        h.navigate_up()
        h.navigate_up()
        h.reset_navigation()
        assert h.navigate_up() == "two"
