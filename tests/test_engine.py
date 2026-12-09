import unittest

from trafficdesk.engine import EVENT_TEMPLATES, TrafficModel


class TrafficModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = TrafficModel()

    def event(self, event_id):
        return dict(next(item for item in EVENT_TEMPLATES if item["id"] == event_id))

    def test_jam_is_detected_after_three_intervals_and_auto_strategy_starts(self):
        event = self.event("evt-jam")
        self.assertEqual(self.model.state(event["start"] + 10, event, None)["detections"], [])
        state = self.model.state(event["start"] + 15, event, None)
        self.assertEqual(state["detections"][0]["id"], "det-congestion")
        self.assertLess(state["detections"][0]["value"]["speed_kmh"], 25)
        self.assertGreaterEqual(state["detections"][0]["value"]["occupancy_pct"], 85)
        self.assertTrue(state["strategy_active"])
        self.assertFalse(self.model.state(event["start"] + 10, event, None)["strategy_active"])

    def test_weather_and_signal_have_synthetic_detection_rules(self):
        for event_id, detection_id in (("evt-snow", "det-weather"), ("evt-lsa", "det-signal")):
            event = self.event(event_id)
            state = self.model.state(event["start"] + 10, event, None)
            self.assertEqual(state["detections"][0]["id"], detection_id)
            self.assertTrue(state["strategy_active"])

    def test_hybrid_is_a_suspicion_and_its_strategy_is_manual(self):
        event = self.event("evt-hybrid")
        state = self.model.state(event["start"] + 10, event, False)
        self.assertIn("Verdacht", state["detections"][0]["confidence"])
        self.assertFalse(state["strategy_active"])
        self.assertTrue(self.model.state(event["start"] + 10, event, True)["strategy_active"])

    def test_three_state_comparison_and_strategy_reduce_event_impact(self):
        event = self.event("evt-jam")
        state = self.model.state(event["start"] + 15, event, True, measure_ids={"m-route", "m-flow", "m-bridge-detour", "m-lsa-adaptive"})
        self.assertGreater(state["event_only"]["queue"], state["baseline"]["queue"])
        self.assertLess(state["managed"]["queue"], state["event_only"]["queue"])
        self.assertEqual(state["map_metrics"], state["managed"])
        self.assertTrue(state["synthetic"])

    def test_bridge_closure_only_selects_osm_bridge_links(self):
        bridges = [link for link in self.model.links if link.get("bridge")]
        self.assertTrue(bridges)
        event = {"type": "bridge_closure", "edge_id": bridges[0]["id"]}
        selected = self.model._event_links(event)
        self.assertTrue(selected)
        self.assertTrue(all(next(x for x in self.model.links if x["id"] == link_id).get("bridge") for link_id in selected))

    def test_map_snap_uses_nearest_point_on_segment(self):
        edge = {"coords": [[13.0, 52.4], [13.02, 52.4]]}
        point = self.model._closest_point(edge, 13.001, 52.4001)
        self.assertAlmostEqual(point[0], 13.001, places=5)
        self.assertAlmostEqual(point[1], 52.4, places=5)

    def test_generic_events_combine_their_effects(self):
        event = {"id": "event-a", "name": "Belastung", "scope": "road", "edge_id": self.model.target["id"],
                 "start": 0, "duration": 600, "enabled": True,
                 "effects": {"lanes_closed": "0", "capacity_pct": -30, "speed_pct": -20, "demand_pct": 50}}
        second = {**event, "id": "event-b"}
        one = self.model.state(480, [event], False)["event_only"]
        both = self.model.state(480, [event, second], False)["event_only"]
        self.assertGreater(both["queue"], one["queue"])
        self.assertLess(both["target_speed"], one["target_speed"])
        later = {**second, "start": 500}
        self.assertEqual(self.model.state(480, [event, later], False)["event_only"]["queue"], one["queue"])

    def test_generic_bridge_scope_selects_only_bridge_links(self):
        bridge = next(link for link in self.model.links if link.get("bridge"))
        selected = self.model._event_links({"scope": "bridge", "edge_id": bridge["id"]})
        self.assertTrue(selected)
        self.assertTrue(all(link.get("bridge") for link in self.model.links if link["id"] in selected))

    def test_custom_measure_changes_simulation_without_catalog_id(self):
        event = {"id": "event-custom", "scope": "road", "edge_id": self.model.target["id"],
                 "start": 0, "duration": 600, "enabled": True,
                 "effects": {"lanes_closed": "0", "capacity_pct": -30, "demand_pct": 70}}
        measure = {"id": "custom-measure", "scope": "area", "enabled": True,
                   "effects": {"demand_pct": -50, "capacity_pct": 0, "speed_pct": 0,
                               "transit_delay_pct": 0, "bike_speed_pct": 0}}
        state = self.model.state(480, [event], True, measures=[measure])
        self.assertLess(state["managed"]["queue"], state["event_only"]["queue"])

    def test_vectorized_model_matches_reference_for_combined_effects(self):
        bridge = next(link for link in self.model.links if link.get("bridge"))
        events = [
            {"id": "area", "scope": "area", "start": 0, "duration": 1440,
             "effects": {"speed_pct": -20, "capacity_pct": -30, "demand_pct": 10, "lanes_closed": "0", "transit_delay_min": 2}},
            {"id": "closure", "scope": "bridge", "edge_id": bridge["id"], "start": 0, "duration": 1440,
             "effects": {"speed_pct": -90, "capacity_pct": -90, "demand_pct": 40, "lanes_closed": "all"}},
        ]
        measures = [
            {"id": "area-measure", "scope": "area", "effects": {"speed_pct": 10, "demand_pct": -20,
                                                            "capacity_pct": 15, "transit_delay_pct": -10}},
            {"id": "road-measure", "scope": "road", "edge_id": self.model.target["id"],
             "effects": {"capacity_pct": 25}},
        ]
        fast = self.model._metrics(480, events, True, include_links=True, measures=measures)
        reference = self.model._metrics(480, [{**event, "type": "reference"} for event in events],
                                        True, include_links=True, measures=measures)
        self.assertEqual(fast, reference)

    def test_modal_shift_conserves_trips_and_separates_transit_delay_from_load(self):
        frost = {"scope": "area", "start": 0, "duration": 1440, "effects": {"bike_flow_pct": -45}}
        priority = {"scope": "area", "effects": {"car_to_transit_pct": 3, "transit_delay_pct": -16}}
        more_places = {"scope": "area", "effects": {"transit_capacity_pct": 20}}
        modal = self.model._modal_demand([frost], [priority, more_places])
        self.assertAlmostEqual(60 * modal["car"] + 25 * modal["transit"] + 15 * modal["bike"], 100)
        state = self.model.state(480, [frost], True, map_case="summary", measures=[priority])
        base, event, managed = (state[key] for key in ("baseline", "event_only", "managed"))
        self.assertLess(event["bike_flow"], base["bike_flow"])
        self.assertGreater(event["car_demand_index"], base["car_demand_index"])
        self.assertGreater(event["transit_demand_index"], base["transit_demand_index"])
        self.assertLess(managed["car_demand_index"], event["car_demand_index"])
        self.assertGreater(managed["transit_occupancy"], event["transit_occupancy"])
        self.assertLess(managed["transit_delay"], event["transit_delay"])
        expanded = self.model.state(480, [frost], True, map_case="summary", measures=[priority, more_places])["managed"]
        self.assertEqual(expanded["transit_demand_index"], managed["transit_demand_index"])
        self.assertLess(expanded["transit_occupancy"], managed["transit_occupancy"])


if __name__ == "__main__":
    unittest.main()
