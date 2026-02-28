"""Tests for config persistence."""

import json
from pathlib import Path

from src.config import load_config, save_last_device, clear_last_device


class TestLoadConfig:
    def test_missing_file(self, tmp_path):
        result = load_config(tmp_path / "config.json")
        assert result == {}

    def test_valid_file(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text(json.dumps({"last_device": {"address": "ABC", "name": "Dev"}}))
        result = load_config(cfg)
        assert result == {"last_device": {"address": "ABC", "name": "Dev"}}

    def test_corrupt_file(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text("not json")
        result = load_config(cfg)
        assert result == {}


class TestSaveLastDevice:
    def test_creates_dir_and_file(self, tmp_path):
        cfg = tmp_path / "subdir" / "config.json"
        save_last_device("ADDR-123", "My Device", cfg)
        data = json.loads(cfg.read_text())
        assert data["last_device"]["address"] == "ADDR-123"
        assert data["last_device"]["name"] == "My Device"

    def test_preserves_other_keys(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text(json.dumps({"other": "value"}))
        save_last_device("ADDR", "Dev", cfg)
        data = json.loads(cfg.read_text())
        assert data["other"] == "value"
        assert data["last_device"]["address"] == "ADDR"


class TestClearLastDevice:
    def test_removes_key(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text(json.dumps({"last_device": {"address": "X", "name": "Y"}, "other": 1}))
        clear_last_device(cfg)
        data = json.loads(cfg.read_text())
        assert "last_device" not in data
        assert data["other"] == 1

    def test_missing_file_noop(self, tmp_path):
        cfg = tmp_path / "config.json"
        clear_last_device(cfg)  # should not raise
