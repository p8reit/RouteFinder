import unittest
from datetime import datetime, timedelta, timezone

from routefinder.engine import Edge
from routefinder.scout_alerts import distances, new_alerts, signature_candidates

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


class ScoutAlertTests(unittest.TestCase):
    def setUp(self):
        self.edges = [Edge(i, i + 1) for i in range(1, 12)]
        self.edges += [Edge(1, 6, "bridge", "authorized", "xlarge"),
                       Edge(1, 12, "bridge", "private", "xlarge"),
                       Edge(1, 12, "scout", max_size="xlarge",
                            expires_at=NOW + timedelta(hours=1))]
        self.hole = Edge(99, 12, "scout", max_size="xlarge",
                         expires_at=NOW + timedelta(hours=1), signature="ABC-123")
        self.candidates = signature_candidates([self.hole], {99: "Thera", 98: "Turnur"})

    def test_approach(self):
        self.assertEqual(distances(self.edges, 1, 12, now=NOW,
                                   allowed_maps={"authorized"}), (11, 7))
        self.assertEqual(distances(self.edges, 1, 12, now=NOW,
                                   allowed_maps=set()), (11, 11))

    def alerts(self, previous, max_jumps=8):
        return new_alerts(self.candidates, previous, self.edges, 1, now=NOW,
                          allowed_maps={"authorized"}, max_jumps=max_jumps)

    def test_threshold_and_deduplication(self):
        state, alerts = self.alerts(set())
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0][-2:], (11, 7))
        self.assertEqual(self.alerts(state)[1], [])
        self.assertEqual(self.alerts(set(), 6)[1], [])
        self.assertEqual(self.alerts(None)[1], [])

    def test_both_hubs_and_direction(self):
        turnur = Edge(98, 12, "scout", signature="DEF-456")
        reverse = Edge(12, 99, "scout", signature="XYZ-123")
        result = signature_candidates([self.hole, turnur, reverse], {99: "Thera", 98: "Turnur"})
        self.assertEqual(set(k[0] for k in result), {"Thera", "Turnur"})
        self.assertEqual(len(result), 2)
