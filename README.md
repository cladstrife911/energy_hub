# energy_hub

MQTT server and web page for the [esp32_openenergy](https://github.com/cladstrife911/esp32_openenergy)
electricity meter reader. A single Python application, in a single container, provides:

- an MQTT broker on port **1883**, which the ESP32 publishes to
- a web page on port **8080**, showing the latest measurement (refreshed every 2 seconds)
  and two graphs of the average power: the last 24 hours, and the full history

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
| `SENSECRAFT_TOKEN` | empty | Token required by `/api/sensecraft`. Set it before exposing that address to the internet |
| `TZ` | `Europe/Paris` | Time zone of the days in the full history, and of the date and time in `/api/sensecraft` |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`... |

## MQTT topics

The ESP32 publishes a batch every 10 seconds, under `<prefix>/TIC/`:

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

`GET /api/history` returns the average apparent power of the last 48 half-hour slots, the last one being in
progress. `average_va` is `null` for a slot without any measurement.

`GET /api/sensecraft` returns the same information for a SenseCraft HMI display, see below.

`GET /api/history/full` returns everything since the first measurement. `unit` depends on the duration:

| History | One column per |
|---|---|
| up to 30 hours | 30 minutes (`slot`) |
| up to 7 days | 3 hours (`3_hours`) |
| up to 60 days | `day` |
| up to 420 days | `week` |
| up to 5 years | `month` |
| longer | `year` |

## SenseCraft HMI display

`/api/sensecraft` can be used as an external API on the canvas of [SenseCraft HMI](https://sensecraft.seeed.cc/hmi):

```json
[{"status": "OK", "power": "2190 VA", "current": "9 A", "tariff": "HP",
  "peak_index": "47382.0 kWh", "off_peak_index": "33950.5 kWh",
  "average_24h": "640 VA", "highest_24h": "2310 VA", "date": "19/12/26", "time": "15:37",
  "power_va": 2190, "current_a": 9, "peak_index_kwh": 47382.0, "off_peak_index_kwh": 33950.5,
  "average_24h_va": 640, "highest_24h_va": 2310}]
```

`status` is `OK`, `No meter data` or `ESP32 offline`. In the last two cases the last known values are still
returned: show `date` and `time` on the display to know how old they are. Missing values are `--` (or `null`
for the plain numbers).

1. Make the address reachable from the internet if SenseCraft cannot read it on your local network. Create a
   token, then expose **only the path `/api/sensecraft`**, over HTTPS, in your reverse proxy:
   ```
   echo "SENSECRAFT_TOKEN=$(openssl rand -hex 24)" >> .env
   docker compose up -d
   ```
   Never forward port 1883 or the other paths: they have no password.
2. On the canvas, add an external API with the URL `https://<your domain>/api/sensecraft`
3. If you set a token, enter this in the headers: `{"Authorization": "Bearer <token>"}`
4. Press Test and tick the fields to display.

## Data

Averages are kept in a SQLite database in the `data` Docker volume, so they survive restarts and updates.
`docker compose down -v` deletes them. Nothing is ever deleted: expect less than
1 MB per year. The last peak and off-peak indexes of each half hour are stored too, but not displayed yet.

## Limitations

- **Keep it on your home network.** Neither the broker nor the web page asks for a password, because the
  firmware does not send MQTT credentials. Do not expose these ports to the internet.
- Averages only cover the measurements received: if the ESP32 was offline for part of a slot, that part is
  ignored.
- The latest measurement is only in memory: after a restart, it is empty until the ESP32 publishes again.
- One ESP32 is supported.

## Development

```
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m energy_hub
```
