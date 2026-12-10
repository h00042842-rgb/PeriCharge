"""Reliable, read-only battery polling for the Redragon M602-KS receiver.

The receiver can keep returning its last battery value while the mouse is asleep.
Always check the link state first, then confirm the battery level with repeated,
same-size feature-report reads.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import logging
import time
from typing import Any

VENDOR_ID = 0x258A
PRODUCT_ID = 0x002F
USAGE_PAGE = 0xFF00
USAGE = 0x0001
INTERFACE_NUMBER = 1

REPORT_ID = 0x05
REPORT_LENGTH = 8
LINK_COMMAND = 0x80
BATTERY_COMMAND = 0x90

LINK_REQUEST = bytes((0x05, 0x80, 0, 0, 0, 0, 0, 0))
BATTERY_REQUEST = bytes((0x05, 0x90, 0, 0, 0, 0, 0, 0))

# SinoWealth receivers are slow to complete the feature-report exchange.
RESPONSE_DELAY_SECONDS = 0.100
BATTERY_SAMPLE_COUNT = 3
BATTERY_SAMPLE_QUORUM = 2

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class MouseBattery:
    percent: int
    confirmed_samples: int
    sample_values: tuple[int, ...]
    usb_connected: bool = False
    charging: bool = False


def parse_link_report(
    report: bytes | bytearray | list[int] | tuple[int, ...],
) -> bool | None:
    """Return True when the mouse is linked, False when asleep/off, None for a bad frame."""
    data = bytes(report)
    if len(data) < 3 or data[0] != REPORT_ID or data[1] != LINK_COMMAND:
        return None
    return data[2] == 0x01


def parse_battery_report(
    report: bytes | bytearray | list[int] | tuple[int, ...],
) -> int | None:
    """Return the receiver's wireless battery percentage, or None for a non-battery frame.

    Only state 0x11 is a battery-percentage response. State 0x10 is a cable/charging
    status used by the mouse firmware and must not be interpreted as a percentage.
    Zero is retained as a valid critical-battery value when the link check succeeded.
    """
    data = bytes(report)
    if (
        len(data) < 4
        or data[0] != REPORT_ID
        or data[1] != BATTERY_COMMAND
        or data[2] != 0x11
        or data[3] > 100
    ):
        return None
    return data[3]


def stable_percent(samples: list[int | None] | tuple[int | None, ...]) -> tuple[int, int] | None:
    """Require two matching valid samples; returns (level, agreement count)."""
    valid: list[int] = []
    for value in samples:
        try:
            parsed = int(value)
        except (TypeError, ValueError, OverflowError):
            continue
        if 0 <= parsed <= 100:
            valid.append(parsed)

    if len(valid) < BATTERY_SAMPLE_QUORUM:
        return None

    value, count = Counter(valid).most_common(1)[0]
    if count < BATTERY_SAMPLE_QUORUM:
        return None
    return value, count


def _candidate_devices(hid_module: Any) -> list[dict[str, Any]]:
    """Select only the M602's vendor feature collection on interface 1."""
    candidates: list[dict[str, Any]] = []
    for item in hid_module.enumerate(VENDOR_ID, PRODUCT_ID):
        if item.get("usage_page") != USAGE_PAGE or item.get("usage") != USAGE:
            continue
        # The M602-KS receiver exposes this vendor feature collection on interface 1.
        if item.get("interface_number") != INTERFACE_NUMBER:
            continue
        product_name = str(item.get("product_string") or "")
        # VID/PID 258A:002F is shared with the M690-PRO receiver.
        if "M690" in product_name.upper():
            continue
        candidates.append(item)
    return candidates


def _feature_exchange(device: Any, request: bytes) -> bytes:
    """Send one 8-byte Feature Report and read back Feature Report 5."""
    written = device.send_feature_report(list(request))
    if written is False:
        raise OSError("USB feature request was rejected")
    if isinstance(written, int) and not isinstance(written, bool) and written < len(request):
        raise OSError(f"Incomplete USB feature request ({written}/{len(request)} bytes)")

    time.sleep(RESPONSE_DELAY_SECONDS)
    response = device.get_feature_report(REPORT_ID, REPORT_LENGTH)
    return bytes(response)


def read_m602ks_battery() -> MouseBattery | None:
    """Read M602-KS battery with link-check + 3-sample confirmation.

    Protocol: Feature Report 5, 8 bytes. Check 05 80 first; only if byte 2 is 01
    query 05 90. Then require at least two of three valid 05 90 11 <percent>
    replies to agree. An absent/asleep mouse or inconsistent sample set returns
    None so the UI can retain the last confirmed value instead of jumping.
    """
    try:
        import hid  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depends on Windows package
        raise RuntimeError("Не установлен модуль hidapi") from exc

    candidates = _candidate_devices(hid)
    if not candidates:
        LOGGER.info("M602-KS receiver collection was not found")
        return None

    for info in candidates:
        device = hid.device()
        path = info.get("path")
        if not path:
            continue

        try:
            device.open_path(path)

            # The receiver can retain a stale battery value while the mouse sleeps.
            link_response = _feature_exchange(device, LINK_REQUEST)
            linked = parse_link_report(link_response)
            if linked is None:
                LOGGER.warning("Unexpected M602 link response: %s", link_response.hex(" "))
                continue
            if not linked:
                LOGGER.info("M602 receiver reports mouse asleep/off; ignoring cached battery data")
                return None

            samples: list[int] = []
            for _ in range(BATTERY_SAMPLE_COUNT):
                response = _feature_exchange(device, BATTERY_REQUEST)
                percent = parse_battery_report(response)
                if percent is not None:
                    samples.append(percent)
                else:
                    LOGGER.warning("Rejected M602 battery response: %s", response.hex(" "))

            agreement = stable_percent(samples)
            if agreement is None:
                LOGGER.warning("M602 battery readings did not agree: %s", samples)
                continue

            percent, confirmed_count = agreement
            LOGGER.info(
                "M602 battery confirmed: %d%% (%d/%d matching; samples=%s)",
                percent,
                confirmed_count,
                len(samples),
                samples,
            )
            return MouseBattery(
                percent=percent,
                confirmed_samples=confirmed_count,
                sample_values=tuple(samples),
            )

        except (OSError, ValueError, TypeError) as exc:
            LOGGER.warning("M602 HID read failed: %s", exc)
            continue
        finally:
            try:
                device.close()
            except Exception:
                pass

    return None
