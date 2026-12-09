"""Local API and static web server; listen only on localhost by default."""

from __future__ import annotations

import json
import gzip
import math
import mimetypes
import os
import re
import sys
from contextvars import ContextVar
from functools import lru_cache
from http.cookies import SimpleCookie
from uuid import uuid4
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from engine import TrafficModel
from schema import active_event_instances, active_measure_instances, normalize_workspace

MEASURE_EFFECT_RANGES = {
    "demand_pct": (-90, 200), "capacity_pct": (-95, 200), "speed_pct": (-95, 100),
    "transit_delay_pct": (-90, 100), "bike_speed_pct": (-90, 100),
    "car_to_transit_pct": (0, 100), "transit_capacity_pct": (-90, 200),
}


ROOT = Path(__file__).parent
WEB = ROOT / "web"
STATE_FILE = ROOT / "data" / "workspace.json"
WORKSPACE_KEYS = ("events", "measures", "strategies", "sensors")
HOST = os.environ.get("TRAFFICDESK_HOST", "127.0.0.1")
PORT = int(os.environ.get("TRAFFICDESK_PORT", os.environ.get("PORT", "8765")))
SESSION_MODE = os.environ.get("TRAFFICDESK_SESSION_WORKSPACES") == "1"
MODEL = TrafficModel()


def load_workspace() -> dict:
    try:
        saved = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    except (OSError, json.JSONDecodeError):
        saved = {}
    return normalize_workspace({key: saved.get(key, []) if isinstance(saved.get(key), list) else [] for key in WORKSPACE_KEYS})


LOCAL_WORKSPACE = load_workspace()
ACTIVE_WORKSPACE: ContextVar[dict] = ContextVar("active_workspace", default=LOCAL_WORKSPACE)
SESSION_WORKSPACES: dict[str, dict] = {}


def current_workspace() -> dict:
    return ACTIVE_WORKSPACE.get()


