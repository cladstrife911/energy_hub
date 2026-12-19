import sqlite3
import time
from datetime import datetime

import pytest

from energy_hub.history import SLOT_S, PowerHistory

NOW = 1_000_000 * SLOT_S + 600  # 10 minutes into a slot
CURRENT = NOW - 600


def make(tmp_path, now=NOW):
    return PowerHistory(tmp_path / "sub" / "hub.db", clock=lambda: now)


def test_empty_history_has_48_slots(tmp_path):
    slots = make(tmp_path).last_24h()["slots"]
    assert len(slots) == 48
    assert slots[-1] == {"start": CURRENT, "end": CURRENT + SLOT_S, "average_va": None, "samples": 0, "in_progress": True}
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


DAY = 86400


@pytest.fixture
def paris(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Paris")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def local(text):
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").timestamp())


def test_full_history_empty(tmp_path):
    assert make(tmp_path).full() == {"unit": "slot", "slots": []}


@pytest.mark.parametrize("days, unit", [
    (0, "slot"), (1, "slot"), (3, "3_hours"), (30, "day"), (200, "week"), (1000, "month"), (4000, "year"),
])
def test_full_history_unit(tmp_path, paris, days, unit):
    history = make(tmp_path)
    history.add(NOW - days * DAY, 400)
    history.add(NOW, 600)
    result = history.full()
    slots = result["slots"]
    assert result["unit"] == unit
    assert len(slots) <= 62
    assert slots[0]["start"] <= NOW - days * DAY < slots[0]["end"]
    assert slots[-1]["in_progress"] and not any(s["in_progress"] for s in slots[:-1])
    assert all(a["end"] == b["start"] for a, b in zip(slots, slots[1:]))
    assert slots[-1]["average_va"] == (600 if days else 500)
    if days:
        assert slots[0]["average_va"] == 400


def test_days_follow_local_time_across_clock_change(tmp_path, paris):
    # Clocks go forward on 2027-03-28 in France: that day lasts 23 hours
    history = make(tmp_path, local("2027-04-10 12:00"))
    history.add(local("2027-03-27 23:45"), 100)
    history.add(local("2027-03-28 00:15"), 300)
    history.add(local("2027-03-28 23:45"), 500)
    slots = history.full()["slots"]
    assert [s["average_va"] for s in slots[:3]] == [100, 400, None]
    assert slots[1]["end"] - slots[1]["start"] == 23 * 3600


def test_full_history_weighs_half_hours_equally(tmp_path, paris):
    history = make(tmp_path, local("2027-02-10 12:00"))
    for second in range(9):
        history.add(local("2027-01-10 10:00") + second, 100)
    history.add(local("2027-01-10 10:30"), 300)
    assert history.full()["slots"][0]["average_va"] == 200


def test_database_of_the_first_version_is_upgraded(tmp_path):
    path = tmp_path / "hub.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE power_slots (start INTEGER PRIMARY KEY, "
                   "total_va INTEGER NOT NULL, samples INTEGER NOT NULL)")
        db.execute("INSERT INTO power_slots VALUES (?, 1000, 2)", (CURRENT,))
    db.close()
    for _ in range(2):  # the second start must not try to upgrade again
        history = PowerHistory(path, clock=lambda: NOW)
        history.add(NOW, 2000, 47_000_000, 33_000_000)
        history.close()
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT * FROM power_slots").fetchall() == [(CURRENT, 5000, 4, 47_000_000, 33_000_000)]
    db.close()
