"""Start the real application and talk to it like the ESP32 does."""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import paho.mqtt.client as mqtt
import pytest


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=2) as response:
        return response.read().decode()


def wait_until(check, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            result = check()
            if result:
                return result
        except OSError:
            pass
        time.sleep(0.05)
    raise AssertionError("timeout")


@pytest.fixture
def hub(tmp_path):
    mqtt_port, web_port = free_port(), free_port()
    env = {**os.environ, "MQTT_HOST": "127.0.0.1", "WEB_HOST": "127.0.0.1",
           "MQTT_PORT": str(mqtt_port), "WEB_PORT": str(web_port), "MQTT_TOPIC_PREFIX": "AntoineHome",
           "DB_PATH": str(tmp_path / "hub.db"), "SENSECRAFT_TOKEN": "secret"}
    process = subprocess.Popen([sys.executable, "-m", "energy_hub"], env=env)
    try:
        wait_until(lambda: get(web_port, "/healthz"))
        yield mqtt_port, web_port, process
    finally:
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
                raise


def connect(port):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="esp32_client")
    client.connect("127.0.0.1", port, keepalive=120)
    client.loop_start()
    wait_until(client.is_connected)
    return client


def publish(client, power):
    for name, value in (("HCHC", 111000), ("HCHP", 222000), ("IINST", 3),
                        ("PTEC", 0), ("PAPP", power), ("error", 0)):
        client.publish(f"AntoineHome/TIC/{name}", str(value), qos=0)


def wait_power(web_port, power):
    def check():
        m = json.loads(get(web_port, "/api/latest"))["measurement"]
        return m if m and m["apparent_power_va"] == power else None
    return wait_until(check)


def test_measurement_reaches_api(hub):
    mqtt_port, web_port, process = hub
    assert "Energy Hub" in get(web_port, "/")
    client = connect(mqtt_port)
    publish(client, 640)
    measurement = wait_power(web_port, 640)
    assert measurement["tariff"] == "peak"
    assert measurement["peak_index_wh"] == 222000
    slots = json.loads(get(web_port, "/api/history"))["slots"]
    assert [s["average_va"] for s in slots if s["samples"]] == [640]
    client.disconnect()
    client.loop_stop()


def test_reconnect_after_lost_connection(hub):
    """After a WiFi cut the ESP32 comes back while its old connection is still open."""
    mqtt_port, web_port, _ = hub
    old = connect(mqtt_port)
    publish(old, 100)
    wait_power(web_port, 100)
    old.loop_stop()  # the socket stays open but nobody answers any more
    new = connect(mqtt_port)
    publish(new, 200)
    wait_power(web_port, 200)
    new.disconnect()
    new.loop_stop()


def test_clean_stop_with_connected_client(hub):
    mqtt_port, _, process = hub
    client = connect(mqtt_port)
    process.send_signal(signal.SIGTERM)
    assert process.wait(8) == 0
    client.loop_stop()


def test_sensecraft_api(hub):
    _, web_port, _ = hub
    url = f"http://127.0.0.1:{web_port}/api/sensecraft"
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=2)
        assert error.value.code == 401
    request = urllib.request.Request(url, headers={"Authorization": "Bearer secret"})
    with urllib.request.urlopen(request, timeout=2) as response:
        assert response.headers["Access-Control-Allow-Origin"] == "*"
        assert json.load(response)[0]["status"] == "ESP32 offline"
    preflight = urllib.request.Request(url, method="OPTIONS")
    with urllib.request.urlopen(preflight, timeout=2) as response:
        assert response.headers["Access-Control-Allow-Headers"] == "Authorization"
