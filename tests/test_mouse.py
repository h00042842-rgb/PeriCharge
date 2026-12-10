from pericharge.mouse import parse_battery_report, REQUEST


def test_request_is_m602ks_read_only_feature_report():
    assert REQUEST == bytes([0x05, 0x90, 0, 0, 0, 0, 0, 0])


def test_wireless_battery_report():
    result = parse_battery_report([0x05, 0x90, 0x11, 63, 0, 0, 0, 0])
    assert result is not None
    assert result.percent == 63
    assert result.usb_connected is False
    assert result.charging is False


def test_cable_state_below_full_is_charging():
    result = parse_battery_report([0x05, 0x90, 0x10, 42, 0, 0, 0, 0])
    assert result is not None
    assert result.percent == 42
    assert result.usb_connected is True
    assert result.charging is True


def test_full_battery_on_cable_is_not_marked_charging():
    result = parse_battery_report([0x05, 0x90, 0x10, 100, 0, 0, 0, 0])
    assert result is not None
    assert result.percent == 100
    assert result.usb_connected is True
    assert result.charging is False


def test_unrelated_or_invalid_reports_are_rejected():
    assert parse_battery_report([0x05, 0x80, 0x11, 63, 0, 0, 0, 0]) is None
    assert parse_battery_report([0x05, 0x90, 0x12, 63, 0, 0, 0, 0]) is None
    assert parse_battery_report([0x05, 0x90, 0x11, 0, 0, 0, 0, 0]) is None
    assert parse_battery_report([0x05, 0x90, 0x11, 101, 0, 0, 0, 0]) is None
    assert parse_battery_report([0x05, 0x90]) is None


def test_hid_collection_filter_excludes_other_interfaces_and_m690():
    from pericharge.mouse import _candidate_devices

    class FakeHid:
        @staticmethod
        def enumerate(vendor_id, product_id):
            assert (vendor_id, product_id) == (0x258A, 0x002F)
            return [
                {"path": b"wrong-usage", "usage_page": 0x0001, "usage": 0x0002, "interface_number": 1},
                {"path": b"wrong-interface", "usage_page": 0xFF00, "usage": 1, "interface_number": 0},
                {"path": b"m690", "usage_page": 0xFF00, "usage": 1, "interface_number": 1, "product_string": "M690-PRO"},
                {"path": b"m602", "usage_page": 0xFF00, "usage": 1, "interface_number": 1, "product_string": "2.4G Wireless Mouse"},
            ]

    candidates = _candidate_devices(FakeHid)
    assert [item["path"] for item in candidates] == [b"m602"]
