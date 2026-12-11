import unittest
from datetime import datetime, timezone
from routefinder.staging import validate_catalog, rank_paths
from routefinder.engine import Edge


class StagingTests(unittest.TestCase):
    def test_validation(self):
        resolve = lambda s: {"jita":"Jita"}.get(s.casefold())
        self.assertEqual(validate_catalog([{"system":"jita","label":"A"},{"system":"Jita","label":"B"}],resolve),
                         [{"system":"Jita","label":"B"}])
        with self.assertRaises(ValueError):
            validate_catalog([{"system":"unknown","label":"A"}],resolve)

    def test_ranking_and_permissions(self):
        edges = [Edge(1,2), Edge(2,3), Edge(1,3,"bridge","private","xlarge")]
        targets = [(4,"D","D"),(3,"C","C"),(2,"B","B")]
        options = dict(now=datetime.now(timezone.utc),ship_size="xlarge",use_bridges=True)
        rows = rank_paths(edges,1,targets,allowed_maps=set(),**options)
        self.assertEqual([(r[0],r[2]) for r in rows],[("B",1),("C",2),("D",None)])
        rows = rank_paths(edges,1,targets,allowed_maps={"private"},**options)
        self.assertEqual(rows[1],("C","C",1,0,1,0))

    def test_detail_uses_standard_route_defaults(self):
        from unittest.mock import patch
        from routefinder.staging import staging_detail
        with patch("routefinder.staging.read_catalog", return_value=[{"system":"Jita","label":"Target"}]), patch("routefinder.service.calculate", return_value="route output") as calculate:
            self.assertEqual(staging_detail(1,2,"Amarr","Jita","xlarge",False),"route output")
            calculate.assert_called_once_with(1,2,"Amarr","Jita","xlarge",use_bridges=False)

    def test_removed_target_is_not_routed(self):
        from unittest.mock import patch
        from routefinder.staging import staging_detail
        with patch("routefinder.staging.read_catalog", return_value=[]), patch("routefinder.service.calculate") as calculate:
            self.assertIn("removed",staging_detail(1,2,"Amarr","Jita","xlarge",True))
            calculate.assert_not_called()
