import unittest
from routefinder.engine import Edge
from routefinder.formatting import route_lines


class RouteFormattingTests(unittest.TestCase):
    def test_gate_only(self):
        path = [Edge(1, 2), Edge(2, 3)]
        self.assertEqual(route_lines("A", path, {2:"B",3:"C"}),
                         ["**A → C** · 2 gate jumps"])

    def test_thera_transitions(self):
        path = [Edge(1,2), Edge(2,3,"scout",signature="ABC-123"),
                Edge(3,4,"scout",signature="DEF-456"), Edge(4,5)]
        names = {1:"A",2:"B",3:"Thera",4:"C",5:"D"}
        compact = route_lines("A",path,names)
        self.assertEqual(compact, [
            "**A → D** · 4 jumps",
            "1 gate → **B**",
            "WH `ABC-123` → **Thera**",
            "WH `DEF-456` → **C**",
            "1 gate → **D**",
        ])
        full = route_lines("A",path,names,full_route=True)
        self.assertEqual(full[1], "1. Gate to B")
        self.assertIn("3. Exit Thera",full[3])

    def test_private_and_empty(self):
        path = [Edge(1,2,"wanderer",signature="GHI-789")]
        result = route_lines("A",path,{1:"A",2:"B"})
        self.assertEqual(result, ["**A → B** · 1 jump", "WH `GHI-789` → **B**"])
        self.assertIn("Wanderer", route_lines("A", path, {1:"A",2:"B"}, full_route=True)[1])
        self.assertEqual(route_lines("A",[],{}), ["**A** · Already at destination."])
