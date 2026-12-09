"""Lightweight, transparent link-based simulation for the Nord-Potsdam demo."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np


DATA_DIR = Path(__file__).parent / "data"
OSM_FILE = DATA_DIR / "osm_nord_potsdam.json"

ROAD_CAPACITY = {
    "motorway": 1800, "trunk": 1700, "primary": 1450,
    "secondary": 1200, "tertiary": 900, "unclassified": 650,
    "residential": 550, "living_street": 250,
}
ROAD_SPEED = {
    "motorway": 100, "trunk": 70, "primary": 50,
    "secondary": 50, "tertiary": 40, "unclassified": 35,
    "residential": 30, "living_street": 15,
}

EVENT_TEMPLATES = [
    {"id": "evt-snow", "name": "Frost, Schnee und Eisglätte in Nord-Potsdam", "type": "weather", "category": "Unplanbar · Umwelt/Wetter", "cause": "Gebietsweite synthetische Wetterlage: Frost, Niederschlag und glatte Fahrbahn", "start": 390, "duration": 300, "enabled": True, "strategy_id": "str-winter", "color": "#60a5fa"},
    {"id": "evt-jam", "name": "Spontane Staubildung", "type": "congestion", "category": "Unplanbar · Verkehrsereignis", "cause": "Synthetische Nachfrageüberschreitung auf einem stark belasteten Abschnitt", "start": 465, "duration": 100, "enabled": True, "strategy_id": "str-corridor", "color": "#fb923c"},
    {"id": "evt-lsa", "name": "Ausfall einer LSA", "type": "signal", "category": "Unplanbar · technische Störung", "cause": "Synthetischer Ausfall des Signalstatus / Heartbeats", "start": 630, "duration": 75, "enabled": True, "strategy_id": "str-signal", "color": "#f87171"},
    {"id": "evt-hybrid", "name": "Regionaler Kommunikationsausfall", "type": "hybrid", "category": "Unplanbar · cyber-physischer Simulationsfall", "cause": "Defensiver Simulationszustand mit mehreren LSA- und Kommunikationsausfällen", "start": 720, "duration": 120, "enabled": True, "strategy_id": "str-resilience", "color": "#c084fc"},
    {"id": "evt-bridge", "name": "Brückensperre", "type": "bridge_closure", "category": "Unplanbar · Infrastrukturstörung", "cause": "Synthetische Vollsperrung eines OSM-Brückenabschnitts", "start": 540, "duration": 120, "enabled": True, "strategy_id": "str-corridor", "color": "#f472b6"},
]

MEASURE_TEMPLATES = [
    {"id": "m-winter", "name": "Winterdienst auf Hauptkorridoren priorisieren", "category": "Leistungsfähigkeit erhöhen", "system": "Winterdienst / Betriebsführung", "effect": "Mindert die modellierte Kapazitäts- und Geschwindigkeitsreduktion bei Glätte.", "event_types": ["weather"], "enabled": True, "conflict_group": "road-speed"},
    {"id": "m-weather-info", "name": "Warnung und ÖPNV-Information ausgeben", "category": "Verkehrsmittelwahl beeinflussen", "system": "Verkehrs- und Fahrgastinformation", "effect": "Senkt Nachfrage auf betroffenen Abschnitten geringfügig; bildet keine reale Fahrgastreaktion ab.", "event_types": ["weather"], "enabled": True, "conflict_group": "information"},
    {"id": "m-route", "name": "Alternativroute empfehlen", "category": "Routenwahl beeinflussen", "system": "Navigations- und Wegweisungssysteme", "effect": "Verlagert einen Teil der Zuflüsse; Alternativkorridore werden auf Mehrbelastung geprüft.", "event_types": ["congestion", "signal", "hybrid"], "enabled": True, "conflict_group": "routing"},
    {"id": "m-manual", "name": "Manuelle Verkehrsregelung vorbereiten", "category": "Leistungsfähigkeit erhöhen", "system": "Betriebspersonal / Einsatzleitung", "effect": "Reduziert im Modell die Kapazitätsminderung einer einzelnen Signalanlage.", "event_types": ["signal", "hybrid"], "enabled": True, "conflict_group": "junction-control"},
    {"id": "m-transit", "name": "ÖPNV-Korridor priorisieren und informieren", "category": "Verlagerung / ÖPNV-Bevorrechtigung", "system": "ÖPNV-Betrieb / Fahrgastinformation", "effect": "Reduziert die synthetische Angebotsbeeinträchtigung; keine Fahrgastzahlen vorhanden.", "event_types": ["weather", "signal", "hybrid"], "enabled": True, "conflict_group": "transit"},
    {"id": "m-flow", "name": "Zufluss vor betroffenen Knoten begrenzen", "category": "Zufluss reduzieren", "system": "LSA / Zufahrtsmanagement", "effect": "Dämpft die Zuflüsse und modellierte Rückstaubildung vor dem Engpass.", "event_types": ["congestion", "signal", "hybrid"], "enabled": True, "conflict_group": "junction-control"},
    {"id": "m-bridge-detour", "name": "Brückenumleitung und Vorwegweisung", "category": "Baustellen- und Ereignismanagement", "system": "Wegweisung / Navigation", "effect": "Verweist Verkehr vor der Brücke auf eine Ausweichroute.", "event_types": ["bridge_closure"], "enabled": True, "conflict_group": "routing", "placement_type": "Zufahrt vor Brücke"},
    {"id": "m-lsa-adaptive", "name": "Intelligente LSA-Steuerung", "category": "Verkehrssteuerung", "system": "LSA-Steuergerät", "effect": "Priorisiert verträgliche Signalprogramme am betroffenen Knoten.", "event_types": ["congestion", "signal", "bridge_closure"], "enabled": True, "conflict_group": "junction-control", "placement_type": "LSA-Knotenpunkt"},
    {"id": "m-crisis-info", "name": "Lageinformation und Krisenkommunikation", "category": "Krisenmanagement / Information", "system": "Verkehrsmanagementzentrale", "effect": "Veröffentlicht Lage und sichere Alternativen; keine reale Kommunikation wird ausgelöst.", "event_types": ["signal", "hybrid", "bridge_closure"], "enabled": True, "conflict_group": "information", "placement_type": "Gebietsweit"},
]

# Measures selected from the supplied VM-Ü2 presentation (slides 3, 4, 6, 8, 13).
MEASURE_TEMPLATES.extend([
    {"id":"m-speed-winter","name":"Tempolimit bei Glätte","category":"Sicherer Straßenbetrieb","system":"Verkehrszeichen / Information","effect":"Senkt das Zieltempo bei Frost um 12 %.","event_types":["weather"],"enabled":True,"placement_type":"Gebietsweit"},
    {"id":"m-lsa-peak","name":"Freigabezeiten an Lastrichtung anpassen","category":"Knotensteuerung","system":"LSA","effect":"Erhöht die nutzbare Knotenleistung in den Pendlerzeiten.","event_types":["congestion"],"enabled":True,"placement_type":"LSA-Knotenpunkt"},
    {"id":"m-transit-priority","name":"ÖPNV-Bevorrechtigung an LSA","category":"ÖPNV-Betrieb","system":"LSA / Bus","effect":"Senkt modellierte ÖPNV-Verspätung; geringe Kfz-Kapazitätswirkung.","event_types":["congestion","signal","hybrid"],"enabled":True,"placement_type":"LSA-Knotenpunkt"},
    {"id":"m-no-parking","name":"Temporäres Halteverbot auf Ausweichroute","category":"Brücken- und Umleitungsmanagement","system":"Verkehrszeichen","effect":"Erhöht die Kapazität einer Ausweichstrecke.","event_types":["bridge_closure"],"enabled":True,"placement_type":"Straßenabschnitt"},
    {"id":"m-truck-diversion","name":"Lkw-Durchfahrtsverbot und großräumige Umleitung","category":"Brücken- und Umleitungsmanagement","system":"Wegweisung / Verkehrszeichen","effect":"Verringert den Schwerverkehrszufluss im Sperrgebiet.","event_types":["bridge_closure"],"enabled":True,"placement_type":"Gebietsweit"},
    {"id":"m-gate","name":"Pförtnerampel zur Zuflussdosierung","category":"Zuflusssteuerung","system":"LSA","effect":"Dämpft die Nachfrage vor dem Engpass.","event_types":["bridge_closure","congestion"],"enabled":True,"placement_type":"LSA-Knotenpunkt"},
    {"id":"m-park-ride","name":"P+R-Angebot und Schienenverkehr stärken","category":"Verkehrsmittelwahl","system":"P+R / Schienenverkehr","effect":"Verlagert einen kleinen Teil der Kfz-Nachfrage zum ÖPNV.","event_types":["bridge_closure","congestion"],"enabled":True,"placement_type":"Gebietsweit"},
    {"id":"m-transit-frequency","name":"ÖPNV-Takt verdichten und Linien anpassen","category":"ÖPNV-Betrieb","system":"Bus / Tram / Bahn","effect":"Senkt die Angebotsverspätung im betroffenen Gebiet.","event_types":["bridge_closure","weather","hybrid"],"enabled":True,"placement_type":"Gebietsweit"},
    {"id":"m-safe-signal","name":"LSA in sicheren Betriebszustand schalten","category":"Störungsmanagement","system":"LSA-Steuergerät","effect":"Erhält einen Teil der Knotenleistung bei einer Störung.","event_types":["signal","hybrid"],"enabled":True,"placement_type":"LSA-Knotenpunkt"},
    {"id":"m-road-warning","name":"Verkehrsteilnehmer über Störung informieren","category":"Information und Warnung","system":"Verkehrsinformation","effect":"Verringert den Zufluss zu betroffenen Abschnitten geringfügig.","event_types":["bridge_closure","signal","hybrid","congestion"],"enabled":True,"placement_type":"Gebietsweit"},
])

MEASURE_EFFECTS = {
    "m-winter": (.0,.19,.16,.0,.08), "m-weather-info": (-.03,.0,.0,-.04,.0),
    "m-route": (-.10,.0,.0,.0,.0), "m-manual": (.0,.14,.08,.0,.0),
    "m-transit": (.0,.0,.0,-.16,.0), "m-flow": (-.08,.04,.0,.0,.0),
    "m-bridge-detour": (-.16,.0,.0,.0,.0), "m-lsa-adaptive": (.0,.13,.06,-.07,.0),
    "m-crisis-info": (-.03,.0,.0,.0,.0), "m-speed-winter": (.0,.0,-.12,.0,-.08),
    "m-lsa-peak": (.0,.11,.04,.0,.0), "m-transit-priority": (.0,-.02,.0,-.24,.0),
    "m-no-parking": (.0,.08,.0,.0,.0), "m-truck-diversion": (-.07,.0,.0,.0,.0),
    "m-gate": (-.10,.04,.0,.0,.0), "m-park-ride": (-.05,.0,.0,-.05,.02),
    "m-transit-frequency": (.0,.0,.0,-.22,.0), "m-safe-signal": (.0,.16,.08,.0,.0),
    "m-road-warning": (-.04,.0,.0,.0,.0),
}

STRATEGY_TEMPLATES = [
    {"id": "str-winter", "name": "Winterlage Nord", "description": "Glättemeldung mit unabhängigen Wetterindikatoren abgleichen, Winterdienst und sichere ÖPNV-Information priorisieren.", "event_types": ["weather"], "measure_ids": ["m-winter", "m-weather-info", "m-transit"], "priority": 1, "automatic": True, "activation": "Temperatur ≤ 0 °C und Niederschlag plus Fahrbahnzustand Eis; mindestens zwei aufeinanderfolgende Messungen.", "deactivation": "Fahrbahnzustand frei oder Ereignisende.", "activation_logic": "AND", "activation_rules": [{"sensor_id":"MET-001","property":"Temperatur","operator":"<=","value":0},{"sensor_id":"MET-001","property":"Niederschlag","operator":">","value":0}], "deactivation_logic": "OR", "deactivation_rules": [{"sensor_id":"MET-001","property":"Fahrbahnzustand","operator":"=","value":0},{"sensor_id":"MET-001","property":"Temperatur","operator":">","value":3}], "expected_effect": "Geringere modellierte Geschwindigkeits- und Kapazitätsminderung."},
    {"id": "str-corridor", "name": "Stau am strategischen Korridor", "description": "Anhaltende Geschwindigkeitsminderung bei hoher Auslastung prüfen und Zufluss/Routenwahl koordinieren.", "event_types": ["congestion", "bridge_closure"], "measure_ids": ["m-route", "m-flow", "m-bridge-detour", "m-lsa-adaptive"], "priority": 2, "automatic": True, "activation": "Geschwindigkeit < 25 km/h und Auslastung ≥ 85 % in mindestens drei Messintervallen.", "deactivation": "Geschwindigkeit stabil über 35 km/h oder Ereignisende.", "activation_logic": "AND", "activation_rules": [{"sensor_id":"DET-001","property":"speed","operator":"<","value":25},{"sensor_id":"DET-001","property":"occupancy","operator":">=","value":85}], "deactivation_logic": "OR", "deactivation_rules": [{"sensor_id":"DET-001","property":"speed","operator":">","value":35}], "expected_effect": "Weniger Rückstau auf dem Engpass, mögliche Mehrbelastung der Alternativroute."},
    {"id": "str-signal", "name": "Einzelner LSA-Ausfall", "description": "Betriebsstatus plausibilisieren, manuelle Regelung und ÖPNV-Information vorbereiten.", "event_types": ["signal"], "measure_ids": ["m-manual", "m-transit", "m-flow", "m-lsa-adaptive"], "priority": 3, "automatic": True, "activation": "Fehlender Heartbeat über zwei Intervalle und plausible Verkehrswirkung.", "deactivation": "LSA-Heartbeat stabil oder Ereignisende.", "activation_logic": "AND", "activation_rules": [{"sensor_id":"LSA-001","property":"Heartbeat","operator":"=","value":0}], "deactivation_logic": "OR", "deactivation_rules": [{"sensor_id":"LSA-001","property":"Heartbeat","operator":">","value":0}], "expected_effect": "Begrenzte Minderung der modellierten Knotenleistungsfähigkeit."},
    {"id": "str-resilience", "name": "Regionaler Netzausfall · Verdachtslage", "description": "Mehrere gleichzeitige Kommunikations- und LSA-Ausfälle als Anomalie behandeln; Lage verifizieren und sichere Betriebsverfahren koordinieren.", "event_types": ["hybrid"], "measure_ids": ["m-route", "m-manual", "m-transit", "m-flow", "m-crisis-info"], "priority": 4, "automatic": False, "activation": "Mindestens zwei LSA-Heartbeats fehlen und unabhängige Kommunikationsüberwachung meldet Ausfall; als Verdacht anzeigen.", "deactivation": "Kommunikation und LSA-Status wieder stabil oder manuelle Aufhebung.", "activation_logic": "AND", "activation_rules": [{"sensor_id":"LSA-001","property":"Heartbeat","operator":"=","value":0},{"sensor_id":"NET-001","property":"Kommunikationsstatus","operator":"=","value":0}], "deactivation_logic": "OR", "deactivation_rules": [{"sensor_id":"LSA-001","property":"Heartbeat","operator":">","value":0},{"sensor_id":"NET-001","property":"Kommunikationsstatus","operator":">","value":0}], "expected_effect": "Kaskaden und ÖPNV-Angebotsbeeinträchtigung werden begrenzt; ein Angriff wird damit nicht bewiesen."},
]
STRATEGY_TEMPLATES.append({"id":"str-morning-peak","name":"Morgendliche Pendlerwelle","description":"Zeitgesteuerte Knotensteuerung zwischen 06:00 und 09:00 Uhr (Präsentation Folie 7–8).","event_types":[],"measure_ids":["m-lsa-peak","m-transit-priority"],"priority":5,"automatic":True,"enabled":True,"activation_logic":"AND","activation_rules":[{"sensor_id":"TIME-001","property":"Uhrzeit","operator":">=","value":360},{"sensor_id":"TIME-001","property":"Uhrzeit","operator":"<=","value":540}],"deactivation_logic":"OR","deactivation_rules":[{"sensor_id":"TIME-001","property":"Uhrzeit","operator":">","value":540}],"expected_effect":"Mehr Knotenleistung in Lastrichtung und geringere ÖPNV-Verspätung."})


def _num(value: Any, default: float) -> float:
    try:
        return float(str(value).split(";")[0].strip().replace(" km/h", ""))
    except (TypeError, ValueError):
        return default


def _length_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = a[1], a[0]
    lat2, lon2 = b[1], b[0]
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return max(0.01, 2 * r * math.asin(math.sqrt(h)))


def _fallback_roads() -> list[dict[str, Any]]:
    """Keep the interface usable if the OSM extract is unavailable."""
    corridors = [
        ("Berliner Straße", "primary", [(13.061, 52.412), (13.066, 52.421), (13.071, 52.431), (13.078, 52.440), (13.087, 52.448)]),
        ("Nedlitzer Straße", "primary", [(13.064, 52.423), (13.058, 52.431), (13.052, 52.440), (13.047, 52.449), (13.043, 52.458)]),
        ("Potsdamer Straße", "secondary", [(13.079, 52.439), (13.092, 52.442), (13.105, 52.444), (13.119, 52.446)]),
        ("Amundsenstraße", "secondary", [(13.052, 52.440), (13.065, 52.445), (13.078, 52.450), (13.091, 52.454)]),
        ("Bornstedter Straße", "tertiary", [(13.062, 52.432), (13.075, 52.435), (13.087, 52.439), (13.099, 52.442)]),
        ("Am Neuen Garten", "tertiary", [(13.066, 52.421), (13.076, 52.424), (13.086, 52.427), (13.096, 52.430)]),
        ("Campus Jungfernsee", "tertiary", [(13.087, 52.448), (13.096, 52.452), (13.106, 52.456), (13.115, 52.460)]),
    ]
    out = []
    for wi, (name, highway, coords) in enumerate(corridors, 1):
        for i in range(len(coords) - 1):
            a, b = coords[i], coords[i + 1]
            out.append({"id": f"demo-{wi}-{i}", "way_id": f"demo-{wi}", "name": name, "highway": highway, "coords": [a, b], "u": f"d{wi}-{i}", "v": f"d{wi}-{i+1}", "length_km": _length_km(a, b), "capacity": ROAD_CAPACITY[highway], "speed": ROAD_SPEED[highway], "lanes": 1, "synthetic": True})
    return out


def _base_transit_occupancy(minute: int) -> float:
    """Illustrative demand relative to available passenger places by time of day."""
    morning = max(0.0, 1.0 - abs(minute - 480) / 150) * 15
    evening = max(0.0, 1.0 - abs(minute - 1020) / 180) * 12
    return 32 + morning + evening


class TrafficModel:
    def __init__(self) -> None:
        self.links = self._load_osm_links()
        self.synthetic_network = not any(not x.get("synthetic") for x in self.links)
        self.graph = nx.DiGraph()
        self.node_coords: dict[str, tuple[float, float]] = {}
        for link in self.links:
            a, b = link["coords"]
            self.node_coords[link["u"]] = a
            self.node_coords[link["v"]] = b
            self.graph.add_edge(link["u"], link["v"], id=link["id"], weight=link["length_km"] / max(link["speed"], 10), coords=link["coords"])
        self.major_links = [e for e in self.links if e["highway"] in {"trunk", "primary", "secondary", "tertiary"}]
        # Reverse directed links share identical geometry. Draw each road segment once.
        all_ids = {link["id"] for link in self.links}
        self.map_links = [e for e in self.links if (e["highway"] in {"motorway", "trunk", "primary", "secondary", "tertiary"} or e.get("bridge"))
                          and not (e["id"].endswith("r") and e["id"][:-1] in all_ids)]
        self.map_link_ids = {e["id"] for e in self.map_links}
        class_factors = {"motorway": .68, "trunk": .63, "primary": .58, "secondary": .49, "tertiary": .39,
                         "unclassified": .31, "residential": .25, "living_street": .15}
        for link in self.links:
            link["_base_factor"] = class_factors.get(link["highway"], .25)
            link["_base_noise"] = ((sum(map(ord, link["id"])) % 17) - 8) / 100
        self.upstream_links = {data["id"]: tuple(other["id"] for _, _, other in self.graph.in_edges(u, data=True)
                                                 if other["id"] != data["id"])
                               for u, _, data in self.graph.edges(data=True)}
        self.target = self._choose_target()
        self.detectors = self._make_detectors()
        self.transit_routes = self._make_synthetic_transit_routes()
        bike_file = DATA_DIR / "bicycle_counts.json"
        self.bike_counts = json.loads(bike_file.read_text(encoding="utf-8"))["stations"] if bike_file.exists() else []
        self.metric_cache: dict[tuple[Any, ...], dict[str, Any]] = {}
        self.event_link_cache: dict[str, set[str]] = {}
        self.link_index = {link["id"]: index for index, link in enumerate(self.links)}
        self.map_indices = np.asarray([self.link_index[link["id"]] for link in self.map_links], dtype=np.int32)
        self.base_factors = np.asarray([link["_base_factor"] for link in self.links])
        self.base_noise = np.asarray([link["_base_noise"] for link in self.links])
        self.capacities = np.asarray([link["capacity"] for link in self.links])
        self.speeds = np.asarray([link["speed"] for link in self.links])
        self.lengths = np.asarray([link["length_km"] for link in self.links])
        self.lanes = np.asarray([link["lanes"] for link in self.links])
        downstream, upstream = [], []
        for downstream_id, upstream_ids in self.upstream_links.items():
            downstream.extend([self.link_index[downstream_id]] * len(upstream_ids))
            upstream.extend(self.link_index[link_id] for link_id in upstream_ids)
        self.downstream_indices = np.asarray(downstream, dtype=np.int32)
        self.upstream_indices = np.asarray(upstream, dtype=np.int32)
        self.event_index_cache: dict[str, np.ndarray] = {}
        self.all_indices = np.arange(len(self.links), dtype=np.int32)

    def _load_osm_links(self) -> list[dict[str, Any]]:
        if not OSM_FILE.exists():
            return _fallback_roads()
        try:
            payload = json.loads(OSM_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return _fallback_roads()
        links: list[dict[str, Any]] = []
        for way in payload.get("elements", []):
            if way.get("type") != "way" or not way.get("geometry"):
                continue
            tags = way.get("tags", {})
            highway = tags.get("highway", "residential")
            if highway not in ROAD_CAPACITY:
                continue
            geometry = way["geometry"]
            refs = way.get("nodes", [])
            if len(geometry) < 2 or len(refs) != len(geometry):
                continue
            lanes = max(1.0, min(4.0, _num(tags.get("lanes"), 1)))
            cap = ROAD_CAPACITY[highway] * lanes
            speed = _num(tags.get("maxspeed"), ROAD_SPEED[highway])
            if speed > 120 or speed < 5:
                speed = ROAD_SPEED[highway]
            oneway = tags.get("oneway") in {"yes", "1", "true"} or highway == "motorway"
            reverse_only = tags.get("oneway") == "-1"
            for idx, (left, right) in enumerate(zip(geometry, geometry[1:])):
                u, v = str(refs[idx]), str(refs[idx + 1])
                a, b = (float(left["lon"]), float(left["lat"])), (float(right["lon"]), float(right["lat"]))
                length = _length_km(a, b)
                edge_id = f"w{way['id']}-{idx}"
                common = {"id": edge_id, "way_id": str(way["id"]), "name": tags.get("name", "Straße ohne Namen"), "ref": tags.get("ref", ""), "highway": highway, "coords": [a, b], "length_km": length, "capacity": cap, "speed": speed, "lanes": lanes, "synthetic": False, "oneway": oneway, "bridge": tags.get("bridge") not in (None, "no", "false", "0")}
                if reverse_only:
                    links.append({**common, "u": v, "v": u, "coords": [b, a]})
                else:
                    links.append({**common, "u": u, "v": v})
                    if not oneway:
                        links.append({**common, "id": edge_id + "r", "u": v, "v": u, "coords": [b, a]})
        return links or _fallback_roads()

    def _choose_target(self) -> dict[str, Any]:
        preferred = [x for x in self.major_links if "Berliner Straße" in x["name"] or "Berliner Str" in x["name"]]
        pool = preferred or self.major_links or self.links
        return max(pool, key=lambda x: (x["capacity"], x["length_km"]))

    def _make_detectors(self) -> list[dict[str, Any]]:
        pool = sorted(self.major_links or self.links, key=lambda e: (e["capacity"], e["length_km"]), reverse=True)
        take = max(12, min(80, len(pool) // 25 or 12))
        chosen = pool[:take]
        result = []
        for i, edge in enumerate(chosen):
            x = edge["coords"][0]
            y = edge["coords"][1]
            result.append({"id": f"DET-{i+1:03}", "type": "Radar / FCD", "edge_id": edge["id"], "name": edge["name"], "location": [x, y], "capture_m": 250, "interval_min": 5, "measures": ["speed", "occupancy"], "quality": round(0.74 + ((i * 13) % 20) / 100, 2), "status": "simuliert / verfügbar"})
        anchor = self.target["coords"][0]
        result.extend([
            {"id": "MET-001", "type": "Wetterstation", "edge_id": self.target["id"], "name": "Beobachtungsbereich Nord", "location": list(anchor), "capture_m": 1000, "interval_min": 5, "measures": ["Temperatur", "Niederschlag", "Fahrbahnzustand"], "quality": 0.81, "status": "simuliert / verfügbar"},
            {"id": "LSA-001", "type": "LSA-Status", "edge_id": self.target["id"], "name": "Beobachtungsknoten Nord", "location": list(anchor), "capture_m": 150, "interval_min": 5, "measures": ["Heartbeat", "Betriebszustand"], "quality": 0.79, "status": "simuliert / verfügbar"},
            {"id": "NET-001", "type": "Netzwerkmonitor", "edge_id": self.target["id"], "name": "Kommunikationsnetz Nord", "location": list(anchor), "capture_m": 1000, "interval_min": 5, "measures": ["Kommunikationsstatus", "Heartbeat-Anzahl"], "quality": 0.75, "status": "simuliert / verfügbar"},
        ])
        return result

    def _make_synthetic_transit_routes(self) -> list[dict[str, Any]]:
        if len(self.node_coords) < 4:
            return []
        lons = [p[0] for p in self.node_coords.values()]
        lats = [p[1] for p in self.node_coords.values()]
        center = ((min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2)
        endpoints = [
            ((center[0], min(lats) + .05 * (max(lats)-min(lats))), (center[0], max(lats) - .04 * (max(lats)-min(lats)))),
            ((min(lons) + .04 * (max(lons)-min(lons)), center[1]), (max(lons) - .04 * (max(lons)-min(lons)), center[1])),
            ((min(lons) + .12 * (max(lons)-min(lons)), min(lats) + .12 * (max(lats)-min(lats))), (max(lons) - .12 * (max(lons)-min(lons)), max(lats) - .12 * (max(lats)-min(lats)))),
        ]
        routes = []
        nodes = list(self.node_coords)
        for index, (start, end) in enumerate(endpoints, 1):
            u = min(nodes, key=lambda n: self._distance_to({"coords": [self.node_coords[n], self.node_coords[n]]}, *start))
            v = min(nodes, key=lambda n: self._distance_to({"coords": [self.node_coords[n], self.node_coords[n]]}, *end))
            try:
                path = nx.shortest_path(self.graph, u, v, weight="weight")
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                continue
            coords = [self.node_coords[path[0]]]
            for left, right in zip(path, path[1:]):
                coords.extend(self.graph[left][right]["coords"][1:])
            routes.append({"id": f"shuttle-{index}", "name": f"Planungsshuttle N{index}", "coordinates": coords, "synthetic": True})
        return routes

    def _event_links(self, event: dict[str, Any]) -> set[str]:
        key = json.dumps({field: event.get(field) for field in ("scope", "location", "edge_id", "radius_m", "type")}, sort_keys=True)
        if key not in self.event_link_cache:
            if len(self.event_link_cache) >= 32:
                self.event_link_cache.pop(next(iter(self.event_link_cache)))
            self.event_link_cache[key] = self._compute_event_links(event)
        return self.event_link_cache[key]

    def _compute_event_links(self, event: dict[str, Any]) -> set[str]:
        scope = event.get("scope")
        if scope in {"area", "radius", "road", "bridge"}:
            if scope == "area":
                return {link["id"] for link in self.links}
            if scope == "radius":
                center = event.get("location")
                if not center or len(center) != 2:
                    return set()
                lon, lat = float(center[0]), float(center[1])
                radius = float(event.get("radius_m", 500))
                lon_scale = 111320 * math.cos(math.radians(lat))
                return {link["id"] for link in self.links if
                        ((sum(point[0] for point in link["coords"]) / 2 - lon) * lon_scale) ** 2 +
                        ((sum(point[1] for point in link["coords"]) / 2 - lat) * 111320) ** 2 <= radius ** 2}
            target_id = event.get("edge_id")
            if not target_id:
                return set()
            target = next((link for link in self.links if link["id"] == target_id), None)
            if not target:
                return set()
            if scope == "bridge":
                return {link["id"] for link in self.links if link.get("bridge") and link["way_id"] == target["way_id"]}
            return {link["id"] for link in self.links if link["id"] == target_id or link["id"] == target_id + "r" or target_id == link["id"] + "r"}
        etype = event.get("type")
        selected: set[str] = set()
        if etype == "congestion":
            target_id = event.get("edge_id") or self.target["id"]
            selected.add(target_id)
            # Neighbouring road links display the spatial spillback field.
            for u, v in [(self.target["u"], self.target["v"])]:
                for pred, _, data in self.graph.in_edges(u, data=True):
                    if data.get("id") != target_id:
                        selected.add(data["id"])
                for _, succ, data in self.graph.out_edges(v, data=True):
                    selected.add(data["id"])
        elif etype == "bridge_closure":
            target_id = event.get("edge_id")
            target_way = next((x["way_id"] for x in self.links if x["id"] == target_id), None)
            selected = {x["id"] for x in self.links if x.get("bridge") and (target_way is None or x["way_id"] == target_way)}
        elif etype == "weather":
            selected = {link["id"] for link in self.links}
        elif etype in {"signal", "hybrid"}:
            center = event.get("location")
            if center and len(center) == 2:
                lon, lat = center
                ranked = sorted(self.links, key=lambda e: self._distance_to(e, lon, lat))
            else:
                ranked = sorted(self.major_links or self.links, key=lambda e: e["capacity"], reverse=True)
            count = 14 if etype == "signal" else 90
            for link in ranked[:count]:
                selected.add(link["id"])
        return selected

    @staticmethod
    def _closest_point(edge: dict[str, Any], lon: float, lat: float) -> tuple[float, float]:
        a, b = edge["coords"]
        lon_scale = math.cos(math.radians(lat))
        dx, dy = (b[0] - a[0]) * lon_scale, b[1] - a[1]
        length_sq = dx * dx + dy * dy
        if length_sq == 0:
            return (a[0], a[1])
        t = max(0.0, min(1.0, ((lon - a[0]) * lon_scale * dx + (lat - a[1]) * dy) / length_sq))
        return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))

    @classmethod
    def _distance_to(cls, edge: dict[str, Any], lon: float, lat: float) -> float:
        x, y = cls._closest_point(edge, lon, lat)
        return ((x - lon) * math.cos(math.radians(lat))) ** 2 + (y - lat) ** 2

    def _time_profile(self, minute: int) -> float:
        hour = minute / 60
        morning = math.exp(-((hour - 8.0) / 1.5) ** 2)
        evening = math.exp(-((hour - 17.0) / 1.8) ** 2)
        return 0.28 + 0.88 * morning + 0.82 * evening + 0.24 * math.exp(-((hour - 12.5) / 3.2) ** 2)

    def _base_ratio(self, link: dict[str, Any], minute: int) -> float:
        return max(0.08, min(0.96, link["_base_factor"] * self._time_profile(minute) + link["_base_noise"]))

    def _affected_indices(self, item: dict[str, Any]) -> np.ndarray:
        if item.get("scope") == "area":
            return self.all_indices
        key = json.dumps({field: item.get(field) for field in ("scope", "location", "edge_id", "radius_m")}, sort_keys=True)
        if key not in self.event_index_cache:
            if len(self.event_index_cache) >= 64:
                self.event_index_cache.pop(next(iter(self.event_index_cache)))
            self.event_index_cache[key] = np.asarray([self.link_index[link_id] for link_id in self._event_links(item) if link_id in self.link_index], dtype=np.int32)
        return self.event_index_cache[key]

    def _metrics_fast(self, minute: int, events: list[dict[str, Any]], strategy_on: bool,
                      include_links: bool, measure_ids: set[str] | None,
                      measures: list[dict[str, Any]] | None) -> dict[str, Any]:
        active = [item for item in events if item.get("enabled", True) and int(item.get("start", 0)) <= minute < int(item.get("start", 0)) + int(item.get("duration", 0))]
        active_measures = measures if strategy_on else None
        modal = self._modal_demand(active, active_measures)
        ratio = np.clip(self.base_factors * self._time_profile(minute) + self.base_noise, .08, .96) * modal["car"]
        speed_factor = np.ones(len(self.links))
        capacity_factor = np.ones(len(self.links))
        affected = np.zeros(len(self.links), dtype=bool)
        closed = np.zeros(len(self.links), dtype=bool)
        for item in active:
            idx = self._affected_indices(item)
            affected[idx] = True
            effect = item.get("effects", {})
            ratio[idx] *= max(.1, 1 + float(effect.get("demand_pct", 0)) / 100)
            speed_factor[idx] *= max(.05, 1 + float(effect.get("speed_pct", 0)) / 100)
            capacity_factor[idx] *= max(.02, 1 + float(effect.get("capacity_pct", 0)) / 100)
            lanes_closed = effect.get("lanes_closed", "0")
            if lanes_closed == "all":
                capacity_factor[idx] *= .02
                closed[idx] = True
            elif int(lanes_closed):
                capacity_factor[idx] *= np.maximum(.02, (self.lanes[idx] - int(lanes_closed)) / np.maximum(self.lanes[idx], 1))
                closed[idx] |= self.lanes[idx] <= int(lanes_closed)
        if strategy_on:
            for item in measures or []:
                spatial = {**item, "scope": "radius", "radius_m": item.get("radius_m", 250)} if item.get("scope") == "lsa" else item
                idx = self._affected_indices(spatial)
                effect = item.get("effects", {})
                ratio[idx] *= max(.1, 1 + float(effect.get("demand_pct", 0)) / 100)
                capacity_factor[idx] *= max(.05, 1 + float(effect.get("capacity_pct", 0)) / 100)
                speed_factor[idx] *= max(.1, 1 + float(effect.get("speed_pct", 0)) / 100)
            legacy = [MEASURE_EFFECTS[key] for key in (measure_ids or set()) if key in MEASURE_EFFECTS]
            if legacy:
                mask = affected if active else np.ones(len(self.links), dtype=bool)
                ratio[mask] = np.maximum(.05, ratio[mask] * (1 + max(-.55, sum(x[0] for x in legacy))))
                capacity_factor[mask] *= max(.1, 1 + sum(x[1] for x in legacy))
                speed_factor[mask] *= max(.2, 1 + sum(x[2] for x in legacy))
        capacity = self.capacities * capacity_factor
        volume = self.capacities * ratio
        vc = volume / np.maximum(capacity, 1)
        speed = np.clip(self.speeds * speed_factor * (1 - .68 * np.maximum(0, vc - .65)), 4, self.speeds * 2)
        queue = np.maximum(0, volume - capacity) * .025 + np.maximum(0, vc - .9) * 55
        propagated = queue.copy()
        if np.any(queue >= 12):
            for _ in range(3):
                next_queue = propagated.copy()
                downstream_q = propagated[self.downstream_indices]
                spill = np.where(downstream_q >= 12, np.minimum(220, downstream_q * .52), 0)
                np.maximum.at(next_queue, self.upstream_indices, spill)
                propagated = next_queue
        flow = np.minimum(volume, capacity * 1.18)
        flow[closed] = 0
        total_flow = float(flow.sum())
        weighted_speed = float(np.dot(flow, speed)) / max(total_flow, 1)
        travel_time = float(np.mean(self.lengths / np.maximum(speed, 1) * 60))
        transit_delay = max(.4, min(24, max(0, 1 - weighted_speed / 45) * 13 +
                            int(np.count_nonzero(affected)) / max(len(self.links), 1) * 5 +
                            sum(float(item.get("effects", {}).get("transit_delay_min", 0)) for item in active)))
        legacy_transit = sum(MEASURE_EFFECTS[key][3] for key in (measure_ids or set()) if strategy_on and key in MEASURE_EFFECTS)
        transit_delay *= max(.35, 1 + legacy_transit)
        for item in measures or [] if strategy_on else []:
            transit_delay *= max(.1, 1 + float(item.get("effects", {}).get("transit_delay_pct", 0)) / 100)
        target_id = next((item.get("edge_id") for item in active if item.get("edge_id") in self.link_index), self.target["id"])
        target = self.link_index[target_id]
        result = {"flow": round(total_flow), "utilization": round(float(np.mean(vc)) * 100, 1),
                  "speed": round(weighted_speed, 1), "travel_time": round(travel_time, 2),
                  "queue": round(float(propagated.sum()), 1), "transit_delay": round(max(.2, transit_delay), 1),
                  "event_active": bool(active), "affected_count": int(np.count_nonzero(affected)),
                  "target_speed": round(float(speed[target]), 1), "target_vc": round(float(vc[target]), 2)}
        result.update(self._demand_metrics(minute, active, active_measures, modal, measure_ids if strategy_on else None))
        if include_links:
            result["links"] = [{"id": link["id"], "flow": round(float(flow[i])), "vc": round(float(vc[i]), 2),
                                 "speed": round(float(speed[i]), 1), "queue": round(float(propagated[i]), 1),
                                 "affected": bool(affected[i] or propagated[i] > queue[i] + 2)}
                                for link, i in zip(self.map_links, self.map_indices)]
        return result

    def _metrics(self, minute: int, event: dict[str, Any] | list[dict[str, Any]] | None, strategy_on: bool, include_links: bool = False, measure_ids: set[str] | None = None, measures: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        event_list = event if isinstance(event, list) else ([event] if event else [])
        if not any(item.get("type") for item in event_list):
            return self._metrics_fast(minute, event_list, strategy_on, include_links, measure_ids, measures)
        event_list = event if isinstance(event, list) else ([event] if event else [])
        active_events = [item for item in event_list if item.get("enabled", True) and int(item.get("start", 0)) <= minute < int(item.get("start", 0)) + int(item.get("duration", 0))]
        active_measures = measures if strategy_on else None
        modal = self._modal_demand(active_events, active_measures)
        active = bool(active_events)
        event_type = active_events[0].get("type") if active else None
        weather_overlay = any(item.get("weather_overlay") for item in active_events)
        effects = [MEASURE_EFFECTS[x] for x in (measure_ids or set()) if x in MEASURE_EFFECTS] if strategy_on else []
        demand_change = max(-.55, sum(x[0] for x in effects))
        capacity_change = sum(x[1] for x in effects)
        speed_change = sum(x[2] for x in effects)
        affected_by = [(item, self._event_links(item)) for item in active_events]
        affected = set().union(*(links for _, links in affected_by)) if affected_by else set()
        measure_areas = []
        if strategy_on:
            for item in measures or []:
                scope = item.get("scope", "area")
                if scope == "area":
                    measure_areas.append((item, None))
                else:
                    spatial = {**item, "scope": "radius" if scope == "lsa" else scope, "radius_m": item.get("radius_m", 250 if scope == "lsa" else 300)}
                    measure_areas.append((item, self._event_links(spatial)))
        prelim: dict[str, dict[str, float | bool]] = {}
        profile = self._time_profile(minute)
        for link in self.links:
            ratio = max(.08, min(.96, link["_base_factor"] * profile + link["_base_noise"])) * modal["car"]
            speed_factor, capacity_factor = 1.0, 1.0
            closed = False
            is_affected = link["id"] in affected
            for item, link_ids in affected_by:
                if link["id"] not in link_ids:
                    continue
                if item.get("scope") in {"area", "radius", "road", "bridge"}:
                    impact = item.get("effects", {})
                    ratio *= max(.1, 1 + float(impact.get("demand_pct", 0)) / 100)
                    speed_factor *= max(.05, 1 + float(impact.get("speed_pct", 0)) / 100)
                    capacity_factor *= max(.02, 1 + float(impact.get("capacity_pct", 0)) / 100)
                    lanes_closed = impact.get("lanes_closed", "0")
                    if lanes_closed == "all":
                        capacity_factor *= .02
                        closed = True
                    else:
                        closed |= int(lanes_closed) >= int(link.get("lanes", 1))
                        capacity_factor *= max(.02, (float(link.get("lanes", 1)) - int(lanes_closed)) / max(float(link.get("lanes", 1)), 1))
                elif item.get("type") == "weather":
                    speed_factor *= .67; capacity_factor *= .61
                elif item.get("type") == "congestion":
                    ratio = min(1.6, ratio + (.72 if link["id"] == (item.get("edge_id") or self.target["id"]) else .14))
                elif item.get("type") == "signal":
                    speed_factor *= .59; capacity_factor *= .42; ratio += .2
                elif item.get("type") == "hybrid":
                    speed_factor *= .66; capacity_factor *= .44; ratio += .18
                elif item.get("type") == "bridge_closure":
                    speed_factor *= .08; capacity_factor *= .02
                    closed = True
            if weather_overlay and event_type != "weather":
                speed_factor *= .67
                capacity_factor *= .61
            for measure, links in measure_areas:
                if links is not None and link["id"] not in links:
                    continue
                impact = measure.get("effects", {})
                ratio *= max(.1, 1 + float(impact.get("demand_pct", 0)) / 100)
                capacity_factor *= max(.05, 1 + float(impact.get("capacity_pct", 0)) / 100)
                speed_factor *= max(.1, 1 + float(impact.get("speed_pct", 0)) / 100)
            if effects and (is_affected or weather_overlay or not active or (any(item.get("type") == "bridge_closure" for item in active_events) and link["highway"] in {"primary","secondary","tertiary"} and not link.get("bridge"))):
                ratio = max(.05, ratio * (1 + demand_change))
                capacity_factor *= max(.1, 1 + capacity_change)
                speed_factor *= max(.2, 1 + speed_change)
            capacity = link["capacity"] * capacity_factor
            volume = link["capacity"] * ratio
            vc = volume / max(capacity, 1)
            speed = max(4.0, min(link["speed"] * 2, link["speed"] * speed_factor * (1 - 0.68 * max(0, vc - 0.65))))
            overload = max(0.0, volume - capacity)
            queue = overload * 0.025 + max(0, vc - 0.9) * 55
            prelim[link["id"]] = {"flow": 0.0 if closed else min(volume, capacity * 1.18), "vc": vc, "speed": speed, "queue": queue, "affected": is_affected}
        # A few propagation rounds make queues spill upstream through the directed graph.
        propagated = {key: float(item["queue"]) for key, item in prelim.items()}
        for _ in range(3):
            next_queue = dict(propagated)
            for downstream_id, upstream_ids in self.upstream_links.items():
                downstream_q = propagated[downstream_id]
                if downstream_q < 12:
                    continue
                for upstream_id in upstream_ids:
                    next_queue[upstream_id] = max(next_queue[upstream_id], min(220, downstream_q * 0.52))
            propagated = next_queue
        total_flow = sum(float(v["flow"]) for v in prelim.values())
        weighted_speed = sum(float(v["flow"]) * float(v["speed"]) for v in prelim.values()) / max(total_flow, 1)
        travel_time = sum(link["length_km"] / max(float(prelim[link["id"]]["speed"]), 1) * 60 for link in self.links) / max(len(self.links), 1)
        mean_vc = sum(float(v["vc"]) for v in prelim.values()) / max(len(prelim), 1)
        queue_total = sum(propagated.values())
        transit_delay = max(0.4, min(24.0, (max(0, 1 - weighted_speed / 45) * 13) + (len(affected) / max(len(self.links), 1) * (18 if event_type in {"signal", "hybrid", "weather"} else 5)) + sum(float(item.get("effects", {}).get("transit_delay_min", 0)) for item in active_events)))
        transit_multiplier = max(.35, 1 + sum(x[3] for x in effects))
        for measure, _ in measure_areas:
            transit_multiplier *= max(.1, 1 + float(measure.get("effects", {}).get("transit_delay_pct", 0)) / 100)
        transit_delay = round(max(.2, transit_delay * transit_multiplier), 1)
        target_data = prelim.get(next((item.get("edge_id") for item in active_events if item.get("edge_id")), self.target["id"]), prelim[self.target["id"]])
        result = {"flow": round(total_flow), "utilization": round(mean_vc * 100, 1), "speed": round(weighted_speed, 1), "travel_time": round(travel_time, 2), "queue": round(queue_total, 1), "transit_delay": round(transit_delay, 1), "event_active": active, "affected_count": len(affected), "target_speed": round(float(target_data["speed"]), 1), "target_vc": round(float(target_data["vc"]), 2)}
        result.update(self._demand_metrics(minute, active_events, active_measures, modal, measure_ids if strategy_on else None))
        if include_links:
            features = []
            for link in self.map_links:
                m = prelim[link["id"]]
                features.append({"id": link["id"], "flow": round(float(m["flow"])), "vc": round(float(m["vc"]), 2), "speed": round(float(m["speed"]), 1), "queue": round(propagated[link["id"]], 1), "affected": bool(m["affected"]) or propagated[link["id"]] > float(m["queue"]) + 2})
            result["links"] = features
        return result

    def _modal_demand(self, events: list[dict], measures: list[dict] | None = None) -> dict[str, float]:
        # Reference pool of 100 motorized and bicycle trips; illustrative, not survey data.
        car, transit, bike = 60.0, 25.0, 15.0
        for event in events:
            if event.get("scope") in {"area", "radius", "road", "bridge"}:
                change = float(event.get("effects", {}).get("bike_flow_pct", 0))
            elif event.get("type") == "weather" or event.get("weather_overlay"):
                change = -45.0
            elif event.get("type") == "bridge_closure":
                change = -14.0
            else:
                continue
            shift = min(car + transit, bike * max(-.9, change / 100))
            bike += shift
            if shift < 0:
                # Of the discontinued bicycle trips, 40% move to cars and 60% to transit.
                car -= .4 * shift
                transit -= .6 * shift
            elif shift and car + transit:
                car_share = car / (car + transit)
                car -= car_share * shift
                transit -= (1 - car_share) * shift
        places = 1.0
        applied = set()
        for measure in measures or []:
            measure_id = measure.get("template_id")
            if measure_id in applied:
                continue
            if measure_id is not None:
                applied.add(measure_id)
            effect = measure.get("effects", {})
            shift = car * min(1.0, max(0.0, float(effect.get("car_to_transit_pct", 0)) / 100))
            car -= shift
            transit += shift
            places *= max(.1, 1 + float(effect.get("transit_capacity_pct", 0)) / 100)
        return {"car": car / 60, "transit": transit / 25, "bike": bike / 15, "places": places}

    def _demand_metrics(self, minute, events, measures, modal, measure_ids):
        return {
            **self._bike_metrics(minute, events, measure_ids, measures, modal["bike"]),
            "car_demand_index": round(100 * modal["car"], 1),
            "transit_demand_index": round(100 * modal["transit"], 1),
            "transit_capacity_index": round(100 * modal["places"], 1),
            "transit_occupancy": round(_base_transit_occupancy(minute) * modal["transit"] / modal["places"], 1),
        }

    def _bike_metrics(self, minute: int, event: dict[str, Any] | list[dict[str, Any]] | None, measure_ids: set[str] | None = None, measures: list[dict[str, Any]] | None = None, flow_factor: float | None = None) -> dict[str, float]:
        morning = [x["morning_bikes_h"] for x in self.bike_counts if isinstance(x.get("morning_bikes_h"), (int, float))]
        evening = [x["afternoon_bikes_h"] for x in self.bike_counts if isinstance(x.get("afternoon_bikes_h"), (int, float))]
        base_morning = sum(morning) / len(morning) if morning else 36.0
        base_evening = sum(evening) / len(evening) if evening else base_morning * .9
        hour = minute / 60
        peak = max(math.exp(-((hour-8)/1.8)**2), .85*math.exp(-((hour-17)/2)**2))
        flow = (base_morning if hour < 12 else base_evening) * (.22 + .78 * peak)
        speed = 16.0
        event_list = event if isinstance(event, list) else ([event] if event else [])
        if flow_factor is None:
            active = [item for item in event_list if item.get("enabled", True) and int(item.get("start", 0)) <= minute < int(item.get("start", 0)) + int(item.get("duration", 0))]
            flow_factor = self._modal_demand(active, measures)["bike"]
        for item in event_list:
            if not (item.get("enabled", True) and int(item.get("start", 0)) <= minute < int(item.get("start", 0)) + int(item.get("duration", 0))):
                continue
            if item.get("scope") in {"area", "radius", "road", "bridge"}:
                impact = item.get("effects", {})
                speed *= max(.1, 1 + float(impact.get("bike_speed_pct", 0)) / 100)
            elif item.get("type") == "weather" or item.get("weather_overlay"):
                speed *= .72
            elif item.get("type") == "bridge_closure":
                speed *= .9
        for mid in measure_ids or set():
            if mid in MEASURE_EFFECTS: speed *= 1 + MEASURE_EFFECTS[mid][4]
        for measure in measures or []:
            speed *= max(.1, 1 + float(measure.get("effects", {}).get("bike_speed_pct", 0)) / 100)
        return {"bike_flow": round(flow * flow_factor, 1), "bike_speed": round(speed, 1), "bike_count_stations": len(self.bike_counts)}

    def _cached_metrics(self, minute: int, event: dict[str, Any] | list[dict[str, Any]] | None, include_links: bool) -> dict[str, Any]:
        key = (minute, json.dumps(event, sort_keys=True, ensure_ascii=False) if event else "", include_links)
        if key not in self.metric_cache:
            if len(self.metric_cache) >= 8:
                self.metric_cache.pop(next(iter(self.metric_cache)))
            self.metric_cache[key] = self._metrics(minute, event, False, include_links=include_links)
        return dict(self.metric_cache[key])

    def state(self, minute: int, event: dict[str, Any] | list[dict[str, Any]] | None, strategy_on: bool | None, map_case: str = "managed", measure_ids: set[str] | None = None, measures: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        baseline = self._cached_metrics(minute, None, include_links=(map_case == "baseline"))
        event_list = event if isinstance(event, list) else ([event] if event else [])
        event_only = self._cached_metrics(minute, event, include_links=(map_case == "event_only")) if strategy_on or any(item.get("type") for item in event_list) else None
        detections = [d for item in event_list if item.get("type") for d in self._detections(minute, item, event_only or baseline)]
        effective_strategy_on = bool(strategy_on) if strategy_on is not None else bool(detections)
        if effective_strategy_on:
            if event_only is None:
                event_only = self._cached_metrics(minute, event, include_links=(map_case == "event_only"))
            managed = self._metrics(minute, event, True, include_links=(map_case == "managed"), measure_ids=measure_ids, measures=measures)
        else:
            event_map = self._cached_metrics(minute, event, include_links=(map_case in {"managed", "event_only"}))
            event_only = dict(event_map)
            managed = dict(event_map)
            if map_case != "event_only":
                event_only.pop("links", None)
            if map_case != "managed":
                managed.pop("links", None)
        mapped = {"baseline": baseline, "event_only": event_only, "managed": managed}.get(map_case, managed)
        return {"minute": minute, "baseline": baseline, "event_only": event_only, "managed": managed, "map_case": map_case, "map_metrics": mapped, "strategy_active": effective_strategy_on, "strategy_mode": "auto" if strategy_on is None else ("manual-on" if strategy_on else "manual-off"), "detections": detections, "synthetic": True, "model": "Link- und Knotenmodell mit vereinfachter Rückstauausbreitung; 5-Minuten-Zeitschritt"}

    def _detections(self, minute: int, event: dict[str, Any] | None, metrics: dict[str, Any]) -> list[dict[str, Any]]:
        if not event or not event.get("enabled", True):
            return []
        start, duration = int(event.get("start", 0)), int(event.get("duration", 0))
        if not (start <= minute < start + duration):
            return []
        age = minute - start
        common = {"event_id": event["id"], "location": event.get("location"), "result_quality": 0.82, "method_quality": 0.76, "source": "synthetische Sensordaten", "state": "Simulationsmeldung"}
        etype = event.get("type")
        measured_speed = float(metrics.get("target_speed", metrics["speed"]))
        measured_occupancy = float(metrics.get("target_vc", metrics["utilization"] / 100)) * 100
        if etype == "congestion" and age >= 15 and measured_speed < 25 and measured_occupancy >= 85:
            return [{**common, "id": "det-congestion", "name": "Staubildung automatisch erkannt", "method": "Radar/FCD-Regel: Geschwindigkeit < 25 km/h, Auslastung ≥ 85 %, mindestens 3 Intervalle", "confidence": "bestätigt (Simulationszustand)", "value": {"speed_kmh": measured_speed, "occupancy_pct": measured_occupancy} }]
        if etype == "weather" and age >= 10:
            return [{**common, "id": "det-weather", "name": "Glätteverdacht automatisch erkannt", "method": "Wetterregel: Temperatur ≤ 0 °C + Niederschlag + Fahrbahnzustand Eis in 2 Intervallen", "confidence": "bestätigt (Simulationszustand)", "value": {"temperature_c": -1.7, "precipitation_mm_h": 1.8, "road_state": "Eis"}}]
        if etype == "signal" and age >= 10:
            return [{**common, "id": "det-signal", "name": "LSA-Ausfall automatisch erkannt", "method": "LSA-Heartbeat fehlt über 2 Intervalle; Status- und Verkehrswirkung plausibilisiert", "confidence": "bestätigt (Simulationszustand)", "value": {"heartbeat": "fehlend", "affected_nodes": 1}}]
        if etype == "hybrid" and age >= 10:
            return [{**common, "id": "det-hybrid", "name": "Regionale Kommunikationsanomalie erkannt", "method": "Anomalie: mehrere LSA-Heartbeats fehlen + zentrale Kommunikation gestört", "confidence": "Verdacht — kein Beweis für einen Angriff", "value": {"heartbeat_failures": 4, "communication": "unterbrochen"}}]
        return []

    def nearest_link(self, lon: float, lat: float) -> dict[str, Any]:
        return min(self.links, key=lambda e: self._distance_to(e, lon, lat))

    def geojson(self) -> dict[str, Any]:
        features = []
        for link in self.map_links:
            features.append({"type": "Feature", "id": link["id"], "geometry": {"type": "LineString", "coordinates": link["coords"]}, "properties": {"id": link["id"], "name": link["name"], "highway": link["highway"], "bridge": link.get("bridge", False), "speed_limit": link["speed"], "capacity_vph": link["capacity"], "length_km": round(link["length_km"], 3), "synthetic": link.get("synthetic", False)}})
        return {"type": "FeatureCollection", "features": features}


def default_workspace() -> dict[str, Any]:
    return {"events": [dict(x) for x in EVENT_TEMPLATES], "measures": [dict(x) for x in MEASURE_TEMPLATES], "strategies": [dict(x) for x in STRATEGY_TEMPLATES], "sensors": []}
