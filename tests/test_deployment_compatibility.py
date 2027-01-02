import asyncio
import errno
import importlib
import importlib.util
import logging
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi import FastAPI
from requests_cache import CachedSession


class DeploymentTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        directory = cls.enterClassContext(TemporaryDirectory())
        root = Path(directory)
        cls.enterClassContext(patch.dict(os.environ, {
            "DECO_HOST": "", "DECO_PASSWORD": "", "ENABLE_TERMINAL_CMDS": "false",
            "HA_URL": "http://ha.test", "PIHOLE_URL": "",
        }))
        cls.enterClassContext(patch("dotenv.load_dotenv"))
        cls.config = importlib.import_module("config")
        for name, path in (
            ("PROJECT_ROOT", root), ("DATA_ROOT", root / "data"), ("NOTICE_PATH", root / "notices.jsonl"),
        ):
            cls.enterClassContext(patch.object(cls.config, name, path))
        with patch("requests_cache.CachedSession", return_value=CachedSession(backend="memory")):
            cls.temperature = importlib.import_module("services.temperature_service")
        cls.api = importlib.import_module("api.esp_api")

    async def test_firmware_payloads_use_canonical_ids(self):
        service = self.temperature
        cards = {name: Mock() for name in ("kitchen", "living-room")}
        storage = Mock()
        app = FastAPI()
        app.include_router(self.api.create_esp_router(service.update_temperature))
        with patch.object(service, "SENSORS", cards), patch.object(service, "STORAGEMANAGER", storage):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/api/readings", json={
                    "readings": {"  Kitchen ": 71, "KITCHEN": 72, " Living Room ": 73,
                                 "Bedroom": 74, "Unknown": 75},
                })
                self.assertEqual(response.json()["count"], 3)
                self.assertEqual(response.json()["readings"][0], ["Kitchen", 71.0])
                self.assertTrue(response.json()["ack"])
                response = await client.post("/api/readings", json={"sensor": "kitchen", "temperature_f": 76})
                self.assertEqual(response.json()["count"], 1)

        self.assertEqual([call.args for call in storage.add_sensor_readings.call_args_list], [
            ("kitchen", 71.0), ("kitchen", 72.0), ("living-room", 73.0), ("kitchen", 76.0),
        ])
        self.assertEqual(cards["kitchen"].update.call_count, 3)
        cards["living-room"].update.assert_called_once_with(73.0)

    async def test_pihole_api_base_is_configurable(self):
        for configured, expected in (
            ("", "http://pi.hole/api/stats/summary"),
            (" http://127.0.0.1/// ", "http://127.0.0.1/api/stats/summary"),
            ("http://example.test/custom/api/", "http://example.test/custom/api/stats/summary"),
        ):
            with self.subTest(configured=configured), patch.dict(os.environ, {"PIHOLE_URL": configured}):
                spec = importlib.util.spec_from_file_location("test_config", self.config.__file__)
                config = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(config)
                try:
                    request = config.PIHOLE_CLIENT.build_request("GET", "/stats/summary")
                    self.assertEqual(str(request.url), expected)
                finally:
                    await config.PIHOLE_CLIENT.aclose()
                    await config.HA_CLIENT.aclose()

    async def test_i2c_uses_configured_bus_and_address(self):
        service = self.temperature
        source = {"type": "i2c", "driver": "bmp280", "bus": 3, "address": "0x77"}
        reader = Mock()
        io_bound = AsyncMock(return_value=70)
        with patch.object(service, "i2c_available", side_effect=[False, True]) as available, \
                patch.dict(service.I2C_READERS, {"bmp280": reader}), patch.object(service.run, "io_bound", io_bound):
            with self.assertRaises(FileNotFoundError):
                await service.read_local_temperature("probe", source)
            self.assertEqual(await service.read_local_temperature("probe", source), 70)
        self.assertEqual([call.args for call in available.call_args_list], [(3,), (3,)])
        io_bound.assert_awaited_once_with(reader, 3, 0x77)

    async def test_i2c_retries_each_sensor_without_repeated_warnings(self):
        service = self.temperature
        sensors = [
            {"id": name, "source": {"type": "i2c", "bus": 3, "address": "0x77"}, "interval_seconds": 2}
            for name in ("probe", "other")
        ]
        sensors += [
            {"id": "remote", "source": {"type": "remote"}},
            {"id": "disabled", "enabled": False, "source": {"type": "i2c"}},
        ]
        outcomes = iter([
            [OSError(121, "Remote I/O error"), 70],
            [OSError(121, "Remote I/O error"), 70],
            [PermissionError(errno.EACCES, "Permission denied"), 70],
            [FileNotFoundError(errno.ENOENT, "Bus missing"), 70],
            [72, 70],
        ])
        pair = iter(())
        now = 0

        async def read(sensor_id, _):
            nonlocal pair
            self.assertIn(sensor_id, ("probe", "other"))
            if sensor_id == "probe":
                pair = iter(next(outcomes))
            result = next(pair)
            if isinstance(result, OSError):
                raise result
            return result

        async def tick(_):
            nonlocal now
            now += 1
            if now == 9:
                raise asyncio.CancelledError

        updates = Mock()
        notices = Mock()
        with patch.multiple(service, SENSOR_SETTINGS=sensors, update_temperature=updates,
                            read_local_temperature=read, time=SimpleNamespace(monotonic=lambda: now),
                            asyncio=SimpleNamespace(sleep=tick), NOTIFICATIONMANAGER=notices), \
                self.assertLogs(service.LOGGER, level=logging.INFO) as logs:
            with self.assertRaises(asyncio.CancelledError):
                await service.local_temperature_loop()

        self.assertEqual(updates.call_count, 6)
        updates.assert_any_call("probe", 72)
        log = "\n".join(logs.output)
        self.assertEqual(log.count("communication failure"), 1)
        self.assertEqual(log.count("permission denied"), 1)
        self.assertEqual(log.count("bus or device unavailable"), 1)
        self.assertIn("I2C sensor probe recovered", log)
        notices.add_notification.assert_called_once()

    async def test_legacy_diagnostics_preserve_404(self):
        app = FastAPI()
        app.add_middleware(self.api.LegacyRequestLogger)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with self.assertLogs(self.config.LOGGER, level=logging.WARNING) as logs:
                for _ in range(2):
                    response = await client.get("/api/events/snapshot?cursor=private",
                                                headers={"User-Agent": "fixture browser", "Sec-Fetch-Site": "same-origin"})
                    self.assertEqual(response.status_code, 404)
        self.assertEqual(len(logs.output), 1)
        self.assertIn("fixture browser", logs.output[0])
        self.assertNotIn("private", logs.output[0])
