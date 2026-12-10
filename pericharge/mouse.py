"""Reliable, read-only battery polling for the Redragon M602-KS receiver."""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass
from hashlib import sha256
from statistics import median_low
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

# The SinoWealth receiver needs time to complete each Feature Report exchange.
RESPONSE_DELAY_SECONDS = 0.100

# Five short readings are robust against occasional stale/corrupt values.
BATTERY_SAMPLE_COUNT = 5
BATTERY_MIN_VALID_SAMPLES = 3
BATTERY_INLIER_TOLERANCE = 2

LOGGER = logging.getLogger(__name__)

# Once a candidate has completed the full link + battery exchange, try it first
# on the next poll. This avoids repeatedly opening HID collections that returned
# -1 from hid_send_feature_report in the user's diagnostic log.
_preferred_device_path: bytes | str | None = None


@dataclass(frozen=True, slots=True)
class MouseBattery:
    percent: int
    confirmed_samples: int
    sample_values: tuple[int, ...]
    usb_connected: bool = False
    charging: bool = False


class BatteryStabilizer:
    """Median filter over the last three confirmed polling cycles.

    One polling cycle already contains five validated HID samples. This second
    stage suppresses cycle-to-cycle jitter while allowing sustained real changes
    to pass after at most two further successful polls.
    """

    def __init__(self) -> None:
        self._history: deque[int] = deque(maxlen=3)
        self._last_value: int | None = None

    @property
    def history(self) -> tuple[int, ...]:
        return tuple(self._history)

    def update(self, percent: int) -> int:
        if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 100:
            raise ValueError("Battery percentage must be an integer from 0 to 100")

        self._history.append(percent)
        if self._last_value is None:
            self._last_value = percent
        elif len(self._history) == 3:
            self._last_value = median_low(self._history)
        return self._last_value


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
    """Return wireless battery percentage or None for a non-battery response.

    State 0x11 is the wireless battery report. State 0x10 is the cable/charging
    status and contains a status code rather than a wireless percentage.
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


def stable_percent(
    samples: list[int | None] | tuple[int | None, ...],
) -> tuple[int, int] | None:
    """Return the median of a cluster of at least 3 readings within ±2 percentage points.

    The earlier exact 2-of-3 vote could alternate between adjacent values when
    the sensor reported e.g. 70, 72, 72 and then 72, 70, 70. A median with a
    bounded inlier window is less sensitive to that quantization jitter.
    """
    valid: list[int] = []
    for value in samples:
        if isinstance(value, bool):
            continue
        try:
            parsed = int(value)
        except (TypeError, ValueError, OverflowError):
            continue
        if 0 <= parsed <= 100:
            valid.append(parsed)

    if len(valid) < BATTERY_MIN_VALID_SAMPLES:
        return None

    centre = median_low(valid)
    inliers = [value for value in valid if abs(value - centre) <= BATTERY_INLIER_TOLERANCE]
    if len(inliers) < BATTERY_MIN_VALID_SAMPLES:
        return None

    return median_low(inliers), len(inliers)


def _path_bytes(path: bytes | str | None) -> bytes:
    if isinstance(path, bytes):
        return path
    if isinstance(path, str):
        return path.encode("utf-8", errors="replace")
    return repr(path).encode("utf-8", errors="replace")


def _path_fingerprint(path: bytes | str | None) -> str:
    """A non-reversible path label for diagnostics; does not log serial numbers or raw paths."""
    return sha256(_path_bytes(path)).hexdigest()[:10]


def _candidate_devices(hid_module: Any) -> list[dict[str, Any]]:
    """Select the M602 vendor feature collection on interface 1 and prefer the last good path."""
    candidates: list[dict[str, Any]] = []
    for item in hid_module.enumerate(VENDOR_ID, PRODUCT_ID):
        if item.get("usage_page") != USAGE_PAGE or item.get("usage") != USAGE:
            continue
        if item.get("interface_number") != INTERFACE_NUMBER:
            continue
        product_name = str(item.get("product_string") or "")
        if "M690" in product_name.upper():
            continue

        # Some HID backends expose report lengths; when present, enforce the
        # receiver's feature-only 8-byte collection shape.
        feature_length = item.get("feature_report_length")
        input_length = item.get("input_report_length")
        output_length = item.get("output_report_length")
        if feature_length is not None and feature_length != REPORT_LENGTH:
            continue
        if input_length is not None and input_length != 0:
            continue
        if output_length is not None and output_length != 0:
            continue
        candidates.append(item)

    if _preferred_device_path is not None:
        candidates.sort(key=lambda item: item.get("path") != _preferred_device_path)
    return candidates


def _feature_exchange(device: Any, request: bytes) -> bytes:
    """Send and read Feature Report 5 at its exact descriptor size."""
    written = device.send_feature_report(list(request))
    if written is False:
        raise OSError("USB feature request was rejected")
    if isinstance(written, int) and not isinstance(written, bool) and written < len(request):
        raise OSError(f"Incomplete USB feature request ({written}/{len(request)} bytes)")

    time.sleep(RESPONSE_DELAY_SECONDS)
    response = device.get_feature_report(REPORT_ID, REPORT_LENGTH)
    return bytes(response)


def read_m602ks_battery() -> MouseBattery | None:
    """Check link state, take five battery samples and accept a robust median.

    The receiver can answer 05 90 from its cached copy while the mouse sleeps.
    Therefore 05 80 must report linked/awake before 05 90 is queried.
    """
    global _preferred_device_path

    try:
        import hid  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depends on Windows package
        raise RuntimeError("Не установлен модуль hidapi") from exc

    candidates = _candidate_devices(hid)
    if not candidates:
        LOGGER.info("M602-KS receiver collection was not found")
        return None

    if LOGGER.isEnabledFor(logging.INFO):
        summary = [
            {
                "index": index,
                "path": _path_fingerprint(info.get("path")),
                "interface": info.get("interface_number"),
                "usage_page": info.get("usage_page"),
                "usage": info.get("usage"),
                "product": str(info.get("product_string") or "")[:48],
            }
            for index, info in enumerate(candidates, start=1)
        ]
        LOGGER.info("M602 HID candidate order: %s", summary)

    for index, info in enumerate(candidates, start=1):
        device = hid.device()
        path = info.get("path")
        path_label = _path_fingerprint(path)
        if not path:
            LOGGER.warning("M602 candidate %d has no HID path", index)
            continue

        try:
            device.open_path(path)

            link_response = _feature_exchange(device, LINK_REQUEST)
            linked = parse_link_report(link_response)
            if linked is None:
                LOGGER.warning(
                    "M602 candidate %d path=%s returned an invalid link response: %s",
                    index, path_label, link_response.hex(" "),
                )
                if path == _preferred_device_path:
                    _preferred_device_path = None
                continue
            if not linked:
                LOGGER.info(
                    "M602 candidate %d path=%s reports mouse asleep/off; cached battery ignored",
                    index, path_label,
                )
                _preferred_device_path = path
                return None

            samples: list[int] = []
            for _ in range(BATTERY_SAMPLE_COUNT):
                response = _feature_exchange(device, BATTERY_REQUEST)
                percent = parse_battery_report(response)
                if percent is not None:
                    samples.append(percent)
                else:
                    LOGGER.warning(
                        "M602 candidate %d path=%s rejected battery response: %s",
                        index, path_label, response.hex(" "),
                    )

            agreement = stable_percent(samples)
            if agreement is None:
                LOGGER.warning(
                    "M602 candidate %d path=%s samples lacked a stable cluster: %s",
                    index, path_label, samples,
                )
                _preferred_device_path = path
                return None

            percent, confirmed_count = agreement
            _preferred_device_path = path
            LOGGER.info(
                "M602 battery confirmed: %d%% (%d/%d inliers within ±%d; samples=%s; path=%s)",
                percent,
                confirmed_count,
                len(samples),
                BATTERY_INLIER_TOLERANCE,
                samples,
                path_label,
            )
            return MouseBattery(
                percent=percent,
                confirmed_samples=confirmed_count,
                sample_values=tuple(samples),
            )

        except (OSError, ValueError, TypeError) as exc:
            LOGGER.warning(
                "M602 HID candidate %d path=%s product=%r failed: %s",
                index,
                path_label,
                str(info.get("product_string") or "")[:48],
                exc,
            )
            if path == _preferred_device_path:
                _preferred_device_path = None
            continue
        finally:
            try:
                device.close()
            except Exception:
                pass

    return None
