import unittest
from unittest.mock import Mock, patch
from routefinder.engine import Edge
from routefinder.service import _calculate
from routefinder.service import permitted_maps

class AccessTests(unittest.TestCase):
    def test_explicit_groups_only(self):
        a = {"group_ids": [1]}
        b = {"group_ids": [2]}
        c = {"group_ids": []}
        self.assertEqual(permitted_maps([a,b,c], {1}), [a])
        self.assertEqual(permitted_maps([a,b,c], set()), [])


class RouteReplyTests(unittest.TestCase):
    def reply(self, path, notices=(), **options):
        models = Mock()
        query = models.SolarSystem.objects.filter.return_value
        query.values_list.side_effect = [[(3, "C")], [(2, "B"), (3, "C")]]
        snapshot = ((1, "A"), [], [], set(), list(notices))
        with patch.dict("sys.modules", {"eve_sde.models": models}), \
                patch("routefinder.service._snapshot", return_value=snapshot), \
                patch("routefinder.service.find_route", return_value=path):
            return _calculate(1, 2, "A", "C", "large", **options)

    def test_gate_reply_and_optional_export(self):
        path = [Edge(1, 3)]
        self.assertEqual(self.reply(path), "**A → C** · 1 gate jump")
        export = self.reply(path, include_motd=True)
        self.assertEqual(export.text, self.reply(path))
        self.assertIn("showinfo:", export.motd)
        self.assertIn("Travel to C", export.plain)

    def test_mixed_warnings_and_incomplete_data(self):
        warning = "An authorized map is unavailable; results are incomplete."
        result = self.reply([Edge(1, 2, "bridge"), Edge(2, 3, "wanderer")],
                            [warning, warning])
        self.assertIn("WH scan required → **C**", result)
        self.assertIn("Verify Ansiblex", result)
        self.assertIn("WH lifetime", result)
        self.assertEqual(result.count(warning), 1)

    def test_no_route(self):
        self.assertIn("No route", self.reply(None))

    def test_full_comparison_and_steps(self):
        result = self.reply([Edge(1, 2), Edge(2, 3)], full_route=True)
        self.assertIn("Gates: 2 jumps | Public: 2 jumps | Authorized: 2 jumps", result)
        self.assertIn("1. Gate to B\n2. Gate to C", result)
