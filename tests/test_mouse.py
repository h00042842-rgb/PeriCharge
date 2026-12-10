from types import SimpleNamespace
import sys

from pericharge import mouse
from pericharge.mouse import (
    BATTERY_REQUEST,
    LINK_REQUEST,
    _candidate_devices,
    parse_battery_report,
    parse_link_report,
    read_m602ks_battery,
    stable_percent,
)


def test_m602_requests_are_exact_eight_byte_feature_reports():
    assert LINK_REQUEST == bytes([0x05, 0x80, 0, 0, 0, 0, 0, 0])
    assert BATTERY_REQUEST == bytes([0x05, 0x90, 0, 0, 0, 0, 0, 0])


def test_link_report_distinguishes_awake_and_asleep():
    assert parse_link_report([0x05, 0x80, 0x01, 0x01, 0, 0, 0, 0]) is True
    assert parse_link_report([0x05, 0x80, 0x00, 0x02, 0, 0, 0, 0]) is False
    assert parse_link_report([0x05, 0x90, 0x11, 60]) is None
    assert parse_link_report([0x05, 0x80]) is None


def test_wireless_battery_report_is_parsed():
    assert parse_battery_report([0x05, 0x90, 0x11, 63, 0, 0, 0, 0]) == 63
    assert parse_battery_report([0x05, 0x90, 0x11, 0, 0, 0, 0, 0]) == 0
    assert parse_battery_report([0x05, 0x90, 0x11, 100, 0, 0, 0, 0]) == 100


def test_non_battery_and_cable_status_frames_are_rejected():
    assert parse_battery_report([0x05, 0x80, 0x11, 63, 0, 0, 0, 0]) is None
    assert parse_battery_report([0x05, 0x90, 0x10, 63, 0, 0, 0, 0]) is None
    assert parse_battery_report([0x05, 0x90, 0x12, 63, 0, 0, 0, 0]) is None
    assert parse_battery_report([0x05, 0x90, 0x11, 101, 0, 0, 0, 0]) is None
    assert parse_battery_report([0x05, 0x90]) is None


def test_stable_percent_requires_two_matching_samples():
    assert stable_percent([60, 60, 61]) == (60, 2)
    assert stable_percent([60, 61, 60]) == (60, 2)
    assert stable_percent([60, 61, 62]) is None
    assert stable_percent([60]) is None
    assert stable_percent([None, 60, 60]) == (60, 2)


def test_hid_collection_filter_is_strict_and_excludes_m690():
    class FakeHid:
        @staticmethod
        def enumerate(vendor_id, product_id):
            assert (vendor_id, product_id) == (0x258A, 0x002F)
            return [
                {"path": b"wrong-usage", "usage_page": 0x0001, "usage": 0x0002, "interface_number": 1},
                {"path": b"wrong-interface", "usage_page": 0xFF00, "usage": 1, "interface_number": 0},
                {"path": b"unknown-interface", "usage_page": 0xFF00, "usage": 1},
                {"path": b"m690", "usage_page": 0xFF00, "usage": 1, "interface_number": 1, "product_string": "M690-PRO"},
                {"path": b"m602", "usage_page": 0xFF00, "usage": 1, "interface_number": 1, "product_string": "2.4G Wireless Receiver"},
            ]

    candidates = _candidate_devices(FakeHid)
    assert [item["path"] for item in candidates] == [b"m602"]


def test_reader_checks_link_then_requires_two_of_three_matching_battery_reads(monkeypatch):
    requests = []
    sleeps = []
    battery_samples = iter([60, 60, 61])

    class FakeDevice:
        def open_path(self, path):
            assert path == b"m602"

        def send_feature_report(self, payload):
            requests.append(bytes(payload))
            return len(payload)

        def get_feature_report(self, report_id, length):
            assert (report_id, length) == (0x05, 8)
            command = requests[-1][1]
            if command == 0x80:
                return [0x05, 0x80, 0x01, 0x01, 0, 0, 0, 0]
            return [0x05, 0x90, 0x11, next(battery_samples), 0, 0, 0, 0]

        def close(self):
            pass

    fake_hid = SimpleNamespace(
        enumerate=lambda vendor, product: [{
            "path": b"m602",
            "usage_page": 0xFF00,
            "usage": 1,
            "interface_number": 1,
            "product_string": "2.4G Wireless Receiver",
        }],
        device=FakeDevice,
    )
    monkeypatch.setitem(sys.modules, "hid", fake_hid)
    monkeypatch.setattr(mouse.time, "sleep", lambda seconds: sleeps.append(seconds))

    reading = read_m602ks_battery()

    assert reading is not None
    assert reading.percent == 60
    assert reading.confirmed_samples == 2
    assert reading.sample_values == (60, 60, 61)
    assert [request[1] for request in requests] == [0x80, 0x90, 0x90, 0x90]
    assert sleeps == [0.1, 0.1, 0.1, 0.1]


def test_reader_does_not_read_or_show_battery_when_mouse_is_asleep(monkeypatch):
    requests = []

    class FakeDevice:
        def open_path(self, path):
            pass

        def send_feature_report(self, payload):
            requests.append(bytes(payload))
            return len(payload)

        def get_feature_report(self, report_id, length):
            return [0x05, 0x80, 0x00, 0x02, 0, 0, 0, 0]

        def close(self):
            pass

    fake_hid = SimpleNamespace(
        enumerate=lambda vendor, product: [{
            "path": b"m602",
            "usage_page": 0xFF00,
            "usage": 1,
            "interface_number": 1,
            "product_string": "2.4G Wireless Receiver",
        }],
        device=FakeDevice,
    )
    monkeypatch.setitem(sys.modules, "hid", fake_hid)
    monkeypatch.setattr(mouse.time, "sleep", lambda seconds: None)

    assert read_m602ks_battery() is None
    assert [request[1] for request in requests] == [0x80]
