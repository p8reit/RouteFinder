import unittest
from datetime import datetime, timezone, timedelta
from routefinder.wanderer import connection_edges
from routefinder.engine import find_route

NOW = datetime(2026,12,10,20,tzinfo=timezone.utc)
C = dict(map_id="map", type=0, mass_status=0, time_status=5, ship_size_type=2,
         inserted_at="2026-12-10T19:00:00Z", updated_at="2026-12-10T19:00:00Z",
         solar_system_source=1, solar_system_target=2)
S = [dict(deleted=False,group="Wormhole",solar_system_id=a,linked_system_id=b,eve_id=n)
     for a,b,n in [(1,2,"ABC-123"),(2,1,"DEF-456")]]

class WandererTests(unittest.TestCase):
    def edges(self, connections=None, signatures=None):
        return connection_edges([C] if connections is None else connections,
                                S if signatures is None else signatures,map_id="map",now=NOW)[0]

    def test_directions_and_authorization(self):
        edges = self.edges()
        self.assertEqual([e.signature for e in edges], ["ABC-123","DEF-456"])
        self.assertTrue(all(e.expires_at is None for e in edges))
        self.assertIsNone(find_route(edges,1,2,now=NOW,allow_mapped_lifetime=True))
        self.assertIsNone(find_route(edges,1,2,now=NOW,allowed_maps={"map"}))
        self.assertEqual(len(find_route(edges,1,2,now=NOW,allowed_maps={"map"},allow_mapped_lifetime=True)),1)
        self.assertIsNone(find_route(edges,1,2,now=NOW+timedelta(hours=12),allowed_maps={"map"},allow_mapped_lifetime=True))

    def test_rejected_connections(self):
        for changes in (dict(type=1),dict(type=2),dict(mass_status=1),dict(mass_status=2),
                        dict(time_status=0),dict(time_status=1),dict(time_status=2),
                        dict(time_status=3),dict(ship_size_type=99),dict(map_id="other"),
                        dict(inserted_at="2026-12-10T07:00:00Z")):
            with self.subTest(changes=changes):
                self.assertEqual(self.edges([C|changes]),[])

    def test_signature_direction(self):
        self.assertEqual([e.signature for e in self.edges(signatures=S[:1])], ["ABC-123", None])
        self.assertEqual([e.signature for e in self.edges(signatures=[])], [None, None])
        self.assertEqual([e.signature for e in self.edges(signatures=S+[S[0]|{"eve_id":"XYZ-123"}])], [None, "DEF-456"])
        self.assertEqual(self.edges([C,C]),[])

    def test_unlinked_signatures_and_age(self):
        old = C | {"inserted_at":"2026-12-10T12:30:00Z", "updated_at":"2026-12-10T12:30:00Z"}
        signatures = [s | {"linked_system_id":None} for s in S]
        edges = self.edges([old], signatures)
        self.assertEqual([e.signature for e in edges], [None,None])
        self.assertEqual(len(find_route(edges,1,2,now=NOW,allowed_maps={"map"},allow_mapped_lifetime=True)),1)
        self.assertEqual(connection_edges([old],signatures,map_id="map",now=NOW,max_age=timedelta(hours=4))[0],[])
