import unittest
from routefinder.engine import Edge
from routefinder.formatting import route_lines


class RouteFormattingTests(unittest.TestCase):
    def test_gate_only(self):
        path = [Edge(1, 2), Edge(2, 3)]
        self.assertEqual(route_lines("A", path, {2:"B",3:"C"}),
                         ["Start: **A**", "Travel to **C** (2 gate jumps)", "Destination reached."])

    def test_thera_transitions(self):
        path = [Edge(1,2), Edge(2,3,"scout",signature="ABC-123"),
                Edge(3,4,"scout",signature="DEF-456"), Edge(4,5)]
        names = {1:"A",2:"B",3:"Thera",4:"C",5:"D"}
        compact = route_lines("A",path,names)
        self.assertEqual(compact[1], "Travel to **B** (1 gate jump)")
        self.assertIn("Enter Thera from **B** using `ABC-123`", compact[2])
        self.assertIn("Exit Thera to **C** using `DEF-456`", compact[3])
        self.assertEqual(compact[4], "Travel to **D** (1 gate jump)")
        full = route_lines("A",path,names,full_route=True)
        self.assertEqual(full[1], "1. Gate to B")
        self.assertIn("3. Exit Thera",full[3])

    def test_private_and_empty(self):
        path = [Edge(1,2,"wanderer",signature="GHI-789")]
        result = route_lines("A",path,{1:"A",2:"B"})
        self.assertIn("Wanderer", result[1])
        self.assertIn("GHI-789", result[1])
        self.assertEqual(route_lines("A",[],{}), ["Start: **A**","Already at destination."])
