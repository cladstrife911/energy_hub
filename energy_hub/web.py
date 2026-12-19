"""Web UI and JSON API. The MQTT broker follows the web server's lifecycle."""
from pathlib import Path

from aiohttp import web

from . import sensecraft
from .broker import create_broker
from .history import PowerHistory
from .store import MeasurementStore

# The SenseCraft editor may call the API from the browser, which first asks for permission
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Authorization"}
INDEX = Path(__file__).parent / "static" / "index.html"


def create_app(mqtt_host, mqtt_port, topic_prefix, db_path, sensecraft_token=""):
    power_history = PowerHistory(db_path)
    store = MeasurementStore(topic_prefix, on_measurement=power_history.add)

    async def index(request):
        return web.FileResponse(INDEX, headers={"Cache-Control": "no-cache"})

    async def latest(request):
        return web.json_response(store.snapshot(), headers={"Cache-Control": "no-store"})

    async def history(request):
        return web.json_response(power_history.last_24h(), headers={"Cache-Control": "no-store"})

    async def full_history(request):
        return web.json_response(power_history.full(), headers={"Cache-Control": "no-store"})

    async def sensecraft_data(request):
        headers = {**CORS, "Cache-Control": "no-store"}
        if not sensecraft.is_authorized(request.headers.get("Authorization"), sensecraft_token):
            return web.json_response({"error": "Invalid or missing token"}, status=401, headers=headers)
        data = sensecraft.build(store.snapshot(), power_history.last_24h())
        return web.json_response(data, headers=headers)

    async def sensecraft_preflight(request):
        return web.Response(status=204, headers=CORS)

    async def health(request):
        return web.json_response({"status": "ok"})

    async def run_broker(app):
        broker = create_broker(mqtt_host, mqtt_port, store)
        await broker.start()
        yield
        await broker.shutdown()
        power_history.close()

    app = web.Application()
    app.add_routes([
        web.get("/", index),
        web.get("/api/latest", latest),
        web.get("/api/history", history),
        web.get("/api/history/full", full_history),
        web.get("/api/sensecraft", sensecraft_data),
        web.options("/api/sensecraft", sensecraft_preflight),
        web.get("/healthz", health),
    ])
    app.cleanup_ctx.append(run_broker)
    return app
