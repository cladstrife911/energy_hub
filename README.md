# energy_hub

MQTT server and web page for the [esp32_openenergy](https://github.com/cladstrife911/esp32_openenergy)
electricity meter reader. A single Python application, in a single container, provides:

- an MQTT broker on port **1883**, which the ESP32 publishes to
- a web page on port **8080**, showing the latest measurement (refreshed every 2 seconds)

<img src="docs/web_ui.png" alt="Web page showing the latest measurement" width="420">

## Run with Docker

```
docker compose up -d --build
```

Then open `http://<server IP>:8080`.

To update: `git pull`, then run the same command again. Logs: `docker compose logs -f`.

## Connect the ESP32

1. Reserve a fixed IP address for the server in your router.
2. Hold the ESP32's BOOT button for 5 seconds to erase its configuration.
3. Join its `OpenEnergy-XXXXXX` WiFi network and open http://192.168.4.1
4. Enter your WiFi details, and the server's IP address as MQTT server.

## Settings

Set these in a `.env` file next to `compose.yaml`:

| Variable | Default | Description |
|---|---|---|
| `WEB_PUBLISH_PORT` | `8080` | Port of the web page on the server |
| `MQTT_TOPIC_PREFIX` | `AntoineHome` | Must match `sMqttMainTopic` in the firmware (`main/MqttSub.c`) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`... |

## MQTT topics

The ESP32 publishes a batch every 5 seconds, under `<prefix>/TIC/`:

| Topic | Value |
|---|---|
| `HCHC` | Off-peak index (Wh) |
| `HCHP` | Peak index (Wh) |
| `IINST` | Current (A) |
| `PTEC` | Tariff period: 0 = peak, 1 = off-peak, 2 = unknown |
| `PAPP` | Apparent power (VA) |
| `error` | Sent last. 0 = values are valid, 1 = no data from the meter |

## API

`GET /api/latest` returns the latest measurement as JSON. `measurement` is `null` until one is received.

## Limitations

- **Keep it on your home network.** Neither the broker nor the web page asks for a password, because the
  firmware does not send MQTT credentials. Do not expose these ports to the internet.
- Only the latest measurement is kept, in memory. It is lost when the container restarts, until the ESP32
  publishes again. There is no history.
- One ESP32 is supported.

## Development

```
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m energy_hub
```