def persist() -> None:
    if SESSION_MODE:
        return  # The browser retains each session project and can export a file.
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(current_workspace(), ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(STATE_FILE)


def project_document(workspace: dict, name: str = "Verkehrsmanagement-Projekt") -> dict:
    return {"format": "trafficdesk-project", "version": 1, "name": name,
            "workspace": {key: workspace.get(key, []) for key in WORKSPACE_KEYS}, "comparisons": []}


def validate_project(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Die Projektdatei muss ein JSON-Objekt enthalten.")
    if payload.get("format") not in (None, "trafficdesk-project") or payload.get("version", 1) != 1:
        raise ValueError("Nicht unterstütztes Projektdateiformat.")
    source = payload.get("workspace", payload)
    if not isinstance(source, dict):
        raise ValueError("Der Projektinhalt fehlt.")
    result = {}
    for key in WORKSPACE_KEYS:
        items = source.get(key)
        if not isinstance(items, list):
            raise ValueError(f"Der Bereich '{key}' muss eine Liste sein.")
        if len(items) > 5000 or any(not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"] for item in items):
            raise ValueError(f"Ungültige Einträge im Bereich '{key}'.")
        ids = [item["id"] for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Doppelte Kennungen im Bereich '{key}'.")
        result[key] = items
    if any(item["id"] == "TIME-001" for item in result["sensors"]):
        raise ValueError("Die Simulationsuhr ist bereits fest integriert.")
    result = normalize_workspace(result)
    for event in result["events"]:
        if not isinstance(event.get("name"), str) or (event.get("scope") not in {"area", "radius", "road", "bridge"} and not isinstance(event.get("type"), str)):
            raise ValueError("Ungültiges Ereignis in der Projektdatei.")
        if event.get("scope") in {"area", "radius", "road", "bridge"}:
            effects = event.get("effects")
            if not isinstance(effects, dict) or not isinstance(event.get("observations", {}), dict):
                raise ValueError("Ungültige Wirkungswerte in der Projektdatei.")
            if str(effects.get("lanes_closed", "0")) not in {"0", "1", "2", "all"}:
                raise ValueError("Ungültige Fahrstreifensperrung in der Projektdatei.")
            for key in ("speed_pct", "capacity_pct", "demand_pct", "transit_delay_min", "bike_flow_pct", "bike_speed_pct"):
                try:
                    if not math.isfinite(float(effects.get(key, 0))):
                        raise ValueError()
                except (TypeError, ValueError):
                    raise ValueError("Ungültige Zahlenwerte in der Projektdatei.") from None
            for placement in event.get("placements", []):
                if not isinstance(placement, dict) or _jsonable_location(placement.get("location")) is None:
                    raise ValueError("Ungültiger Ereignisort in der Projektdatei.")
    for measure in result["measures"]:
        if not isinstance(measure.get("name"), str):
            raise ValueError("Ungültige Maßnahme in der Projektdatei.")
        if measure.get("scope") not in {"area", "radius", "road", "bridge", "lsa"} or not isinstance(measure.get("effects"), dict):
            raise ValueError("Ungültiger Maßnahmenbereich in der Projektdatei.")
        for key in ("car_to_transit_pct", "transit_capacity_pct"):
            low, high = MEASURE_EFFECT_RANGES[key]
            try:
                value = float(measure["effects"].get(key, 0))
            except (TypeError, ValueError):
                raise ValueError(f"Ungültiger Wirkungswert für {key}.") from None
            if not low <= value <= high:
                raise ValueError(f"Ungültiger Wirkungswert für {key}.")
        for placement in measure.get("placements", []):
            if not isinstance(placement, dict) or _jsonable_location(placement.get("location")) is None:
                raise ValueError("Ungültiger Maßnahmenort in der Projektdatei.")
    for strategy in result["strategies"]:
        if not isinstance(strategy.get("name"), str) or not isinstance(strategy.get("measure_ids", []), list):
            raise ValueError("Ungültige Strategie in der Projektdatei.")
        if any(not isinstance(strategy.get(field, []), list) for field in ("activation_rules", "deactivation_rules")):
            raise ValueError("Ungültige Sensorregeln in der Projektdatei.")
    for sensor in result["sensors"]:
        if not isinstance(sensor.get("type"), str) or not isinstance(sensor.get("measures"), list):
            raise ValueError("Ungültiger Sensor in der Projektdatei.")
        if sensor.get("location") is not None and _jsonable_location(sensor["location"]) is None:
            raise ValueError("Ungültiger Sensorstandort in der Projektdatei.")
    return result


def _jsonable_location(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    try:
        lon, lat = float(value[0]), float(value[1])
    except (TypeError, ValueError):
        return None
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        return None
    return [lon, lat]


def _placement_at(scope: str, raw_location) -> dict:
    location = _jsonable_location(raw_location)
    if not location:
        raise ValueError("Bitte einen gültigen Kartenpunkt wählen.")
    placement = {"location": location}
    if scope == "lsa":
        nodes = [node for node in MODEL.graph if MODEL.graph.degree(node) >= 3]
        if not nodes:
            raise ValueError("Kein geeigneter LSA-Knoten im Netz gefunden.")
        node = min(nodes, key=lambda n: (MODEL.node_coords[n][0]-location[0])**2 + (MODEL.node_coords[n][1]-location[1])**2)
        placement.update({"location": list(MODEL.node_coords[node]), "node_id": str(node), "road_name": "LSA-Knotenpunkt"})
    elif scope in {"road", "bridge"}:
        candidates = [link for link in MODEL.links if link.get("bridge")] if scope == "bridge" else MODEL.links
        if not candidates:
            raise ValueError("Im Straßennetz sind keine geeigneten Abschnitte vorhanden.")
        nearest = min(candidates, key=lambda link: MODEL._distance_to(link, location[0], location[1]))
        snapped = list(MODEL._closest_point(nearest, location[0], location[1]))
        placement.update({"location": snapped, "edge_id": nearest["id"], "road_name": nearest["name"], "bridge": bool(nearest.get("bridge"))})
    return placement


def _sensor_readings(event, minute, metrics=None):
    events = event if isinstance(event, list) else ([event] if event else [])
    etypes = {e.get("type") for e in events if e.get("enabled", True) and int(e.get("start", 0)) <= minute < int(e.get("start", 0)) + int(e.get("duration", 0))}
    hour = minute / 60
    values = {"Temperatur": 8 + 5 * math.sin((hour - 6) * math.pi / 12), "Niederschlag": 0.0, "Fahrbahnzustand": 0, "Geschwindigkeit": 42.0, "speed":42.0, "Auslastung": 56.0, "occupancy":56.0, "Kapazität": 56.0, "Verkehrsstärke": 480.0, "Heartbeat": 1, "Betriebszustand": 1, "Signalstatus": 1, "Kommunikationsstatus": 1, "Fahrgastzahl": 22.0, "Verspätung": 1.0, "Lärm": 48.0, "Reisezeit": 6.0, "Reisegeschwindigkeit": 28.0, "Belegung": 52.0, "Parkdauer": 18.0, "Radverkehr": 35.0, "Fußverkehr": 60.0, "Verkehrslage": 0, "Störung": 0, "Signalzustand": 1, "Heartbeat-Anzahl": 4}
    # Event-driven readings are deterministic so a strategy can be reproduced.
    if "weather" in etypes: values.update({"Temperatur": -1.7, "Niederschlag": 1.8, "Fahrbahnzustand": 1, "Geschwindigkeit": 30.0, "speed": 30.0, "Auslastung": 72.0, "occupancy": 72.0, "Reisezeit": 8.0})
    if "congestion" in etypes: values.update({"Geschwindigkeit": 22.0, "speed":22.0, "Auslastung": 88.0, "occupancy":88.0, "Kapazität": 88.0, "Verkehrsstärke": 920.0, "Verkehrslage": 1, "Störung": 1, "Reisezeit": 11.0})
    if "bridge_closure" in etypes: values.update({"Geschwindigkeit": 14.0, "speed":14.0, "Auslastung": 96.0, "occupancy":96.0, "Kapazität": 96.0, "Verkehrsstärke": 1050.0, "Verkehrslage": 1, "Störung": 1, "Reisezeit": 14.0})
    if etypes & {"signal", "hybrid"}: values.update({"Heartbeat": 0, "Betriebszustand": 0, "Signalstatus": 0, "Signalzustand": 0, "Heartbeat-Anzahl": 0})
    if "hybrid" in etypes: values.update({"Kommunikationsstatus": 0, "Heartbeat-Anzahl": 0})
    base_values = dict(values)
    generic_events = [e for e in events if e.get("scope") in {"area", "radius", "road", "bridge"}]
    values["Uhrzeit"] = minute
    values["Radverkehr"] = metrics["bike_flow"] if metrics else MODEL._bike_metrics(minute, events)["bike_flow"]
    if metrics:
        # A representative vehicle, scaled by the same passenger demand per place as the KPI.
        base_places = 50
        base_values["Fahrgastzahl"] = round(base_places * metrics["transit_occupancy"] / 100, 1)
        base_values["Verspätung"] = metrics["transit_delay"]
    result=[]
    event_links = [(item, set() if item.get("scope") == "area" else MODEL._event_links(item)) for item in generic_events]
    for sensor in _detectors():
        if sensor.get("enabled") is False:
            continue
        location = sensor.get("location")
        relevant = []
        for item, links in event_links:
            if item.get("scope") == "area" or sensor.get("edge_id") in links:
                relevant.append(item)
                continue
            center = item.get("location")
            if not (location and center):
                continue
            dx = (float(location[0]) - float(center[0])) * 111195 * math.cos(math.radians(float(center[1])))
            dy = (float(location[1]) - float(center[1])) * 111195
            capture = float(sensor.get("capture_m", 150))
            radius = float(item.get("radius_m", 0)) if item.get("scope") == "radius" else 0
            if math.hypot(dx, dy) <= radius + capture:
                relevant.append(item)
        sensor_values = dict(base_values)
        if relevant:
            demand_factor = capacity_factor = speed_factor = 1.0
            for item in relevant:
                effect = item.get("effects", {})
                demand_factor *= max(.1, 1 + float(effect.get("demand_pct", 0)) / 100)
                capacity_factor *= max(.02, 1 + float(effect.get("capacity_pct", 0)) / 100)
                speed_factor *= max(.05, 1 + float(effect.get("speed_pct", 0)) / 100)
                lanes_closed = effect.get("lanes_closed", "0")
                if lanes_closed == "all":
                    capacity_factor *= .02
                elif str(lanes_closed).isdigit() and int(lanes_closed):
                    capacity_factor *= max(.02, 1 - int(lanes_closed) / 2)
            occupancy = min(250.0, 56.0 * demand_factor / max(capacity_factor, .01))
            speed = max(4.0, 42.0 * speed_factor * (1 - .68 * max(0, occupancy / 100 - .65)))
            traffic_state = 2 if occupancy >= 120 or speed < 15 else (1 if occupancy >= 85 else 0)
            sensor_values.update({"Geschwindigkeit": round(speed, 1), "speed": round(speed, 1),
                                  "Auslastung": round(occupancy, 1), "occupancy": round(occupancy, 1),
                                  "Kapazität": round(occupancy, 1), "Belegung": round(occupancy, 1),
                                  "Verkehrsstärke": round(min(480 * demand_factor, 480 * capacity_factor * 1.18), 1),
                                  "Reisezeit": round(6 * 42 / speed, 1), "Verkehrslage": traffic_state,
                                  "Störung": int(traffic_state == 2)})
            if metrics:
                sensor_values["Verspätung"] = float(metrics.get("transit_delay", 1))
        sensor_values["Uhrzeit"] = minute
        sensor_values["Radverkehr"] = values["Radverkehr"]
        for item in relevant:
            observations = item.get("observations", {})
            if "temperature_c" in observations:
                candidate = float(observations["temperature_c"])
                if abs(candidate - base_values["Temperatur"]) > abs(sensor_values["Temperatur"] - base_values["Temperatur"]):
                    sensor_values["Temperatur"] = candidate
            if "precipitation_mm_h" in observations: sensor_values["Niederschlag"] = max(sensor_values["Niederschlag"], float(observations["precipitation_mm_h"]))
            if "road_state" in observations: sensor_values["Fahrbahnzustand"] = max(sensor_values["Fahrbahnzustand"], int(observations["road_state"]))
            if "lsa_status" in observations:
                status = int(observations["lsa_status"])
                for key in ("Heartbeat", "Betriebszustand", "Signalstatus", "Signalzustand"): sensor_values[key] = min(sensor_values[key], status)
                sensor_values["Heartbeat-Anzahl"] = min(sensor_values["Heartbeat-Anzahl"], 4 * status)
            if "communication_status" in observations:
                status = int(observations["communication_status"])
                sensor_values["Kommunikationsstatus"] = min(sensor_values["Kommunikationsstatus"], status)
                sensor_values["Heartbeat-Anzahl"] = min(sensor_values["Heartbeat-Anzahl"], 4 * status)
        props = sensor.get("measures", [])
        for prop in props:
            key = prop if prop in sensor_values else next((k for k in sensor_values if k.casefold() == str(prop).casefold()), None)
            if not key: continue
            unit = "°C" if "Temperatur" in prop else ("km/h" if "Geschwindigkeit" in prop else ("%" if prop in {"Kapazität", "Auslastung", "Belegung"} else ("mm/h" if "Niederschlag" in prop else ("Min." if prop in {"Reisezeit", "Verspätung", "Parkdauer"} else ""))))
            result.append({"sensor_id": sensor["id"], "sensor_name": sensor.get("name", sensor.get("type", "Sensor")), "sensor_type": sensor.get("type", "Sensor"), "property": prop, "value": sensor_values[key], "unit": unit, "quality": sensor.get("quality", .8), "minute": minute, "status": "simuliert"})
    return result


def _detectors():
    return current_workspace().get("sensors", []) + [{"id":"TIME-001","type":"Uhrzeit","name":"Simulationsuhr","measures":["Uhrzeit"],"quality":1.0,"status":"simuliert"}]


def _vbb_routes(bounds):
    path=ROOT/"data"/"vbb_gtfs_routes.geojson"
    if not path.exists(): return MODEL.transit_routes
    try: features=json.loads(path.read_text(encoding="utf-8")).get("features", [])
    except (OSError,json.JSONDecodeError): return MODEL.transit_routes
    lo_lat,lo_lon=bounds[0];hi_lat,hi_lon=bounds[1];routes_by_id={}
    for f in features:
        geometry=f.get("geometry",{}); raw=geometry.get("coordinates",[]); p=f.get("properties",{})
        segments=raw if geometry.get("type")=="MultiLineString" else [raw]
        mode=str(p.get("mode", "bus")).lower(); color={"sbahn":"#e94d3d","s-bahn":"#e94d3d","regional":"#9258b5","r-bahn":"#9258b5","tram":"#d83835","bus":"#2778c8"}.get(mode,"#2778c8")
        for segment in segments:
            if not segment or not any(len(c)>=2 and lo_lon<=c[0]<=hi_lon and lo_lat<=c[1]<=hi_lat for c in segment): continue
            coords=[c[:2] for c in segment if len(c)>=2]
            key=str(p.get("route_id") or p.get("route") or p.get("route_long_name") or len(routes_by_id))
            route={"id":key,"name":p.get("route") or p.get("route_long_name") or mode,"mode":mode,"color":p.get("route_color") or color,"coordinates":coords}
            if key not in routes_by_id or len(coords)>len(routes_by_id[key]["coordinates"]): routes_by_id[key]=route
    return list(routes_by_id.values()) or MODEL.transit_routes


@lru_cache(maxsize=1)
def _lsa_signals():
    path = ROOT / "data" / "lsa_signals.json"
    try:
        source = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    nodes = set(MODEL.graph)
    return [signal for signal in source.get("signals", []) if signal.get("id") in nodes]


def _affected_lsa_signals(events):
    """OSM signal points in the simulated outage area, separate from user sensors."""
    signals = _lsa_signals()
    affected = set()
    for event in events:
        if event.get("observations", {}).get("lsa_status") != 0:
            continue
        scope, location = event.get("scope"), event.get("location")
        if scope == "area":
            affected.update(signal["id"] for signal in signals)
            continue
        if not location or len(location) != 2:
            continue
        lon, lat = map(float, location)
        lon_scale = 111320 * math.cos(math.radians(lat))
        distances = [(signal["id"], math.hypot((signal["location"][0] - lon) * lon_scale,
                                                (signal["location"][1] - lat) * 111320))
                     for signal in signals]
        if event.get("lsa_impact") == "nearest":
            if distances:
                affected.add(min(distances, key=lambda item: item[1])[0])
        else:
            radius = float(event.get("radius_m", 150 if scope != "radius" else 500))
            affected.update(signal_id for signal_id, distance in distances if distance <= radius)
    return sorted(affected)


@lru_cache(maxsize=1)
def _bootstrap_static():
    network = MODEL.geojson()
    coords = [c for feature in network["features"] for c in feature["geometry"]["coordinates"]]
    bounds = [[min(c[1] for c in coords), min(c[0] for c in coords)], [max(c[1] for c in coords), max(c[0] for c in coords)]] if coords else [[52.39, 13.00], [52.48, 13.16]]
    osm_stamp = None
    if MODEL.synthetic_network:
        source_status = "Synthetisches Demonstrationsnetz – OSM-Auszug nicht geladen"
    else:
        try:
            raw = json.loads((ROOT / "data" / "osm_nord_potsdam.json").read_text(encoding="utf-8"))
            osm_stamp = raw.get("osm3s", {}).get("timestamp_osm_base")
        except (OSError, json.JSONDecodeError):
            pass
        source_status = "OpenStreetMap-Netz, Kapazitäten und Tagesnachfrage modelliert"
    return {"network": network, "bounds": bounds, "transit_routes": _vbb_routes(bounds),
            "lsa_signals": _lsa_signals(), "target_link": MODEL.target["id"],
            "network_stats": {"links": len(MODEL.links), "nodes": MODEL.graph.number_of_nodes(), "synthetic": MODEL.synthetic_network,
                              "source_status": source_status, "osm_base": osm_stamp}}


def _rules_match(rules, logic, readings):
    if not rules: return False
    lookup={(r["sensor_id"],r["property"]):r["value"] for r in readings}
    checks=[]
    for rule in rules:
        value=lookup.get((rule.get("sensor_id"),rule.get("property")))
        if value is None: checks.append(False); continue
        target=float(rule.get("value",0)); op=rule.get("operator", ">=")
        checks.append({">":lambda:value>target, ">=":lambda:value>=target, "<":lambda:value<target, "<=":lambda:value<=target, "=":lambda:value==target, "!=":lambda:value!=target}.get(op,lambda:False)())
    return all(checks) if logic == "AND" else any(checks)


def _trigger_readings(readings, strategies):
    lookup = {(r["sensor_id"], r["property"]): r for r in readings}
    hits = []
    for strategy in strategies:
        if not strategy.get("enabled", True):
            continue
        for rule in strategy.get("activation_rules", []):
            reading = lookup.get((rule.get("sensor_id"), rule.get("property")))
            if not reading:
                continue
            try:
                value, threshold = float(reading["value"]), float(rule["value"])
            except (TypeError, ValueError, KeyError):
                continue
            op = rule.get("operator", ">=")
            passed = {">": value > threshold, ">=": value >= threshold,
                      "<": value < threshold, "<=": value <= threshold,
                      "=": value == threshold, "!=": value != threshold}.get(op, False)
            if passed:
                hits.append({**reading, "operator": op, "threshold": threshold,
                             "strategy_id": strategy["id"], "strategy_name": strategy["name"]})
    return hits


def _strategy_match(strategy, readings):
    if not strategy.get("enabled", True):
        return False
    activation = strategy.get("activation_rules", [])
    triggered = _rules_match(activation, strategy.get("activation_logic", "AND"), readings)
    if not triggered:
        return False
    return not _rules_match(strategy.get("deactivation_rules", []), strategy.get("deactivation_logic", "AND"), readings)


class Handler(BaseHTTPRequestHandler):
    server_version = "NordPotsdamTrafficDesk/0.1"

    def _activate_workspace(self):
        if not SESSION_MODE:
            return
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            pass
        morsel = cookie.get("trafficdesk_session")
        session_id = morsel.value if morsel and re.fullmatch(r"[0-9a-f]{32}", morsel.value) else None
        if session_id not in SESSION_WORKSPACES:
            session_id = uuid4().hex
            SESSION_WORKSPACES[session_id] = normalize_workspace({key: [] for key in WORKSPACE_KEYS})
            self._new_session_id = session_id
        ACTIVE_WORKSPACE.set(SESSION_WORKSPACES[session_id])

    def log_message(self, fmt, *args):
        sys.stdout.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _send_json(self, payload, status=200, filename=None):
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        compressed = len(body) > 4096 and "gzip" in self.headers.get("Accept-Encoding", "").lower()
        if compressed:
            body = gzip.compress(body, compresslevel=1)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Vary", "Accept-Encoding")
        if compressed:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if getattr(self, "_new_session_id", None):
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            self.send_header("Set-Cookie", f"trafficdesk_session={self._new_session_id}; Path=/; HttpOnly; SameSite=Lax{secure}")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size > 5_000_000:
                raise ValueError("Anfrage ist zu groß.")
            return json.loads(self.rfile.read(size).decode("utf-8")) if size else {}
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("Ungültiger JSON-Inhalt.") from exc

    def _event(self, event_id):
        return next((e for e in current_workspace()["events"] if e.get("id") == event_id), None)

    def _measure(self, measure_id):
        return next((m for m in current_workspace()["measures"] if m.get("id") == measure_id), None)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._activate_workspace()
        if parsed.path == "/api/project/export":
            self._send_json(project_document(current_workspace()), filename="verkehrsmanagement-projekt.json")
            return
        if parsed.path == "/api/bootstrap":
            self._send_json({**_bootstrap_static(), "workspace": current_workspace(), "detectors": _detectors(),
                             "events": current_workspace()["events"], "measures": current_workspace()["measures"], "strategies": current_workspace()["strategies"]})
            return
        if parsed.path == "/api/state":
            qs = parse_qs(parsed.query)
            try:
                minute = max(0, min(1439, int(qs.get("minute", ["480"])[0])))
            except ValueError:
                minute = 480
            selected_id = qs.get("event", [""])[0]
            active_events = active_event_instances(current_workspace()["events"], minute, qs.get("events", ["1"])[0] != "0")
            if selected_id: active_events = [e for e in active_events if e.get("id") == selected_id or e.get("template_id") == selected_id]
            event_metrics = MODEL._cached_metrics(minute, active_events, include_links=False) if active_events else None
            readings = _sensor_readings(active_events, minute, event_metrics)
            strategy_mode = qs.get("strategy", ["auto"])[0]
            requested_strategy = qs.get("strategy_id", [""])[0]
            matches = [item for item in current_workspace()["strategies"] if _strategy_match(item, readings)]
            matches.sort(key=lambda item: (int(item.get("priority", 5)), item.get("name", "")))
            strategy = next((item for item in current_workspace()["strategies"] if item.get("id") == requested_strategy), None)
            if not strategy and matches:
                strategy = matches[0]
            triggered = any(item.get("id") == strategy.get("id") for item in matches) if strategy else bool(matches)
            if strategy_mode == "auto":
                action_strategies = matches if not requested_strategy else ([strategy] if strategy and triggered else [])
            elif strategy_mode == "1":
                action_strategies = [strategy] if strategy else []
            else:
                action_strategies = []
            measure_lookup = {item.get("id"): item for item in current_workspace()["measures"]}
            applied_measures = {measure_id for item in action_strategies for measure_id in item.get("measure_ids", [])
                                if measure_id in measure_lookup and measure_lookup[measure_id].get("enabled", True)}
            measure_instances = active_measure_instances([measure_lookup[measure_id] for measure_id in sorted(applied_measures)])
            if strategy_mode == "auto":
                strategy_on = bool(measure_instances)
            else:
                strategy_on = strategy_mode == "1" and bool(measure_instances)
            map_case = qs.get("map_case", ["managed"])[0]
            state = MODEL.state(minute, active_events, strategy_on, map_case, measures=measure_instances)
            state["active_events"] = [{"id":e["id"],"template_id":e.get("template_id",e["id"]),"placement_id":e.get("placement_id"),"name":e["name"],"category":e.get("category", "Unplanbar")} for e in active_events]
            state["affected_lsa_signals"] = _affected_lsa_signals(active_events)
            state["sensor_readings"] = readings
            state["trigger_readings"] = _trigger_readings(readings, current_workspace()["strategies"])
            state["strategy_triggered"] = triggered
            state["active_strategies"] = [{"id": item["id"], "name": item["name"], "priority": item.get("priority", 5)} for item in matches]
            state["selected_strategy"] = {"id": strategy["id"], "name": strategy["name"]} if strategy else None
            state["applied_measures"] = [measure_lookup[measure_id]["name"] for measure_id in sorted(applied_measures) if any(m.get("id", "").startswith(measure_id + ":") or m.get("id") == measure_id for m in measure_instances)]
            if qs.get("compact_map") == ["1"]:
                state["map_metrics"] = {"links": state["map_metrics"].get("links", [])}
                for case in ("baseline", "event_only", "managed"):
                    state[case].pop("links", None)
            self._send_json(state)
            return
        if parsed.path == "/api/health":
            self._send_json({"ok": True, "network_links": len(MODEL.links), "synthetic_network": MODEL.synthetic_network,
                             "session_mode": SESSION_MODE})
            return
        if parsed.path == "/api/workspace":
            self._send_json(current_workspace())
            return
        if parsed.path.startswith("/api/"):
            self._send_json({"error": "API-Endpunkt nicht gefunden."}, 404)
            return
        self._serve_static(parsed.path)

    def _serve_static(self, request_path):
        rel = "index.html" if request_path in {"", "/"} else request_path.lstrip("/")
        target = (WEB / rel).resolve()
        if WEB.resolve() not in target.parents and target != WEB.resolve():
            self.send_error(403)
            return
        if not target.is_file():
            self.send_error(404)
            return
        data = target.read_bytes()
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix in {".js", ".css"}:
            content_type += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        parsed = urlparse(self.path)
        self._activate_workspace()
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_json({"error": str(exc)}, 400)
            return
        try:
            if parsed.path == "/api/project/import":
                imported = validate_project(body)
                current_workspace().clear()
                current_workspace().update(imported)
                persist()
                self._send_json({"ok": True, "counts": {key: len(current_workspace()[key]) for key in WORKSPACE_KEYS}})
                return
            if parsed.path == "/api/events/save":
                if not isinstance(body, dict) or not str(body.get("name", "")).strip():
                    raise ValueError("Eine Bezeichnung ist erforderlich.")
                scope = body.get("scope", "area")
                category = body.get("category", "Unplanbar")
                if scope not in {"area", "radius", "road", "bridge"} or category not in {"Planbar", "Teilweise planbar", "Unplanbar"}:
                    raise ValueError("Ungültige Kategorie oder räumliche Zuordnung.")
                effects = body.get("effects", {})
                observations = body.get("observations", {})
                if not isinstance(effects, dict) or not isinstance(observations, dict):
                    raise ValueError("Ungültige Ereigniswirkungen.")
                ranges = {"speed_pct": (-95, 100), "capacity_pct": (-95, 100), "demand_pct": (-90, 200), "transit_delay_min": (0, 30), "bike_flow_pct": (-90, 200), "bike_speed_pct": (-90, 100)}
                clean_effects = {}
                for key, (low, high) in ranges.items():
                    value = float(effects.get(key, 0))
                    if not math.isfinite(value) or not low <= value <= high:
                        raise ValueError(f"Ungültiger Wert für {key}.")
                    clean_effects[key] = value
                lanes = str(effects.get("lanes_closed", "0"))
                if lanes not in {"0", "1", "2", "all"}:
                    raise ValueError("Ungültige Fahrstreifensperrung.")
                clean_effects["lanes_closed"] = lanes
                observation_ranges = {"temperature_c": (-40, 50), "precipitation_mm_h": (0, 100), "road_state": (0, 1), "lsa_status": (0, 1), "communication_status": (0, 1)}
                clean_observations = {}
                for key, (low, high) in observation_ranges.items():
                    value = observations.get(key)
                    if value is None or value == "":
                        continue
                    number = float(value)
                    if not math.isfinite(number) or not low <= number <= high:
                        raise ValueError(f"Ungültiger Sensorwert für {key}.")
                    clean_observations[key] = number
                event_id = str(body.get("id") or f"evt-{uuid4().hex[:8]}")[:80]
                previous = next((item for item in current_workspace()["events"] if item.get("id") == event_id), None)
                event = {"id": event_id, "name": str(body["name"]).strip()[:120], "description": str(body.get("description", ""))[:500], "category": category,
                         "scope": scope, "start": max(0, min(1439, int(body.get("start", 480)))), "duration": max(5, min(1440, int(body.get("duration", 60)))),
                         "enabled": bool(body.get("enabled", True)), "effects": clean_effects, "observations": clean_observations,
                         "lsa_impact": "nearest" if body.get("lsa_impact") == "nearest" else "all",
                         "placements": previous.get("placements", []) if previous and previous.get("scope") == scope else []}
                if scope == "radius":
                    event["radius_m"] = max(100, min(10000, int(body.get("radius_m", 500))))
                old = next((i for i, x in enumerate(current_workspace()["events"]) if x.get("id") == event_id), None)
                if old is None:
                    current_workspace()["events"].append(event)
                else:
                    current_workspace()["events"][old] = event
                persist()
                self._send_json({"ok": True, "event": event})
                return
            if parsed.path == "/api/events/placements/save":
                template = self._event(body.get("event_id"))
                if not template or template.get("scope") == "area":
                    raise ValueError("Für diesen Ereignistyp ist keine Kartenplatzierung möglich.")
                placements = template.setdefault("placements", [])
                old = next((item for item in placements if item.get("id") == body.get("id")), None)
                location = body.get("location") if body.get("location") is not None else (old or {}).get("location")
                placement = _placement_at(template["scope"], location) if body.get("location") is not None or not old else dict(old)
                placement.update({"id": str(body.get("id") or f"place-{uuid4().hex[:8]}")[:80],
                                  "enabled": bool(body.get("enabled", (old or {}).get("enabled", True))),
                                  "start": max(0, min(1439, int(body.get("start", (old or {}).get("start", template["start"]))))),
                                  "duration": max(5, min(1440, int(body.get("duration", (old or {}).get("duration", template["duration"])))) )})
                if old:
                    placements[placements.index(old)] = placement
                else:
                    placements.append(placement)
                persist()
                self._send_json({"ok": True, "placement": placement})
                return
            if parsed.path == "/api/events/placements/delete":
                template = self._event(body.get("event_id"))
                if not template:
                    raise ValueError("Ereignistyp nicht gefunden.")
                template["placements"] = [item for item in template.get("placements", []) if item.get("id") != body.get("id")]
                persist()
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/events/toggle":
                template = self._event(body.get("id"))
                if not template:
                    raise ValueError("Ereignistyp nicht gefunden.")
                target = next((item for item in template.get("placements", []) if item.get("id") == body.get("placement_id")), None) if body.get("placement_id") else template
                if target is None:
                    raise ValueError("Platzierung nicht gefunden.")
                target["enabled"] = bool(body.get("enabled"))
                persist()
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/events/delete":
                current_workspace()["events"] = [x for x in current_workspace()["events"] if x.get("id") != body.get("id")]
                persist()
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/sensors/save":
                location = _jsonable_location(body.get("location"))
                if not location or not body.get("type"):
                    raise ValueError("Sensortyp und Kartenposition sind erforderlich.")
                sensor_type = str(body["type"])[:80]
                if sensor_type == "Intelligente LSA-Steuerung":
                    nodes = [n for n in MODEL.graph if MODEL.graph.degree(n) >= 3]
                    if not nodes: raise ValueError("Keine geeigneten LSA-Knoten im Netz gefunden.")
                    node = min(nodes, key=lambda n: (MODEL.node_coords[n][0]-location[0])**2 + (MODEL.node_coords[n][1]-location[1])**2)
                    location = list(MODEL.node_coords[node])
                nearest = MODEL.nearest_link(location[0], location[1])
                sensor = {"id": str(body.get("id") or f"sensor-{uuid4().hex[:8]}"), "type": sensor_type, "name": str(body.get("name") or sensor_type)[:100], "location": location, "edge_id": nearest["id"], "measures": body.get("measures", []), "enabled": True, "status": "simuliert / verfügbar", "interval_min": 5, "capture_m": 150, "quality": 0.8}
                current_workspace().setdefault("sensors", []).append(sensor); persist(); self._send_json({"ok": True, "sensor": sensor}); return
            if parsed.path in {"/api/sensors/toggle", "/api/sensors/delete"}:
                sensors = current_workspace().setdefault("sensors", [])
                sensor = next((item for item in sensors if item.get("id") == body.get("id")), None)
                if sensor is None:
                    raise ValueError("Sensor nicht gefunden.")
                if parsed.path.endswith("/delete"):
                    sensors.remove(sensor)
                else:
                    sensor["enabled"] = bool(body.get("enabled"))
                persist(); self._send_json({"ok": True}); return
            if parsed.path == "/api/measures/save":
                if not isinstance(body, dict) or not str(body.get("name", "")).strip() or not body.get("category"):
                    raise ValueError("Name und Maßnahmenkategorie sind erforderlich.")
                scope = body.get("scope", "area")
                if scope not in {"area", "radius", "road", "bridge", "lsa"}:
                    raise ValueError("Ungültiger Einsatzort für die Maßnahme.")
                raw_effects = body.get("effects", {})
                if not isinstance(raw_effects, dict):
                    raise ValueError("Ungültige Maßnahmenwirkung.")
                effects = {}
                for key, (low, high) in MEASURE_EFFECT_RANGES.items():
                    value = float(raw_effects.get(key, 0))
                    if not math.isfinite(value) or not low <= value <= high:
                        raise ValueError(f"Ungültiger Wirkungswert für {key}.")
                    effects[key] = value
                measure_id = str(body.get("id") or f"m-{uuid4().hex[:8]}")[:80]
                previous = self._measure(measure_id)
                item = {"id": measure_id, "name": str(body["name"]).strip()[:140], "category": str(body["category"])[:120],
                        "system": str(body.get("system", ""))[:120], "effect": str(body.get("effect", ""))[:500],
                        "scope": scope, "enabled": bool(body.get("enabled", True)), "effects": effects,
                        "placements": previous.get("placements", []) if previous and previous.get("scope") == scope else []}
                if scope == "radius":
                    item["radius_m"] = max(100, min(10000, int(body.get("radius_m", 300))))
                if previous and previous.get("conflict_group"):
                    item["conflict_group"] = previous["conflict_group"]
                old = next((i for i, x in enumerate(current_workspace()["measures"]) if x.get("id") == item["id"]), None)
                if old is None:
                    current_workspace()["measures"].append(item)
                else:
                    current_workspace()["measures"][old] = item
                persist()
                self._send_json({"ok": True, "measure": item})
                return
            if parsed.path == "/api/measures/placements/save":
                measure = self._measure(body.get("measure_id"))
                if not measure or measure.get("scope") == "area":
                    raise ValueError("Für diese Maßnahme ist keine Kartenplatzierung möglich.")
                placements = measure.setdefault("placements", [])
                old = next((item for item in placements if item.get("id") == body.get("id")), None)
                location = body.get("location") if body.get("location") is not None else (old or {}).get("location")
                placement = _placement_at(measure["scope"], location) if body.get("location") is not None or not old else dict(old)
                placement.update({"id": str(body.get("id") or f"place-{uuid4().hex[:8]}")[:80],
                                  "enabled": bool(body.get("enabled", (old or {}).get("enabled", True)))})
                if old:
                    placements[placements.index(old)] = placement
                else:
                    placements.append(placement)
                persist()
                self._send_json({"ok": True, "placement": placement})
                return
            if parsed.path == "/api/measures/placements/delete":
                measure = self._measure(body.get("measure_id"))
                if not measure:
                    raise ValueError("Maßnahme nicht gefunden.")
                measure["placements"] = [item for item in measure.get("placements", []) if item.get("id") != body.get("id")]
                persist()
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/measures/toggle":
                measure = self._measure(body.get("id"))
                if not measure:
                    raise ValueError("Maßnahme nicht gefunden.")
                target = next((item for item in measure.get("placements", []) if item.get("id") == body.get("placement_id")), None) if body.get("placement_id") else measure
                if target is None:
                    raise ValueError("Platzierung nicht gefunden.")
                target["enabled"] = bool(body.get("enabled"))
                persist()
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/measures/delete":
                current_workspace()["measures"] = [x for x in current_workspace()["measures"] if x.get("id") != body.get("id")]
                for strategy in current_workspace()["strategies"]:
                    strategy["measure_ids"] = [x for x in strategy.get("measure_ids", []) if x != body.get("id")]
                persist()
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/strategies/save":
                item = dict(body)
                item["id"] = str(item.get("id") or f"str-{len(current_workspace()['strategies'])+1}")[:80]
                if not item.get("name"):
                    raise ValueError("Ein Strategiename ist erforderlich.")
                item["name"] = str(item["name"])[:140]
                item["description"] = str(item.get("description", ""))[:1000]
                item["activation"] = str(item.get("activation", ""))[:500]
                item["deactivation"] = str(item.get("deactivation", ""))[:500]
                item["expected_effect"] = str(item.get("expected_effect", ""))[:500]
                item["measure_ids"] = list(dict.fromkeys(str(x) for x in item.get("measure_ids", []) if isinstance(x, str)))[:30]
                item.pop("event_types", None)
                item["priority"] = max(1, min(10, int(item.get("priority", 5))))
                item["automatic"] = bool(item.get("automatic", False))
                item["enabled"] = bool(item.get("enabled", True))
                item["activation_logic"] = "OR" if item.get("activation_logic") == "OR" else "AND"
                item["deactivation_logic"] = "OR" if item.get("deactivation_logic") == "OR" else "AND"
                known_sensors = {sensor["id"]: sensor for sensor in _detectors()}
                for key in ("activation_rules", "deactivation_rules"):
                    cleaned = []
                    for rule in item.get(key, []):
                        if not isinstance(rule, dict):
                            continue
                        sensor = known_sensors.get(str(rule.get("sensor_id", "")))
                        prop = str(rule.get("property", ""))
                        operator = str(rule.get("operator", ">="))
                        if not sensor or prop not in sensor.get("measures", []):
                            raise ValueError("Jede Strategieregel muss einen vorhandenen Sensor und einen seiner Messwerte verwenden.")
                        if operator not in {">", ">=", "<", "<=", "=", "!="}:
                            raise ValueError("Ungültiger Vergleichsoperator in einer Sensorregel.")
                        value = float(rule.get("value"))
                        cleaned.append({"sensor_id": sensor["id"], "property": prop, "operator": operator, "value": value})
                    item[key] = cleaned
                old = next((i for i, x in enumerate(current_workspace()["strategies"]) if x.get("id") == item["id"]), None)
                if old is None:
                    current_workspace()["strategies"].append(item)
                else:
                    current_workspace()["strategies"][old] = item
                persist()
                self._send_json({"ok": True, "strategy": item})
                return
            if parsed.path == "/api/strategies/delete":
                current_workspace()["strategies"] = [x for x in current_workspace()["strategies"] if x.get("id") != body.get("id")]
                for event in current_workspace()["events"]:
                    if event.get("strategy_id") == body.get("id"):
                        event.pop("strategy_id", None)
                persist()
                self._send_json({"ok": True})
                return
            self._send_json({"error": "API-Endpunkt nicht gefunden."}, 404)
        except (ValueError, TypeError) as exc:
            self._send_json({"error": str(exc)}, 400)


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Nord-Potsdam Verkehrsmanagement läuft unter http://{HOST}:{PORT}")
    print(f"Netz: {len(MODEL.links)} gerichtete Links; synthetisches Netz: {MODEL.synthetic_network}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer beendet.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
