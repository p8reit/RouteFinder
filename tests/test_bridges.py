import unittest
from datetime import datetime, timezone
from routefinder.engine import Edge, find_route, ZARZAKH
from routefinder.wanderer import connection_edges
from routefinder.formatting import route_lines

NOW = datetime(2026,12,10,tzinfo=timezone.utc)


class BridgeTests(unittest.TestCase):
    def test_bridge_records_and_duplicates(self):
        record = dict(map_id="map", type=2, solar_system_source=1,
                      solar_system_target=3, time_status=0)
        edges, _ = connection_edges([record, record], [], map_id="map", now=NOW)
        self.assertEqual([(e.origin,e.destination,e.source) for e in edges],
                         [(1,3,"bridge"),(3,1,"bridge")])

    def test_bridge_routing_permissions_and_switch(self):
        edges = [Edge(1,2), Edge(2,3), Edge(1,3,"bridge","map","xlarge")]
        def route(**kwargs):
            return find_route(edges,1,3,now=NOW,**kwargs)
        self.assertEqual(len(route(use_bridges=True)),2)
        self.assertEqual(len(route(allowed_maps={"map"})),2)
        self.assertEqual(len(route(allowed_maps={"map"},use_bridges=True)),1)
        self.assertEqual(len(route(allowed_maps={"map"},use_bridges=True,gates_only=True)),2)
        self.assertEqual(len(route(allowed_maps={"map"},use_bridges=True,ship_size="capital")),2)

    def test_invalid_and_wrong_map(self):
        records = [dict(map_id="other",type=2,solar_system_source=1,solar_system_target=3),
                   dict(map_id="map",type=2,solar_system_source=1,solar_system_target=1)]
        self.assertEqual(connection_edges(records,[],map_id="map",now=NOW)[0],[])
        self.assertIsNone(find_route([Edge(1,ZARZAKH,"bridge","map","xlarge")],
                                     1,ZARZAKH,now=NOW,allowed_maps={"map"},use_bridges=True))

    def test_bridge_instructions(self):
        edge = Edge(1,3,"bridge","map","xlarge")
        self.assertEqual(route_lines("A", [edge], {1:"A",3:"B"}),
                         ["**A → B** · 1 jump", "Ansiblex → **B**"])
        result = route_lines("A", [edge], {1:"A",3:"B"}, full_route=True)
        self.assertIn("Ansiblex: **A → B**", result[1])
        self.assertIn("verify access", result[1])
        self.assertNotIn("scan required", result[1])
