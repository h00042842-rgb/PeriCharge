# PeriCharge

Windows desktop and system-tray application for monitoring the battery level of the **Redragon M602-KS** wireless mouse through its bundled 2.4 GHz USB receiver.

## Features

- Reads the Redragon M602-KS battery percentage.
- Shows the last confirmed percentage in the Windows system-tray tooltip.
- Polls the receiver every 45 seconds.
- Checks the mouse link state before querying battery. This avoids presenting the receiver's cached battery value while the mouse is asleep or switched off.
- Takes three battery samples and accepts a new percentage only when at least two valid responses agree.
- Keeps the last confirmed percentage visible when the mouse sleeps, the receiver does not answer, or samples disagree.
- Closing the main window hides the app in the tray; the tray menu provides Open, Settings, and Exit.
- Optional per-user Windows startup registration under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`; no administrator rights required.
- Starts hidden in the tray when launched from Windows startup.
- Uses read-only HID status queries. It does not change DPI, lighting, button mappings, or other mouse settings.

## Redragon M602-KS protocol

- USB VID/PID: `258A:002F`
- HID collection: usage page `FF00`, usage `0001`, interface `1`
- Feature report size: exactly 8 bytes
- Link request: `05 80 00 00 00 00 00 00`; response byte 2 = `01` means linked/awake, `00` means asleep/off.
- Battery request: `05 90 00 00 00 00 00 00`; response `05 90 11 <percent> ...`.
- The application waits 100 ms after each feature request and requires two matching battery samples out of three.
- Cable state `10` is not treated as a wireless percentage response.

The link-check and battery exchange were cross-checked against an implementation whose M602-KS receiver was tested by its contributor, as well as SinoWealth receiver protocol notes. The protocol still needs final confirmation on the owner's physical mouse.

## Diagnostics

A rotating log is saved to:

```
%LOCALAPPDATA%\PeriCharge\logs\PeriCharge.log
```

The log records link-check results, raw rejected feature responses, battery samples, and accepted readings. It is useful if the receiver produces another inconsistent response.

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
