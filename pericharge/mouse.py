"""Read-only battery polling for the Redragon M602-KS 2.4 GHz receiver."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any

VENDOR_ID = 0x258A
PRODUCT_ID = 0x002F
USAGE_PAGE = 0xFF00
USAGE = 0x0001
INTERFACE_NUMBER = 1
REPORT_ID = 0x05
REPORT_LENGTH = 8
REQUEST = bytes((0x05, 0x90, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00))
RESPONSE_DELAY_SECONDS = 0.020


@dataclass(frozen=True, slots=True)
class MouseBattery:
    percent: int
    usb_connected: bool
    charging: bool


def parse_battery_report(report: bytes | bytearray | list[int] | tuple[int, ...]) -> MouseBattery | None:
    """Parse report 05 90 <connection-state> <percent> ...

    State 0x11 means battery operation (wireless). State 0x10 means the USB
    cable is connected. A full battery on cable is not marked as charging.
    Invalid, unrelated, and out-of-range reports are rejected.
    """
    data = bytes(report)
    if len(data) < 4 or data[0] != REPORT_ID or data[1] != 0x90:
        return None

    state = data[2]
    percent = data[3]
    if state not in (0x10, 0x11) or not 1 <= percent <= 100:
        return None

    usb_connected = state == 0x10
    return MouseBattery(
        percent=percent,
        usb_connected=usb_connected,
        charging=(usb_connected and percent < 100),
    )


def _candidate_devices(hid_module: Any) -> list[dict[str, Any]]:
    """Return only the receiver's vendor-specific feature-report collection."""
    devices = hid_module.enumerate(VENDOR_ID, PRODUCT_ID)
    candidates: list[dict[str, Any]] = []
    for item in devices:
        if item.get("usage_page") != USAGE_PAGE or item.get("usage") != USAGE:
            continue
        # hidapi reports interface_number on Windows. Do not query another
        # collection if the expected interface is explicitly identified.
        interface_number = item.get("interface_number")
        if interface_number is not None and interface_number != INTERFACE_NUMBER:
            continue
        product_name = str(item.get("product_string") or "")
        if "M690" in product_name.upper():
            continue
        candidates.append(item)
    return candidates


def read_m602ks_battery() -> MouseBattery | None:
    """Perform one read-only battery query. Returns None when unavailable.

    Requires the optional 'hid' module supplied by the 'hidapi' package.
    The request exactly matches the M602-KS software's read-only query: one
    Feature Report 5 containing 05 90 followed by six zero bytes.
    """
    try:
        import hid  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depends on Windows package
        raise RuntimeError("Не установлен модуль hidapi") from exc

    candidates = _candidate_devices(hid)
    if not candidates:
        return None

    for info in candidates:
        device = hid.device()
        try:
            path = info.get("path")
            if not path:
                continue
            device.open_path(path)
            device.send_feature_report(list(REQUEST))
            time.sleep(RESPONSE_DELAY_SECONDS)
            response = device.get_feature_report(REPORT_ID, REPORT_LENGTH)
            parsed = parse_battery_report(response)
            if parsed is not None:
                return parsed
        except (OSError, ValueError, TypeError):
            # Device may have gone to sleep or been unplugged between enumerate/open.
            continue
        finally:
            try:
                device.close()
            except Exception:
                pass
    return None
