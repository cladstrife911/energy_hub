"""Flat JSON for the "External API" element of SenseCraft HMI (sensecraft.seeed.cc/hmi).

The user ticks the fields to show on the canvas, so each one is ready to display.
The "_va", "_a" and "_kwh" fields are the same values as plain numbers.
"""
import hmac
import time

TARIFFS = {"peak": "HP", "off_peak": "HC"}
NONE = "--"


def build(snapshot, history):
    m = snapshot["measurement"]
    if not snapshot["device_online"]:
        status = "ESP32 offline"
    elif m is None or m["stale"]:
        status = "No meter data"
    else:
        status = "OK"

    slots = [s for s in history["slots"] if s["average_va"] is not None]
    samples = sum(s["samples"] for s in slots)
    average = round(sum(s["average_va"] * s["samples"] for s in slots) / samples) if slots else None
    highest = max(slots, key=lambda s: s["average_va"])["average_va"] if slots else None

    power = m and m["apparent_power_va"]
    current = m and m["current_a"]
    peak = m and round(m["peak_index_wh"] / 1000, 1)
    off_peak = m and round(m["off_peak_index_wh"] / 1000, 1)
    measured = m and time.localtime(m["measured_at"])

    def text(value, unit):
        return NONE if value is None else f"{value} {unit}"

    return [{
        "status": status,
        "power": text(power, "VA"),
        "current": text(current, "A"),
        "tariff": TARIFFS.get(m["tariff"], NONE) if m else NONE,
        "peak_index": text(peak, "kWh"),
        "off_peak_index": text(off_peak, "kWh"),
        "average_24h": text(average, "VA"),
        "highest_24h": text(highest, "VA"),
        "date": time.strftime("%d/%m/%y", measured) if measured else NONE,
        "time": time.strftime("%H:%M", measured) if measured else NONE,
        "power_va": power,
        "current_a": current,
        "peak_index_kwh": peak,
        "off_peak_index_kwh": off_peak,
        "average_24h_va": average,
        "highest_24h_va": highest,
    }]


def is_authorized(header, token):
    """Without a configured token, everybody on the network can read."""
    return not token or hmac.compare_digest((header or "").encode(), f"Bearer {token}".encode())
