"""Project-file migration and expansion of reusable event/measure templates."""

from __future__ import annotations

from copy import deepcopy
from uuid import uuid4

try:
    from .engine import MEASURE_EFFECTS
except ImportError:  # Running server.py directly from this directory.
    from engine import MEASURE_EFFECTS


MEASURE_SCOPE = {
    "Gebietsweit": "area",
    "Straßenabschnitt": "road",
    "Zufahrt vor Brücke": "road",
    "Brücke": "bridge",
    "LSA-Knotenpunkt": "lsa",
}

TRANSIT_DEFAULTS = {
    "m-transit": {"car_to_transit_pct": 3},
    "m-transit-priority": {"car_to_transit_pct": 1},
    "m-park-ride": {"car_to_transit_pct": 2},
    "m-transit-frequency": {"car_to_transit_pct": 2, "transit_capacity_pct": 20},
}

def normalize_event(source: dict) -> dict:
    item = deepcopy(source)
    if item.get("scope") not in {"area", "radius", "road", "bridge"}:
        return item  # Older event files remain loadable through the legacy model path.
    if not isinstance(item.get("placements"), list):
        placement = None
        if item["scope"] != "area" and item.get("location"):
            placement = {key: item[key] for key in ("location", "edge_id", "road_name", "bridge", "radius_m") if key in item}
            placement.update({"id": f"place-{uuid4().hex[:8]}", "enabled": True,
                              "start": item.get("start", 480), "duration": item.get("duration", 60)})
        item["placements"] = [placement] if placement else []
    for key in ("location", "edge_id", "road_name", "bridge"):
        item.pop(key, None)
    for placement in item["placements"]:
        placement.setdefault("id", f"place-{uuid4().hex[:8]}")
        placement.setdefault("enabled", True)
        placement.setdefault("start", item.get("start", 480))
        placement.setdefault("duration", item.get("duration", 60))
    return item


def normalize_measure(source: dict) -> dict:
    item = deepcopy(source)
    item["scope"] = item.get("scope") or MEASURE_SCOPE.get(item.get("placement_type"), "area")
    if not isinstance(item.get("effects"), dict):
        old = MEASURE_EFFECTS.get(item.get("id"), (0, 0, 0, 0, 0))
        item["effects"] = {key: round(value * 100, 2) for key, value in zip(
            ("demand_pct", "capacity_pct", "speed_pct", "transit_delay_pct", "bike_speed_pct"), old)}
    for key, value in TRANSIT_DEFAULTS.get(item.get("id"), {}).items():
        item["effects"].setdefault(key, value)
    if not isinstance(item.get("placements"), list):
        placement = None
        if item["scope"] != "area" and item.get("location"):
            placement = {key: item[key] for key in ("location", "edge_id", "road_name", "node_id", "radius_m") if key in item}
            placement.update({"id": f"place-{uuid4().hex[:8]}", "enabled": True})
        item["placements"] = [placement] if placement else []
    for key in ("location", "edge_id", "road_name", "node_id"):
        item.pop(key, None)
    for placement in item["placements"]:
        placement.setdefault("id", f"place-{uuid4().hex[:8]}")
        placement.setdefault("enabled", True)
    return item


def normalize_workspace(source: dict) -> dict:
    return {
        "events": [normalize_event(item) for item in source.get("events", [])],
        "measures": [normalize_measure(item) for item in source.get("measures", [])],
        "strategies": deepcopy(source.get("strategies", [])),
        "sensors": deepcopy(source.get("sensors", [])),
    }


def active_event_instances(templates: list[dict], minute: int, enabled: bool = True) -> list[dict]:
    if not enabled:
        return []
    result = []
    for template in templates:
        if not template.get("enabled", True):
            continue
        if template.get("scope") not in {"area", "radius", "road", "bridge"}:
            if int(template.get("start", 0)) <= minute < int(template.get("start", 0)) + int(template.get("duration", 0)):
                result.append(template)
            continue
        if template["scope"] == "area":
            if int(template.get("start", 0)) <= minute < int(template.get("start", 0)) + int(template.get("duration", 0)):
                result.append({**template, "template_id": template["id"]})
            continue
        for placement in template.get("placements", []):
            start = int(placement.get("start", template.get("start", 0)))
            duration = int(placement.get("duration", template.get("duration", 0)))
            if not placement.get("enabled", True) or not start <= minute < start + duration:
                continue
            label = placement.get("road_name") or f"Ort {str(placement.get('id', ''))[-4:]}"
            result.append({**template, **placement, "id": f"{template['id']}:{placement['id']}",
                           "template_id": template["id"], "placement_id": placement["id"],
                           "name": f"{template['name']} · {label}", "enabled": True,
                           "start": start, "duration": duration})
    return result


def active_measure_instances(templates: list[dict]) -> list[dict]:
    result = []
    for template in templates:
        if not template.get("enabled", True):
            continue
        if template.get("scope") == "area":
            result.append(template)
        else:
            result.extend({**template, **placement, "id": f"{template['id']}:{placement['id']}", "template_id": template["id"]}
                          for placement in template.get("placements", []) if placement.get("enabled", True))
    return result
