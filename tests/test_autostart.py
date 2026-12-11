import subprocess

from pericharge import autostart


def test_frozen_startup_command_uses_the_installed_executable(monkeypatch, tmp_path):
    executable = tmp_path / "PeriCharge Program" / "PeriCharge.exe"
    monkeypatch.setattr(autostart.sys, "executable", str(executable))
    monkeypatch.setattr(autostart.sys, "frozen", True, raising=False)

    assert autostart.startup_command() == subprocess.list2cmdline(
        [str(executable), "--minimized"]
    )


def test_development_startup_command_quotes_python_and_entrypoint(monkeypatch, tmp_path):
    python = tmp_path / "Python Runtime" / "python.exe"
    script = tmp_path / "PeriCharge Source" / "main.py"
    monkeypatch.setattr(autostart.sys, "executable", str(python))
    monkeypatch.setattr(autostart.sys, "argv", [str(script)])
    monkeypatch.setattr(autostart.sys, "frozen", False, raising=False)

    assert autostart.startup_command() == subprocess.list2cmdline(
        [str(python), str(script), "--minimized"]
    )


def test_stale_registry_command_is_not_reported_as_current(monkeypatch):
    monkeypatch.setattr(autostart.os, "name", "nt")
    monkeypatch.setattr(autostart, "_read_registered_command", lambda: '"C:\\Old\\PeriCharge.exe" --minimized')
    monkeypatch.setattr(autostart, "startup_command", lambda: '"C:\\New\\PeriCharge.exe" --minimized')

    assert autostart.is_autostart_enabled() is False


def test_registered_autostart_path_is_repaired(monkeypatch):
    writes = []
    monkeypatch.setattr(autostart.os, "name", "nt")
    monkeypatch.setattr(autostart, "_read_registered_command", lambda: '"C:\\Old\\PeriCharge.exe" --minimized')
    monkeypatch.setattr(autostart, "startup_command", lambda: '"C:\\New\\PeriCharge.exe" --minimized')
    monkeypatch.setattr(autostart, "set_autostart", lambda enabled: writes.append(enabled))

    assert autostart.repair_autostart_if_registered() is True
    assert writes == [True]


def test_missing_registry_entry_does_not_enable_autostart(monkeypatch):
    monkeypatch.setattr(autostart.os, "name", "nt")
    monkeypatch.setattr(autostart, "_read_registered_command", lambda: None)

    assert autostart.repair_autostart_if_registered() is False
