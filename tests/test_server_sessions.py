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
sys.path.insert(0, str(ROOT / "trafficdesk"))
import server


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


class SensorModelTests(unittest.TestCase):
    def test_local_and_regional_lsa_outages_mark_signal_points(self):
        signal = server._lsa_signals()[0]
        event = {"scope": "radius", "location": signal["location"], "radius_m": 1800,
                 "observations": {"lsa_status": 0}, "lsa_impact": "nearest"}
        self.assertEqual(server._affected_lsa_signals([event]), [signal["id"]])
        event["lsa_impact"] = "all"
        self.assertGreater(len(server._affected_lsa_signals([event])), 1)
        event["observations"]["lsa_status"] = 1
        self.assertEqual(server._affected_lsa_signals([event]), [])

    def test_camera_detects_nearby_disruption_only(self):
        location = list(server.MODEL.target["coords"][0])
        workspace = {"sensors": [
            {"id": "near", "type": "Videodetektion / Kamera", "location": location,
             "edge_id": server.MODEL.target["id"], "capture_m": 150,
             "measures": ["Verkehrslage", "Störung"]},
            {"id": "far", "type": "Videodetektion / Kamera", "location": [12.0, 51.0],
             "edge_id": "elsewhere", "capture_m": 150,
             "measures": ["Verkehrslage", "Störung"]},
        ]}
        event = {"id": "test-event", "scope": "road", "location": location,
                 "edge_id": server.MODEL.target["id"], "enabled": True,
                 "start": 0, "duration": 1440,
                 "effects": {"speed_pct": -40, "capacity_pct": -50, "demand_pct": 80}}
        token = server.ACTIVE_WORKSPACE.set(workspace)
        try:
            readings = server._sensor_readings([event], 480)
        finally:
            server.ACTIVE_WORKSPACE.reset(token)
        values = {(item["sensor_id"], item["property"]): item["value"] for item in readings}
        self.assertEqual(values[("near", "Verkehrslage")], 2)
        self.assertEqual(values[("near", "Störung")], 1)
        self.assertEqual(values[("far", "Verkehrslage")], 0)
        self.assertEqual(values[("far", "Störung")], 0)
