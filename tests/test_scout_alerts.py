import unittest
from datetime import datetime, timedelta, timezone

from routefinder.engine import Edge
from routefinder.scout_alerts import (distances, new_alerts, signature_candidates,
                                     alert_rules, grouped_alerts)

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


    def test_multi_rule_grouping_and_independent_thresholds(self):
        rules = alert_rules({"rules": [
            {"origin": "Base", "channel_id": 1, "max_jumps": 7},
            {"origin": "Other", "channel_id": 1, "max_jumps": 6},
            {"origin": "Other", "channel_id": 2, "max_jumps": 5},
        ]})
        origins = {"Base": (1, "Base"), "Other": (6, "Other")}
        previous = {(1, "Base"): set(), (1, "Other"): set(), (2, "Other"): set()}
        states, groups = grouped_alerts(rules, self.candidates, self.edges, origins,
                                        previous, now=NOW, allowed_maps={"authorized"})
        self.assertEqual(len(groups), 1)
        (_, identity), (_, _, rows) = next(iter(groups.items()))
        self.assertEqual(rows, [((1, "Base"), "Base", 11, 7),
                                ((1, "Other"), "Other", 6, 6)])
        self.assertEqual(states[(1, "Base")], set())
        self.assertEqual(states[(2, "Other")], {identity})

    def test_migration_preserves_existing_rule_and_seeds_new_rule(self):
        rules = alert_rules({"rules": [
            {"origin": "Base", "channel_id": 1},
            {"origin": "Other", "channel_id": 1},
        ]})
        origins = {"Base": (1, "Base"), "Other": (6, "Other")}
        state, _ = self.alerts(set())
        previous = {(1, "Base"): state, (1, "Other"): None}
        states, groups = grouped_alerts(rules, self.candidates, self.edges, origins,
                                        previous, now=NOW, allowed_maps={"authorized"})
        self.assertFalse(groups)
        self.assertEqual(states[(1, "Base")], state)
        self.assertEqual(states[(1, "Other")], state)

    def test_new_rule_does_not_suppress_existing_rule_pending_alert(self):
        rules = alert_rules({"rules": [
            {"origin": "Base", "channel_id": 1},
            {"origin": "Other", "channel_id": 1},
        ]})
        states, groups = grouped_alerts(rules, self.candidates, self.edges,
            {"Base": (1, "Base"), "Other": (6, "Other")},
            {(1, "Base"): set(), (1, "Other"): None},
            now=NOW, allowed_maps={"authorized"})
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(next(iter(groups.values()))[2]), 1)
        self.assertTrue(states[(1, "Other")])

    def test_legacy_and_duplicate_rules(self):
        rule = {"origin": "Base", "channel_id": 1, "max_jumps": 7}
        self.assertEqual(alert_rules(rule), [rule])
        with self.assertRaises(ValueError):
            alert_rules({"rules": [rule, {**rule, "origin": "base"}]})
