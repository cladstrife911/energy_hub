"""Embedded MQTT broker."""
from amqtt.broker import Broker
from amqtt.plugins.base import BasePlugin


class MeasurementPlugin(BasePlugin):
    """Give every message accepted by the broker to the measurement store."""

    store = None

    async def on_broker_message_broadcast(self, *, client_id, message):
        if self.store is not None:
            self.store.handle_message(message.topic, message.data)


def create_broker(host, port, store):
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": f"{host}:{port}", "max_connections": 50}},
        "plugins": {
            # The ESP32 firmware does not send any credentials
            "amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
            f"{__name__}.MeasurementPlugin": {},
        },
    })
    broker.plugins_manager.get_plugin("MeasurementPlugin").store = store
    return broker
