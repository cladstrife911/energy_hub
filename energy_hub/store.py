"""Rebuild complete measurements from the messages published by the ESP32.

Every 10 seconds the firmware publishes one message per value under
"<prefix>/TIC/", then always ends the batch with "error":
  0 = the values just sent are valid
  1 = nothing was received from the meter (no values in this batch)
A measurement is therefore only accepted when "error" = 0 arrives.
"""
import logging
import time

log = logging.getLogger(__name__)

FIELDS = ("HCHC", "HCHP", "IINST", "PTEC", "PAPP")
TARIFFS = {0: "peak", 1: "off_peak"}

# The ESP32 publishes every 10 s: allow for a few missed batches
DEVICE_TIMEOUT_S = 40
MEASUREMENT_STALE_S = 60


class MeasurementStore:
    def __init__(self, topic_prefix, clock=time.time, on_measurement=None):
        self._base = f"{topic_prefix}/TIC/"
        self._clock = clock
        self._on_measurement = on_measurement
        self._pending = {}
        self._latest = None
        self._measured_at = None
        self._last_seen = None

    def handle_message(self, topic, payload):
        if not topic.startswith(self._base):
            return
        name = topic[len(self._base):]
        if name != "error" and name not in FIELDS:
            return
        try:
            value = int(bytes(payload).decode("ascii"))
        except ValueError:
            log.warning("Ignoring invalid value on %s: %r", topic, bytes(payload)[:40])
            return

        self._last_seen = self._clock()
        if name != "error":
            self._pending[name] = value
            return

        batch, self._pending = self._pending, {}
        if value == 0 and all(field in batch for field in FIELDS):
            self._latest = batch
            self._measured_at = self._last_seen
            if self._on_measurement is not None:
                self._on_measurement(self._measured_at, batch["PAPP"], batch["HCHP"], batch["HCHC"])

    def snapshot(self):
        now = self._clock()
        result = {
            "device_online": self._last_seen is not None
            and now - self._last_seen <= DEVICE_TIMEOUT_S,
            "last_seen": self._last_seen,
            "measurement": None,
        }
        if self._latest is not None:
            age = max(0, now - self._measured_at)
            result["measurement"] = {
                "apparent_power_va": self._latest["PAPP"],
                "current_a": self._latest["IINST"],
                "tariff": TARIFFS.get(self._latest["PTEC"], "unknown"),
                "peak_index_wh": self._latest["HCHP"],
                "off_peak_index_wh": self._latest["HCHC"],
                "measured_at": self._measured_at,
                "age_s": round(age, 1),
                "stale": age > MEASUREMENT_STALE_S,
            }
        return result
