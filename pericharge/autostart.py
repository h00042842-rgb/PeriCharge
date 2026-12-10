"""Per-user Windows startup registration."""

from __future__ import annotations

import os
import subprocess
import sys

APP_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REGISTRY_NAME = "PeriCharge"


def startup_command() -> str:
    """Build a quoted command that starts the application hidden in the tray."""
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([sys.executable, "--minimized"])

    script_path = os.path.abspath(sys.argv[0])
    return subprocess.list2cmdline([sys.executable, script_path, "--minimized"])


def set_autostart(enabled: bool) -> None:
    """Enable or disable autostart for the current Windows user (no admin rights required)."""
    if os.name != "nt":
        raise OSError("Автозапуск поддерживается только в Windows")

    import winreg

    if enabled:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            APP_RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, APP_REGISTRY_NAME, 0, winreg.REG_SZ, startup_command())
        return

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            APP_RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            try:
                winreg.DeleteValue(key, APP_REGISTRY_NAME)
            except FileNotFoundError:
                pass
    except FileNotFoundError:
        pass


def is_autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APP_RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            value, _ = winreg.QueryValueEx(key, APP_REGISTRY_NAME)
            return bool(value)
    except FileNotFoundError:
        return False
