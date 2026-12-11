"""Per-user Windows startup registration with stale-path recovery."""

from __future__ import annotations

import os
import subprocess
import sys

APP_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REGISTRY_NAME = "PeriCharge"


def _application_target() -> str:
    """Return the executable or entry-point script used by this process."""
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable)
    return os.path.abspath(sys.argv[0])


def startup_command() -> str:
    """Build a quoted command that starts this exact app build hidden in the tray."""
    if getattr(sys, "frozen", False):
        command = [sys.executable, "--minimized"]
    else:
        command = [sys.executable, _application_target(), "--minimized"]
    return subprocess.list2cmdline(command)


def _read_registered_command() -> str | None:
    if os.name != "nt":
        return None

    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            APP_RUN_KEY,
            0,
            winreg.KEY_QUERY_VALUE,
        ) as key:
            value, value_type = winreg.QueryValueEx(key, APP_REGISTRY_NAME)
            if value_type in (winreg.REG_SZ, getattr(winreg, "REG_EXPAND_SZ", winreg.REG_SZ)):
                return value if isinstance(value, str) and value.strip() else None
    except FileNotFoundError:
        return None
    return None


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
    """Return true only if Windows points to this exact executable and arguments."""
    if os.name != "nt":
        return False
    return _read_registered_command() == startup_command()


def repair_autostart_if_registered() -> bool:
    """Repair an existing PeriCharge Run entry after the executable was moved or reinstalled."""
    if os.name != "nt":
        return False

    registered_command = _read_registered_command()
    if not registered_command:
        return False

    expected_command = startup_command()
    if registered_command != expected_command:
        set_autostart(True)
    return True
