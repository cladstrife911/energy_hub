import time

from energy_hub.sensecraft import build, is_authorized

MEASUREMENT = {
    "apparent_power_va": 2190, "current_a": 9, "tariff": "peak", "peak_index_wh": 47381975,
    "off_peak_index_wh": 33950534, "measured_at": 1000.0, "age_s": 1, "stale": False,
}
EMPTY = {"slots": [{"average_va": None, "samples": 0}]}


def test_values(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    history = {"slots": [{"average_va": 100, "samples": 3}, {"average_va": None, "samples": 0},
                         {"average_va": 500, "samples": 1}]}
    [data] = build({"device_online": True, "measurement": MEASUREMENT}, history)
    assert data == {
        "status": "OK", "power": "2190 VA", "current": "9 A", "tariff": "HP",
        "peak_index": "47382.0 kWh", "off_peak_index": "33950.5 kWh",
        "average_24h": "200 VA", "highest_24h": "500 VA", "date": "01/01/70", "time": "00:16",
        "power_va": 2190, "current_a": 9, "peak_index_kwh": 47382.0, "off_peak_index_kwh": 33950.5,
        "average_24h_va": 200, "highest_24h_va": 500,
    }


def test_no_data_keeps_the_same_fields():
    [full] = build({"device_online": True, "measurement": MEASUREMENT}, EMPTY)
    [empty] = build({"device_online": False, "measurement": None}, EMPTY)
    assert empty.keys() == full.keys()
    assert empty["status"] == "ESP32 offline"
    assert empty["power"] == empty["time"] == "--"


def test_zero_is_displayed():
    [data] = build({"device_online": True, "measurement": {**MEASUREMENT, "current_a": 0}}, EMPTY)
    assert data["current"] == "0 A"


def test_stale_measurement():
    [data] = build({"device_online": True, "measurement": {**MEASUREMENT, "stale": True}}, EMPTY)
    assert data["status"] == "No meter data"
    assert data["power"] == "2190 VA"


def test_token():
    assert is_authorized(None, "")
    assert is_authorized("Bearer abc", "abc")
    assert not is_authorized(None, "abc")
    assert not is_authorized("Bearer é", "abc")
