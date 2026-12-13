import unittest
from datetime import datetime, timezone
from routefinder.evescout import signature_edges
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


class SharedSnapshotTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        from routefinder import evescout
        self.enterContext(patch.object(evescout, "_feed", ()))
        self.enterContext(patch.object(evescout, "_refresh_at", 0.0))
        self.http = self.enterContext(patch.object(evescout, "urlopen"))
        self.clock = self.enterContext(patch.object(evescout, "monotonic", return_value=100))

    @staticmethod
    def response(data):
        import io
        import json
        return io.BytesIO(json.dumps(data).encode())

    def test_feed_shared_and_expiry_checked_on_cache_hit(self):
        from routefinder.evescout import load_holes, load_signatures
        from datetime import timedelta
        self.http.return_value = self.response([RECORD | {"id": "42", "in_system_name": "Outside"}])
        hole, = load_holes(now=NOW)
        self.assertEqual((hole.hub_name, hole.hub_signature, hole.system_name, hole.signature, hole.id),
                         ("Thera", "ABC-123", "Outside", "DEF-456", "42"))
        self.assertEqual(len(load_signatures(now=NOW)), 2)
        self.assertEqual(load_holes(now=NOW + timedelta(days=1)), [])
        self.http.assert_called_once()

    def test_bad_refresh_never_masquerades_as_empty_or_current_feed(self):
        from routefinder.evescout import CACHE_SECONDS, load_holes
        self.http.side_effect = [self.response([RECORD]), self.response({"error": 1}), self.response([])]
        self.assertEqual(len(load_holes(now=NOW)), 1)
        self.clock.return_value += CACHE_SECONDS
        with self.assertRaises(ValueError):
            load_holes(now=NOW)
        self.assertEqual(load_holes(now=NOW), [])
        self.assertEqual(load_holes(now=NOW), [])
        self.assertEqual(self.http.call_count, 3)
