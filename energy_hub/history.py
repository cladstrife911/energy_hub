"""Average apparent power and meter indexes per 30-minute slot, stored in SQLite."""
import logging
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger(__name__)

SLOT_S = 30 * 60
SLOT_COUNT = 48  # 24 hours

# Full history: (longest span in days, unit, SQL giving the local start of the unit).
# The first unit that fits is used, which keeps the graph at about 60 columns.
LOCAL = "start, 'unixepoch', 'localtime'"
UNITS = (
    (1.25, "slot", f"strftime('%Y-%m-%d %H:%M', {LOCAL})"),
    (7, "3_hours", f"strftime('%Y-%m-%d ', {LOCAL}) || printf('%02d:00', strftime('%H', {LOCAL}) / 3 * 3)"),
    (60, "day", f"strftime('%Y-%m-%d 00:00', {LOCAL})"),
    (420, "week", f"strftime('%Y-%m-%d 00:00', {LOCAL}, 'weekday 0', '-6 days')"),
    (1860, "month", f"strftime('%Y-%m-01 00:00', {LOCAL})"),
    (float("inf"), "year", f"strftime('%Y-01-01 00:00', {LOCAL})"),
)


def next_start(start, unit):
    """Start of the following unit. Local time, so that days follow the clock changes."""
    if unit == "month":
        return (start + timedelta(days=31)).replace(day=1)
    if unit == "year":
        return start.replace(year=start.year + 1)
    return start + {"3_hours": timedelta(hours=3), "day": timedelta(days=1), "week": timedelta(days=7)}[unit]


class PowerHistory:
    def __init__(self, path, clock=time.time):
        self._clock = clock
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, isolation_level=None)  # autocommit
        # One small write every 10 s: do not force each of them onto the disk
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        # The sum and the count are kept, so that a slot can continue after a restart
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS power_slots ("
            "start INTEGER PRIMARY KEY, total_va INTEGER NOT NULL, samples INTEGER NOT NULL, "
            "peak_index_wh INTEGER, off_peak_index_wh INTEGER)"
        )
        # Databases created by the first version do not have the indexes
        columns = {row[1] for row in self._db.execute("PRAGMA table_info(power_slots)")}
        for column in ("peak_index_wh", "off_peak_index_wh"):
            if column not in columns:
                self._db.execute(f"ALTER TABLE power_slots ADD COLUMN {column} INTEGER")

    def add(self, measured_at, power_va, peak_index_wh=None, off_peak_index_wh=None):
        """Indexes: the last ones received in the slot are kept."""
        start = int(measured_at) // SLOT_S * SLOT_S
        try:
            self._db.execute(
                "INSERT INTO power_slots (start, total_va, samples, peak_index_wh, off_peak_index_wh) "
                "VALUES (?, ?, 1, ?, ?) ON CONFLICT(start) DO UPDATE SET "
                "total_va = total_va + excluded.total_va, samples = samples + 1, "
                "peak_index_wh = excluded.peak_index_wh, off_peak_index_wh = excluded.off_peak_index_wh",
                (start, power_va, peak_index_wh, off_peak_index_wh),
            )
        except sqlite3.Error:
            # The live measurement must keep working, for example with a full disk
            log.exception("Unable to store the measurement")

    def last_24h(self):
        """The current slot, still in progress, and the 47 before it."""
        current = int(self._clock()) // SLOT_S * SLOT_S
        first = current - (SLOT_COUNT - 1) * SLOT_S
        rows = {
            start: (total / samples, samples)
            for start, total, samples in self._db.execute(
                "SELECT start, total_va, samples FROM power_slots WHERE start BETWEEN ? AND ?",
                (first, current),
            )
        }
        slots = []
        for start in range(first, current + SLOT_S, SLOT_S):
            average, samples = rows.get(start, (None, 0))
            slots.append({
                "start": start,
                "end": start + SLOT_S,
                "average_va": None if average is None else round(average),
                "samples": samples,
                "in_progress": start == current,
            })
        return {"unit": "slot", "slots": slots}

    def full(self):
        """Everything since the first measurement, in units adapted to the duration."""
        now = int(self._clock())
        current = now // SLOT_S * SLOT_S
        first = self._db.execute("SELECT MIN(start) FROM power_slots WHERE start <= ?", (current,)).fetchone()[0]
        if first is None:
            return {"unit": "slot", "slots": []}
        days = (now - first) / 86400
        unit, key = next((unit, key) for longest, unit, key in UNITS if days <= longest)
        if unit == "slot":
            key = "start"
        # Each half hour has the same weight, whatever its number of measurements
        averages = dict(self._db.execute(
            f"SELECT {key} AS unit_start, AVG(1.0 * total_va / samples) FROM power_slots "
            "WHERE start <= ? GROUP BY unit_start ORDER BY unit_start",
            (current,),
        ))

        if unit == "slot":
            starts = [(start, start, start + SLOT_S) for start in range(first, current + SLOT_S, SLOT_S)]
        else:
            starts = []
            start = datetime.strptime(next(iter(averages)), "%Y-%m-%d %H:%M")
            while start.timestamp() <= now:
                end = next_start(start, unit)
                starts.append((start.strftime("%Y-%m-%d %H:%M"), int(start.timestamp()), int(end.timestamp())))
                start = end
        return {"unit": unit, "slots": [
            {
                "start": start,
                "end": end,
                "average_va": round(averages[name]) if name in averages else None,
                "in_progress": start <= now < end,
            }
            for name, start, end in starts
        ]}

    def close(self):
        self._db.close()
