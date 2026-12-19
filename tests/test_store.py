from energy_hub.store import DEVICE_TIMEOUT_S, MEASUREMENT_STALE_S, MeasurementStore

VALUES = {"HCHC": 12345678, "HCHP": 23456789, "IINST": 4, "PTEC": 1, "PAPP": 920}


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def make():
    clock = Clock()
    return MeasurementStore("Home", clock), clock


def send(store, values, error):
    for name, value in values.items():
        store.handle_message(f"Home/TIC/{name}", str(value).encode())
    store.handle_message("Home/TIC/error", str(error).encode())


def test_empty():
    store, _ = make()
    assert store.snapshot() == {"device_online": False, "last_seen": None, "measurement": None}


def test_complete_batch():
    store, _ = make()
    send(store, VALUES, 0)
    result = store.snapshot()
    assert result["device_online"]
    assert result["measurement"] == {
        "apparent_power_va": 920, "current_a": 4, "tariff": "off_peak",
        "peak_index_wh": 23456789, "off_peak_index_wh": 12345678,
        "measured_at": 1000.0, "age_s": 0.0, "stale": False,
    }


def test_values_wait_for_end_of_batch():
    store, _ = make()
    store.handle_message("Home/TIC/PAPP", b"920")
    assert store.snapshot()["measurement"] is None


def test_incomplete_batch_is_rejected_and_not_mixed_with_next():
    store, _ = make()
    send(store, {"HCHC": 1, "HCHP": 2}, 0)
    send(store, {"IINST": 3, "PTEC": 0, "PAPP": 4}, 0)
    assert store.snapshot()["measurement"] is None


def test_meter_error_keeps_last_measurement_until_stale():
    store, clock = make()
    send(store, VALUES, 0)
    clock.now += MEASUREMENT_STALE_S + 1
    send(store, {}, 1)
    result = store.snapshot()
    assert result["device_online"]
    assert result["measurement"]["apparent_power_va"] == 920
    assert result["measurement"]["stale"]


def test_device_goes_offline():
    store, clock = make()
    send(store, {}, 1)
    assert store.snapshot()["device_online"]
    clock.now += DEVICE_TIMEOUT_S + 1
    assert not store.snapshot()["device_online"]


def test_invalid_and_foreign_messages_are_ignored():
    store, _ = make()
    store.handle_message("Home/TIC/PAPP", b"abc")
    store.handle_message("Home/TIC/PAPP", b"\xff")
    store.handle_message("Home/TIC/other", b"1")
    store.handle_message("Other/TIC/PAPP", b"1")
    assert store.snapshot()["last_seen"] is None


def test_unknown_tariff():
    store, _ = make()
    send(store, {**VALUES, "PTEC": 2}, 0)
    assert store.snapshot()["measurement"]["tariff"] == "unknown"
