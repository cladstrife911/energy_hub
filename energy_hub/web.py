"""Web UI and JSON API. The MQTT broker follows the web server's lifecycle."""
from pathlib import Path

from aiohttp import web

from .broker import create_broker
from .store import MeasurementStore

INDEX = Path(__file__).parent / "static" / "index.html"


def create_app(mqtt_host, mqtt_port, topic_prefix):
    store = MeasurementStore(topic_prefix)

    async def index(request):
        return web.FileResponse(INDEX, headers={"Cache-Control": "no-cache"})

    async def latest(request):
        return web.json_response(store.snapshot(), headers={"Cache-Control": "no-store"})

    async def health(request):
        return web.json_response({"status": "ok"})

    async def run_broker(app):
        broker = create_broker(mqtt_host, mqtt_port, store)
        await broker.start()
        yield
        await broker.shutdown()

    app = web.Application()
    app.add_routes([
        web.get("/", index),
        web.get("/api/latest", latest),
        web.get("/healthz", health),
    ])
    app.cleanup_ctx.append(run_broker)
    return app
