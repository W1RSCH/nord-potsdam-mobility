import json
import os
import socket
import subprocess
import sys
import time
import unittest
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.request import HTTPCookieProcessor, Request, build_opener


ROOT = Path(__file__).resolve().parents[1]


class HostedSessionTests(unittest.TestCase):
    def test_two_visitors_have_separate_workspaces(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = {**os.environ, "TRAFFICDESK_HOST": "127.0.0.1", "TRAFFICDESK_PORT": str(port),
               "TRAFFICDESK_SESSION_WORKSPACES": "1"}
        process = subprocess.Popen([sys.executable, "-u", "server.py"], cwd=ROOT / "trafficdesk",
                                   env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        visitor_a = build_opener(HTTPCookieProcessor(CookieJar()))
        visitor_b = build_opener(HTTPCookieProcessor(CookieJar()))

        def call(opener, path, body=None):
            request = Request(f"http://127.0.0.1:{port}{path}",
                              data=None if body is None else json.dumps(body).encode("utf-8"),
                              headers={"Content-Type": "application/json"})
            with opener.open(request, timeout=10) as response:
                return json.load(response)

        try:
            for _ in range(150):
                if process.poll() is not None:
                    self.fail("Hosted server exited before becoming ready")
                try:
                    health = call(visitor_a, "/api/health")
                    break
                except OSError:
                    time.sleep(.1)
            else:
                self.fail("Hosted server did not start")
            self.assertTrue(health["session_mode"])
            self.assertEqual(call(visitor_b, "/api/workspace")["events"], [])
            call(visitor_a, "/api/events/save", {"name": "Nur in Sitzung A", "scope": "area",
                                                  "category": "Unplanbar", "effects": {}})
            self.assertEqual(len(call(visitor_a, "/api/workspace")["events"]), 1)
            self.assertEqual(call(visitor_b, "/api/workspace")["events"], [])
            self.assertEqual(len(call(visitor_a, "/api/project/export")["workspace"]["events"]), 1)
            sensor = call(visitor_a, "/api/sensors/save", {"type": "Induktionsschleife",
                      "location": [13.07, 52.43], "measures": ["Verkehrsstärke"]})["sensor"]
            readings = call(visitor_a, "/api/state?minute=480&map_case=summary")["sensor_readings"]
            self.assertTrue(any(item["sensor_id"] == sensor["id"] for item in readings))
            call(visitor_a, "/api/sensors/toggle", {"id": sensor["id"], "enabled": False})
            readings = call(visitor_a, "/api/state?minute=480&map_case=summary")["sensor_readings"]
            self.assertFalse(any(item["sensor_id"] == sensor["id"] for item in readings))
            call(visitor_a, "/api/sensors/delete", {"id": sensor["id"]})
            self.assertEqual(call(visitor_a, "/api/workspace")["sensors"], [])
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
