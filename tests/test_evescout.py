import unittest
from datetime import datetime, timezone, timedelta
from routefinder.evescout import signature_edges, recent_signatures
from routefinder.engine import find_route, Edge

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)
RECORD = dict(completed=True, signature_type="wormhole", out_system_name="Thera",
              max_ship_size="xlarge", expires_at="2026-12-11T00:00:00Z",
              out_system_id=31000005, in_system_id=2,
              out_signature="ABC-123", in_signature="DEF-456")

class ScoutTests(unittest.TestCase):
    def test_bidirectional(self):
        edges = signature_edges([RECORD], now=NOW)
        self.assertEqual([(e.origin,e.destination,e.signature) for e in edges],
                         [(31000005,2,"ABC-123"),(2,31000005,"DEF-456")])

    def test_invalid_records(self):
        for changes in (dict(completed=False), dict(expires_at=NOW.isoformat()),
                        dict(expires_at="invalid"), dict(max_ship_size="unknown"),
                        dict(in_signature=None), dict(out_system_name="Other"),
                        dict(signature_type="other"), dict(expires_at="2026-12-11")):
            with self.subTest(changes=changes):
                self.assertEqual(signature_edges([RECORD | changes], now=NOW), [])

    def test_route(self):
        edges = [Edge(1,2)] + signature_edges([RECORD], now=NOW)
        self.assertEqual(len(find_route(edges,1,31000005,now=NOW)),2)
        self.assertIsNone(find_route(edges,1,31000005,now=NOW,ship_size="capital"))


    def test_replay_creation_window(self):
        since = NOW - timedelta(hours=1)
        for created, expected, unknown in [
            (since.isoformat(), 2, 0),
            ((since - timedelta(seconds=1)).isoformat(), 0, 0),
            (NOW.isoformat(), 2, 0),
            ((NOW + timedelta(seconds=1)).isoformat(), 0, 1),
            ("2026-12-10", 0, 1),
            (None, 0, 1),
        ]:
            with self.subTest(created=created):
                edges, skipped = recent_signatures(
                    [RECORD | dict(created_at=created, updated_at=NOW.isoformat())],
                    now=NOW, since=since)
                self.assertEqual((len(edges), skipped), (expected, unknown))
        self.assertEqual(recent_signatures([RECORD], now=NOW, since=since), ([], 1))
        self.assertEqual(recent_signatures([RECORD | dict(completed=False)], now=NOW, since=since), ([], 0))
