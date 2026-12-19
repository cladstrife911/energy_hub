import logging
import os

from aiohttp import web

from .web import create_app


def main():
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # The state machine library used by amqtt logs every transition
    logging.getLogger("transitions").setLevel(logging.WARNING)
    app = create_app(
        mqtt_host=os.environ.get("MQTT_HOST", "0.0.0.0"),
        mqtt_port=int(os.environ.get("MQTT_PORT", "1883")),
        topic_prefix=os.environ.get("MQTT_TOPIC_PREFIX", "AntoineHome"),
        db_path=os.environ.get("DB_PATH", "data/energy_hub.db"),
        sensecraft_token=os.environ.get("SENSECRAFT_TOKEN", ""),
    )
    web.run_app(
        app,
        host=os.environ.get("WEB_HOST", "0.0.0.0"),
        port=int(os.environ.get("WEB_PORT", "8080")),
        access_log=None,
    )


if __name__ == "__main__":
    main()
