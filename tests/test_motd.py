import unittest
from datetime import datetime, timezone
from routefinder.engine import Edge
from routefinder.motd import route_export


class MotdTests(unittest.TestCase):
    def test_linked_export(self):
        path = [Edge(1,2), Edge(2,3,"bridge","map","xlarge"),
                Edge(3,4,"scout",signature="ABC-123"),
                Edge(4,5,"wanderer","map")]
        names = {1:"A",2:"B",3:"C",4:"Thera",5:"D"}
        motd, plain = route_export(1,5,path,names,now=datetime(2026,12,11,tzinfo=timezone.utc),
                                   ship_size="xlarge",notices=["Check <mass>"])
        for system in names:
            self.assertIn(f"showinfo:5//{system}",motd)
        self.assertIn("ABC-123",motd)
        self.assertIn("SIG: Unknown",motd)
        self.assertIn("Ansiblex",motd)
        for output in (motd, plain):
            for warning in ("Check", "verify access", "Verify wormhole", "scan required", "[EVE Scout]", "[Wanderer]"):
                self.assertNotIn(warning, output)
        self.assertIn("4 jumps",plain)
        self.assertNotIn("**",plain)
        self.assertNotIn("<a ",plain)

    def test_full_and_empty(self):
        names = {1:"A",2:"B",3:"C"}
        options = dict(now=datetime(2026,12,11,tzinfo=timezone.utc),ship_size="small",notices=[])
        motd, _ = route_export(1,3,[Edge(1,2),Edge(2,3)],names,full_route=True,**options)
        self.assertIn("Gate to",motd)
        self.assertIn("showinfo:5//2",motd)
        motd, _ = route_export(1,1,[],names,**options)
        self.assertIn("Already at destination",motd)
