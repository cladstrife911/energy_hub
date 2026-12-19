from energy_hub.history import SLOT_S, PowerHistory

NOW = 1_000_000 * SLOT_S + 600  # 10 minutes into a slot
CURRENT = NOW - 600


def make(tmp_path, now=NOW):
    return PowerHistory(tmp_path / "sub" / "hub.db", clock=lambda: now)


def test_empty_history_has_48_slots(tmp_path):
    slots = make(tmp_path).last_24h()["slots"]
    assert len(slots) == 48
    assert slots[-1] == {"start": CURRENT, "average_va": None, "samples": 0, "in_progress": True}
    assert slots[0]["start"] == CURRENT - 47 * SLOT_S
    assert not any(s["in_progress"] for s in slots[:-1])


def test_average_per_slot(tmp_path):
    history = make(tmp_path)
    history.add(CURRENT - 1, 500)  # last second of the previous slot
    history.add(CURRENT, 1000)
    history.add(CURRENT + 5.5, 2001)
    slots = history.last_24h()["slots"]
    assert slots[-2]["average_va"] == 500
    assert (slots[-1]["average_va"], slots[-1]["samples"]) == (1500, 2)


def test_zero_power_is_not_missing_data(tmp_path):
    history = make(tmp_path)
    history.add(NOW, 0)
    assert history.last_24h()["slots"][-1]["average_va"] == 0


def test_slots_older_than_24h_are_not_returned(tmp_path):
    history = make(tmp_path)
    history.add(CURRENT - 47 * SLOT_S - 1, 900)
    assert all(s["average_va"] is None for s in history.last_24h()["slots"])


def test_slot_continues_after_restart(tmp_path):
    first = make(tmp_path)
    first.add(NOW, 100)
    first.close()
    second = make(tmp_path)
    second.add(NOW + 5, 300)
    assert second.last_24h()["slots"][-1]["average_va"] == 200


def test_storage_failure_does_not_raise(tmp_path):
    history = make(tmp_path)
    history.close()
    history.add(NOW, 100)
