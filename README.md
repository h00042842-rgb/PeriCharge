# PeriCharge

Windows desktop and system-tray application for monitoring the battery level of the **Redragon M602-KS** wireless mouse through its bundled 2.4 GHz USB receiver.

## Features

- Reads the Redragon M602-KS battery percentage.
- Checks the mouse link state before querying battery, so cached receiver values are not shown while the mouse is asleep or switched off.
- Takes five battery samples per poll and uses the median of a cluster of at least three readings within ±2 percentage points.
- Applies a second median filter over the last three successful polling cycles to suppress short-term percentage jitter without forcing the battery value to move only downward.
- Remembers the last HID path that completed a successful exchange and tries it first on later polls. This avoids repeatedly trying other HID paths that reject Feature Report writes.
- Keeps the last confirmed percentage visible when the mouse sleeps, the receiver does not answer, or samples disagree.
- Polls every 45 seconds; each Feature Report exchange waits 100 ms for the receiver.
- Shows the stabilized percentage in the Windows system-tray tooltip.
- Closing the main window hides the app in the tray; the tray menu provides Open, Settings, and Exit.
- Optional per-user Windows startup registration under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`; no administrator rights required.
- Read-only communication. DPI, lighting, button mappings, and other mouse settings are not modified.

## Redragon M602-KS protocol

- USB VID/PID: `258A:002F`
- HID collection: usage page `FF00`, usage `0001`, interface `1`
- Feature report size: 8 bytes
- Link check: `05 80`; response byte 2 = `01` means linked/awake, `00` means asleep/off.
- Battery request: `05 90 00 00 00 00 00 00`; wireless response: `05 90 11 <percent> ...`.
- Cable state `10` is not interpreted as wireless percentage.

## Diagnostics

A rotating log is saved to:

```
%LOCALAPPDATA%\PeriCharge\logs\PeriCharge.log
```

It records a short hashed label for each HID path (not the raw path or serial number), failed candidate exchanges, sample sets, and both the per-poll median and the three-cycle median.

## Build

GitHub Actions runs tests and builds a standalone `PeriCharge.exe` for Windows x64 on each push to `main` or by manual dispatch. Download the `PeriCharge-Windows-x64` artifact from the workflow run.

Local development:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
python main.py
```

## Autostart

The option **Автоматический запуск при старте системы** registers the current executable for the current Windows user. Turning the option off removes its registry value.
