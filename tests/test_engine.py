import unittest
from datetime import datetime, timedelta, timezone
from routefinder.engine import Edge, find_route, ZARZAKH

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)
FUTURE = NOW + timedelta(hours=2)

class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.edges = [Edge(i, i+1) for i in range(1, 7)] + [
            Edge(1, 3, 'scout', max_size='xlarge', expires_at=FUTURE),
            Edge(3, 7, 'wanderer', 'private', 'xlarge', FUTURE),
            Edge(1, ZARZAKH), Edge(ZARZAKH, 7),
        ]

    def route(self, **kwargs):
        return find_route(self.edges, 1, 7, now=NOW, **kwargs)

    def test_combined(self):
        self.assertEqual([e.source for e in self.route(allowed_maps={'private'})], ['scout', 'wanderer'])

    def test_private_denied(self):
        self.assertEqual(len(self.route()), 5)

    def test_gates_only(self):
        self.assertEqual(len(self.route(gates_only=True)), 6)

    def test_ship_size(self):
        self.assertEqual(len(self.route(ship_size='capital', allowed_maps={'private'})), 6)

    def test_expired(self):
        self.assertIsNone(find_route([Edge(1, 2, 'scout', max_size='xlarge', expires_at=NOW)], 1, 2, now=NOW))

    def test_unknown_expiry(self):
        self.assertIsNone(find_route([Edge(1, 2, 'wanderer', 'private', 'xlarge')], 1, 2, now=NOW, allowed_maps={'private'}))

    def test_no_route(self):
        self.assertIsNone(find_route([], 1, 7, now=NOW))

    def test_same_system(self):
        self.assertEqual(find_route([], 1, 1, now=NOW), [])

    def test_zarzakh_excluded(self):
        self.assertIsNone(find_route([Edge(1, ZARZAKH)], 1, ZARZAKH, now=NOW))

if __name__ == '__main__':
    unittest.main()
