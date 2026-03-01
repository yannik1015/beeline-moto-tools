"""Best-effort host battery level detection."""

from __future__ import annotations

import platform
import re
import subprocess
import shutil
from typing import Optional


def _read_macos_battery() -> Optional[int]:
    if not _which("pmset"):
        return None
    try:
        output = subprocess.check_output(["pmset", "-g", "batt"], text=True)
    except Exception:
        return None
    match = re.search(r"(\d{1,3})%", output)
    if not match:
        return None
    return _clamp_percent(int(match.group(1)))


def _read_linux_battery() -> Optional[int]:
    candidates = [
        "/sys/class/power_supply/BAT0/capacity",
        "/sys/class/power_supply/BAT1/capacity",
    ]
    for path in candidates:
        try:
            with open(path, "r", encoding="utf-8") as f:
                value = f.read().strip()
            if value:
                return _clamp_percent(int(value))
        except Exception:
            continue
    return None


def _read_windows_battery() -> Optional[int]:
    if platform.system().lower() != "windows":
        return None
    try:
        import ctypes
    except Exception:
        return None

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", ctypes.c_byte),
            ("BatteryFlag", ctypes.c_byte),
            ("BatteryLifePercent", ctypes.c_byte),
            ("SystemStatusFlag", ctypes.c_byte),
            ("BatteryLifeTime", ctypes.c_uint),
            ("BatteryFullLifeTime", ctypes.c_uint),
        ]

    status = SYSTEM_POWER_STATUS()
    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)) == 0:
        return None
    if status.BatteryLifePercent == 255:
        return None
    return _clamp_percent(int(status.BatteryLifePercent))


def _which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)


def _clamp_percent(value: int) -> int:
    return max(0, min(100, value))


def get_host_battery_level() -> Optional[int]:
    """Return host battery level percent, or None if unavailable."""
    system = platform.system().lower()
    if system == "darwin":
        return _read_macos_battery()
    if system == "linux":
        return _read_linux_battery()
    if system == "windows":
        return _read_windows_battery()
    return None
