import unittest

from trafficdesk.schema import active_event_instances, active_measure_instances


class TemplateTests(unittest.TestCase):
    def test_one_template_supports_independent_places_and_times(self):
        template = {"id": "evt", "name": "Baustelle", "scope": "road", "enabled": True,
                    "start": 0, "duration": 600, "effects": {}, "placements": [
                        {"id": "a", "enabled": True, "start": 420, "duration": 60, "edge_id": "road-a"},
                        {"id": "b", "enabled": True, "start": 480, "duration": 60, "edge_id": "road-b"},
                    ]}
        self.assertEqual(len(active_event_instances([template], 450)), 1)
        self.assertEqual(active_event_instances([template], 450)[0]["placement_id"], "a")
        self.assertEqual(len(active_event_instances([template], 500)), 1)
        template["placements"][0]["enabled"] = False
        self.assertEqual(active_event_instances([template], 450), [])
        self.assertEqual(active_event_instances([template], 500)[0]["placement_id"], "b")

    def test_local_measure_requires_enabled_placement(self):
        template = {"id": "custom", "scope": "road", "enabled": True, "effects": {"demand_pct": -20},
                    "placements": [{"id": "a", "enabled": False}, {"id": "b", "enabled": True}]}
        instances = active_measure_instances([template])
        self.assertEqual([item["id"] for item in instances], ["custom:b"])


if __name__ == "__main__":
    unittest.main()
