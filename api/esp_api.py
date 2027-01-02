from functools import lru_cache

from imports import json, APIRouter
from api.validation import parse_readings
from config import LOGGER
from starlette.datastructures import Headers


class LegacyRequestLogger:
    paths = {
        "/api/events/snapshot",
        "/api/smarthome/plug",
        "/api/firmware/xiao/manifest",
    }

    def __init__(self, app):
        self.app = app

    @staticmethod
    @lru_cache(maxsize=128)
    def _log_request(method, path, client, user_agent, fetch_site, has_referer):
        LOGGER.warning(
            "Legacy API request %s %s from %s; user-agent=%r fetch-site=%r referer-present=%s",
            method, path, client, user_agent, fetch_site, has_referer,
        )

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] in self.paths:
            headers = Headers(scope=scope)
            client = scope.get("client")
            # Capture enough to identify the caller without logging credentials or query strings.
            self._log_request(
                scope["method"], scope["path"], client[0] if client else "unknown",
                headers.get("user-agent", "")[:200], headers.get("sec-fetch-site", "")[:20],
                "referer" in headers,
            )
        await self.app(scope, receive, send)


def create_esp_router(update_temperature):
    router = APIRouter(prefix='/api')

    @router.post('/readings')
    async def receive_readings(payload:dict):

        try:
            timestamp, readings = parse_readings(payload)
        except ValueError as error:
            return {'ack': False, 'error': str(error)}

        updated = 0
        # Update the card item
        for sensor_name, temperature in readings:
            if update_temperature(sensor_name, temperature):
                updated += 1
        
        return {
            'ack': True,
            'status': 'validated',
            'timestamp': timestamp,
            'readings': readings,
            'count': updated
        }

    return router

def process_readings(payload:dict):
    print('\n========== ESP32 READING ==========')
    print(json.dumps(payload, indent=4, default=str))
    print('===================================\n', flush=True)
