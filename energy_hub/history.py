"""Average apparent power per 30-minute slot, stored in SQLite."""
import logging
import sqlite3
import time
from pathlib import Path

log = logging.getLogger(__name__)

SLOT_S = 30 * 60
SLOT_COUNT = 48  # 24 hours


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
            "start INTEGER PRIMARY KEY, total_va INTEGER NOT NULL, samples INTEGER NOT NULL)"
        )

    def add(self, measured_at, power_va):
        start = int(measured_at) // SLOT_S * SLOT_S
        try:
            self._db.execute(
                "INSERT INTO power_slots VALUES (?, ?, 1) ON CONFLICT(start) DO UPDATE SET "
                "total_va = total_va + excluded.total_va, samples = samples + 1",
                (start, power_va),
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
                "average_va": None if average is None else round(average),
                "samples": samples,
                "in_progress": start == current,
            })
        return {"slot_s": SLOT_S, "slots": slots}

    def close(self):
        self._db.close()
