# PeriCharge

Windows desktop and system-tray application for monitoring the battery level of the **Redragon M602-KS** wireless mouse through its bundled 2.4 GHz USB receiver.

## Features

- Reads the Redragon M602-KS battery percentage.
- Shows the current percentage in the Windows system-tray tooltip.
- Polls the receiver every 45 seconds.
- Keeps the last valid percentage visible if the receiver temporarily stops responding.
- Closing the main window hides the app in the tray; the tray menu provides Open, Settings, and Exit.
- Optional per-user Windows startup registration under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`; no administrator rights required.
- Starts hidden in the tray when launched from Windows startup.
- Communicates with the receiver using read-only battery queries. It does not change DPI, lighting, button mappings, or other mouse settings.

## Redragon M602-KS protocol

- USB VID/PID: `258A:002F`
- HID collection: usage page `FF00`, usage `0001`, interface `1`
- Feature report request: `05 90 00 00 00 00 00 00`
- Feature report 5 response: `05 90 <state> <percent> ...`
- State `10`: USB cable connected; state `11`: wireless/battery operation.

The request is based on the bundled Redragon M602-KS software. The protocol still requires final confirmation against the owner's physical mouse and receiver. USB ID `258A:002F` is shared with other Redragon models, so the implementation selects the M602-KS HID collection and excludes devices identified as M690-PRO.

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
