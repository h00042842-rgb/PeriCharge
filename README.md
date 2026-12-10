# PeriCharge

Windows tray application for monitoring battery levels of wireless peripherals.

## Current implementation

- Redragon M602-KS over its bundled 2.4 GHz USB receiver.
- Tray icon with battery percentage in its tooltip.
- Closing the window hides the app in the tray; the tray menu provides Open, Settings, and Exit.
- Optional per-user Windows startup registration under HKCU Run; no administrator rights required.
- Battery polling every 45 seconds. The last valid percentage remains visible if the receiver temporarily stops responding.
- Read-only HID communication; DPI, lighting, button mappings, and other mouse settings are not modified.

## Redragon M602-KS protocol

- USB VID/PID: `258A:002F`
- HID collection: usage page `FF00`, usage `0001`, interface `1`
- Feature report request: `05 90 00 00 00 00 00 00`
- Feature report 5 response: `05 90 <state> <percent> ...`
- State `10`: USB cable connected; state `11`: wireless/battery operation.

The protocol was derived from the bundled Redragon M602-KS software. It still needs confirmation against the owner's physical mouse and receiver. USB ID `258A:002F` is shared with other Redragon models, so the implementation uses the M602-KS query and excludes devices identified as M690-PRO.

## Headphone support

The repository was empty when work started, and no existing headphone application source code or headphone receiver identifiers were available in the supplied files. The headphone adapter is not yet implemented. It will be added once the exact headset model and receiver USB VID/PID (or existing source project) are available; no protocol is guessed.

## Build

GitHub Actions runs tests and builds `PeriCharge.exe` for Windows x64 on each push to `main` or by manual dispatch. Download the `PeriCharge-Windows-x64` artifact from the workflow run.

Local development:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
python main.py
```

## Autostart

The option **Автоматический запуск при старте системы** registers the current executable for the current Windows user under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. The application starts hidden in the tray. Turning the option off removes its registry value.
