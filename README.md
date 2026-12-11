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
- Optional per-user Windows startup registration. The app checks that the registry command points to the current executable and repairs an old path after the program has been moved or reinstalled.
- Read-only communication. DPI, lighting, button mappings, and other mouse settings are not modified.

## Installer

The Windows installer is built by GitHub Actions using Inno Setup.

- Installs PeriCharge into the current user's Programs folder; administrator rights are not required.
- Adds a Start Menu shortcut and offers an optional Desktop shortcut.
- Offers an option to launch PeriCharge automatically when the user signs in to Windows. The choice is preserved when updating the app.
- Starts the application after installation unless the installer is run silently.
- Includes a standard Windows uninstaller. Uninstalling removes the PeriCharge startup registry entry but leaves diagnostic logs intact.

Download the PeriCharge-Installer-Windows-x64 artifact from the latest successful workflow run. The PeriCharge-Portable-Windows-x64 artifact is also provided for portable use.

## Redragon M602-KS protocol

- USB VID/PID: 258A:002F
- HID collection: usage page FF00, usage 0001, interface 1
- Feature report size: 8 bytes
- Link check: 05 80; response byte 2 = 01 means linked/awake, 00 means asleep/off.
- Battery request: 05 90 00 00 00 00 00 00; wireless response: 05 90 11 followed by percentage.
- Cable state 10 is not interpreted as wireless percentage.

## Diagnostics

A rotating log is saved to:

%LOCALAPPDATA%\PeriCharge\logs\PeriCharge.log

It records a short hashed label for each HID path (not the raw path or serial number), failed candidate exchanges, sample sets, and both the per-poll median and the three-cycle median.

## Build from source

GitHub Actions runs tests, builds the portable executable, and packages the Windows installer on each push to main or by manual dispatch.

Local development:

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
    python -m pytest -q
    python main.py
